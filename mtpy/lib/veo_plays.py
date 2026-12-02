"""Plays (possessions) deduced from the actions and events of one Veo game.

Veo gives actions and events but no plays. ``build_plays`` cuts each half into plays: a play changes when the other
team gets the ball or the game stops (section 6.2 of ``docs/superpowers/specs/2026-12-02-veo-plays-design.md``).
Like ``veo.py``, this module has no database or ``App`` access.
"""
import pandas as pd

from mtpy.lib.veo import BALL_ACTIONS, RESTARTS, _prepare_rows

MAX_GAP_S = 20
HALF_LINE = 52.5
FINAL_THIRD = 70
COUNTER_SECONDS = 12
COUNTER_PASSES = 4

PLAY_COLUMNS = ['play_id', 'team_id', 'team', 'split', 'minute', 'second_start', 'second_end', 'tsec_start',
                'tsec_end', 'event_start', 'event_end', 'event_id', 'event_type', 'event', 'outcome', 'play_type',
                'restart', 'end', 'duration', 'events', 'passes', 'shots', 'start_cx', 'third_seconds']
EVENT_PLAY_COLUMNS = ['play_id', 'play_team_id', 'play_type', 'play_outcome']

PLAY_INTEGER_COLUMNS = ['play_id', 'team_id', 'split', 'minute', 'second_start', 'second_end', 'event_start',
                        'event_end', 'event_id', 'events', 'passes', 'shots']
PLAY_FLOAT_COLUMNS = ['tsec_start', 'tsec_end', 'duration', 'start_cx', 'third_seconds']
ACTION_REQUIRED_COLUMNS = ['action_id', 'event_id', 'split', 'action', 'team_id', 'team', 'second', 'tsec']
EVENT_REQUIRED_COLUMNS = ['action_id', 'event_id', 'team_id', 'event_type', 'event', 'success', 'outcome']
POSSESSION_ON_SUCCESS = ['pass', 'interception', 'pickup']
CUTTING_STOPPAGES = ['out_of_play', 'goal']


class VeoPlaysError(ValueError):
    """Actions or events that cannot be cut into plays; the message is the reason, in Spanish."""


def is_possession(events: pd.DataFrame) -> pd.Series:
    """Tell which events show that their team has got the ball.

    An event is of possession if it is a shot (whatever its ``success``); a pass, an interception or a pickup with
    ``success`` 1; a dribble (``event`` ``dribble``) with ``success`` 1; or any event with ``outcome``
    ``recovery`` (a won tackle among them). An empty ``success`` never counts as 1.

    Parameters
    ----------
    events : pd.DataFrame
        Events with ``event_type``, ``event``, ``success`` and ``outcome``; ``success`` may be ``Int64`` or float.

    Returns
    -------
    pd.Series
        Boolean, with the index of ``events``.
    """
    success = pd.to_numeric(events['success'], errors='coerce').astype('float64') == 1
    kind = events['event_type']
    possession = (kind.isin(['shot'])
                  | (kind.isin(POSSESSION_ON_SUCCESS) & success)
                  | (events['event'].isin(['dribble']) & success)
                  | events['outcome'].isin(['recovery']))
    return possession.astype(bool)


def _check_columns(actions: pd.DataFrame, events: pd.DataFrame) -> None:
    """Raise ``VeoPlaysError`` naming the columns that ``build_plays`` needs and are missing.

    Parameters
    ----------
    actions : pd.DataFrame
        Actions of the game.
    events : pd.DataFrame
        Events of the game.

    Returns
    -------
    None
    """
    missing = []
    for name, frame, required in [('acciones', actions, ACTION_REQUIRED_COLUMNS),
                                  ('eventos', events, EVENT_REQUIRED_COLUMNS)]:
        absent = [column for column in required if column not in frame.columns]
        if absent:
            missing.append(f"{name}: {', '.join(absent)}")
    if missing:
        raise VeoPlaysError(f"Faltan columnas para las jugadas ({'; '.join(missing)})")


def _anchors(rows: pd.DataFrame) -> dict[int, list[tuple[str, float]]]:
    """Find the action at which each restart opens its play.

    A restart with a ``pass`` or ``shot`` of its team in its ``event_id`` opens its play at the first action of that
    ``event_id``, because Veo often notes the kick a moment before the restart. A lone restart opens it at its own
    action: the kick that ``veo._restarts`` links to a lone restart always comes after it, so the smaller of the two
    ``action_id`` is always the restart's.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as ``veo._prepare_rows`` returns them.

    Returns
    -------
    dict[int, list[tuple[str, float]]]
        For each anchor ``action_id``, the restarts it opens, in ``action_id`` order, as (restart action, team_id).
    """
    kicks = rows[rows['action'].isin(['pass', 'shot'])]
    first = rows.groupby(['split', 'event_id'])['action_id'].min()
    anchors = {}
    for restart in rows[rows['action'].isin(RESTARTS)].itertuples(index=False):
        mates = kicks[(kicks['event_id'] == restart.event_id) & (kicks['team_id'] == restart.team_id)]
        anchor = restart.action_id
        if not mates.empty:
            anchor = first.get((restart.split, restart.event_id), restart.action_id)
        anchors.setdefault(int(anchor), []).append((restart.action, restart.team_id))
    return anchors


def _cutting_stoppages(rows: pd.DataFrame) -> set[int]:
    """Find the ``out_of_play``, ``goal`` and ``foul`` actions that end the play in course.

    ``out_of_play`` and ``goal`` always do. A ``foul`` does only if the next action of its ``split`` in
    ``BALL_ACTIONS`` or ``RESTARTS`` is a restart or shares its ``event_id`` with one (the kick noted a moment
    before its restart); otherwise the game went on (advantage). Restarts cut at their anchor (``_anchors``).

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as ``veo._prepare_rows`` returns them.

    Returns
    -------
    set[int]
        The ``action_id`` of the stoppages that cut.
    """
    cutting = set(rows.loc[rows['action'].isin(CUTTING_STOPPAGES), 'action_id'].astype(int))
    ball = rows[rows['action'].isin(BALL_ACTIONS + RESTARTS)]
    restart_events = set(rows.loc[rows['action'].isin(RESTARTS), ['split', 'event_id']].itertuples(index=False,
                                                                                                    name=None))
    for foul in rows[rows['action'] == 'foul'].itertuples(index=False):
        later = ball[(ball['split'] == foul.split) & (ball['action_id'] > foul.action_id)]
        if later.empty:
            continue
        following = later.iloc[0]
        if following['action'] in RESTARTS or (following['split'], following['event_id']) in restart_events:
            cutting.add(int(foul.action_id))
    return cutting


def _walk(rows: pd.DataFrame, events: pd.DataFrame) -> tuple[list[dict], list]:
    """Cut the game into plays, walking each ``split`` by ``action_id`` (section 6.2 of the design).

    At each action, in this order: a gap of more than ``MAX_GAP_S`` since the previous action closes the play at its
    last event (``gap``); a cutting stoppage (``_cutting_stoppages``) gives its own events their play as below (the
    shot that Veo puts on a lone ``goal`` row opens the play of its team) and then closes it at its ``tsec``, with its
    name as ``end``; a restart anchored there (``_anchors``) closes the play with its name and opens a play of its
    team; then each event of the action, in input order, joins the play in course (or none), after closing it
    (``rival``) and opening a play of its team when it is a possession event of the other team, or of any team with
    no play in course (``take_events``). In the ``event_id`` where a play opens because the team changed,
    the events of the losing team go to the previous play. The play in course at the end of the ``split`` closes at
    its last event (``period_end``).

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as ``veo._prepare_rows`` returns them.
    events : pd.DataFrame
        Events of the game with a ``0..n-1`` index; ``action_id``, ``event_id`` and ``team_id`` as floats.

    Returns
    -------
    tuple[list[dict], list]
        The plays in time order (``play_id`` from 1, ``team_id``, ``split``, ``second_start``, ``tsec_start``,
        ``tsec_end``, ``restart`` and ``end``), and the ``play_id`` of each event by position (``None`` outside every
        play).
    """
    anchors = _anchors(rows)
    cutting = _cutting_stoppages(rows)
    possession = is_possession(events).tolist()
    by_action = {}
    for position, action_id in enumerate(events['action_id']):
        if pd.notna(action_id):
            by_action.setdefault(int(action_id), []).append(position)

    plays = []
    assigned = [None] * len(events)

    def open_play(team_id: float, row: tuple, restart: str | None) -> dict:
        """Open a play that starts at ``row`` and append it to ``plays``.

        Parameters
        ----------
        team_id : float
            Team of the play.
        row : tuple
            Action at which the play starts (a named tuple from ``itertuples``).
        restart : str | None
            Restart that opens the play, or ``None`` if it starts in play.

        Returns
        -------
        dict
            The new play.
        """
        play = {'play_id': len(plays) + 1, 'team_id': team_id, 'split': row.split, 'second_start': row.second,
                'tsec_start': row.tsec, 'tsec_end': None, 'restart': restart, 'end': None, 'last_tsec': row.tsec}
        plays.append(play)
        return play

    def close_play(play: dict | None, tsec: float, end: str) -> None:
        """Close ``play`` at ``tsec`` with ``end``, if there is a play.

        Parameters
        ----------
        play : dict | None
            Play in course, or ``None``.
        tsec : float
            Video second at which it ends.
        end : str
            How it ends.

        Returns
        -------
        None
        """
        if play is not None:
            play['tsec_end'] = tsec
            play['end'] = end

    def join(position: int, play: dict | None, tsec: float) -> None:
        """Give the event at ``position`` to ``play`` (or to no play) and move the play's last event time.

        Parameters
        ----------
        position : int
            Position of the event in ``events``.
        play : dict | None
            Play it belongs to, or ``None``.
        tsec : float
            Video second of the event.

        Returns
        -------
        None
        """
        if play is not None:
            assigned[position] = play['play_id']
            play['last_tsec'] = max(play['last_tsec'], tsec)

    def take_events(positions: list[int], row: tuple, current: dict | None,
                    dispute: tuple | None) -> tuple[dict | None, tuple | None]:
        """Give the events of one action their play, opening a play when one of them is of possession.

        In the ``event_id`` of ``dispute``, an event of the losing team joins the previous play. Otherwise a
        possession event of the other team, or of any team with no play in course, closes the play in course
        (``rival``) and opens one of its team; then the event joins the play in course, or none.

        Parameters
        ----------
        positions : list[int]
            Positions in ``events`` of the events of the action, in input order.
        row : tuple
            The action (a named tuple from ``itertuples``).
        current : dict | None
            Play in course, or ``None``.
        dispute : tuple | None
            ``(event_id, previous play)`` of the play opened last by a change of team, or ``None``.

        Returns
        -------
        tuple[dict | None, tuple | None]
            The play in course and the dispute after these events.
        """
        for position in positions:
            team_id = events['team_id'].iat[position]
            event_id = events['event_id'].iat[position]
            if dispute is not None and event_id == dispute[0] and team_id == dispute[1]['team_id']:
                join(position, dispute[1], row.tsec)
                continue
            if possession[position] and pd.notna(team_id) and (current is None or current['team_id'] != team_id):
                previous = current
                close_play(current, row.tsec, 'rival')
                current = open_play(team_id, row, None)
                dispute = (event_id, previous) if previous is not None else None
            join(position, current, row.tsec)
        return current, dispute

    for _, part in rows.groupby('split', sort=True):
        current = None
        dispute = None
        previous_tsec = None
        for row in part.itertuples(index=False):
            if current is not None and previous_tsec is not None and row.tsec - previous_tsec > MAX_GAP_S:
                close_play(current, current['last_tsec'], 'gap')
                current = None
            previous_tsec = row.tsec
            if dispute is not None and row.event_id != dispute[0]:
                dispute = None
            action_id = int(row.action_id)
            positions = by_action.get(action_id, [])
            if action_id in cutting:
                current, dispute = take_events(positions, row, current, dispute)
                positions = []
                close_play(current, row.tsec, row.action)
                current = None
            for restart, team_id in anchors.get(action_id, []):
                close_play(current, row.tsec, restart)
                current = open_play(team_id, row, restart) if pd.notna(team_id) else None
                dispute = None
            current, dispute = take_events(positions, row, current, dispute)
        close_play(current, current['last_tsec'] if current is not None else None, 'period_end')
    return plays, assigned


def _empty_ids(length: int) -> pd.api.extensions.ExtensionArray:
    """Build an empty column of identifiers.

    Parameters
    ----------
    length : int
        Number of rows.

    Returns
    -------
    pd.api.extensions.ExtensionArray
        ``length`` missing values of type ``Int64``.
    """
    return pd.array([None] * length, dtype='Int64')


def _empty_plays() -> pd.DataFrame:
    """Build a frame of plays with no rows.

    Returns
    -------
    pd.DataFrame
        Columns ``PLAY_COLUMNS`` with the types of ``_typed_plays``.
    """
    return _typed_plays(pd.DataFrame(columns=PLAY_COLUMNS))


def _typed_plays(plays: pd.DataFrame) -> pd.DataFrame:
    """Order the columns as ``PLAY_COLUMNS`` and give them their types.

    Parameters
    ----------
    plays : pd.DataFrame
        Plays with (some of) ``PLAY_COLUMNS``; missing ones are added empty.

    Returns
    -------
    pd.DataFrame
        ``PLAY_INTEGER_COLUMNS`` as nullable ``Int64``, ``PLAY_FLOAT_COLUMNS`` as ``float64`` and the rest as object.
    """
    plays = plays.reindex(columns=PLAY_COLUMNS)
    for column in PLAY_COLUMNS:
        if column in PLAY_INTEGER_COLUMNS:
            plays[column] = pd.to_numeric(plays[column], errors='coerce').astype('float64').round().astype('Int64')
        elif column in PLAY_FLOAT_COLUMNS:
            plays[column] = pd.to_numeric(plays[column], errors='coerce').astype('float64')
        else:
            plays[column] = plays[column].astype('object')
    return plays


def build_plays(actions: pd.DataFrame, events: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Cut one game into plays and give each event its play.

    The plays come from ``_walk`` (section 6.2 of the design). ``duration`` is ``tsec_end - tsec_start``,
    ``minute`` is ``second_start // 60`` and ``second_end`` is ``second_start`` plus the rounded ``duration``.
    ``event_start`` and ``event_end`` are the first and last ``event_id`` of the events of the play, of either team.
    The deciding event, ``play_type``, the counts, ``start_cx`` and ``third_seconds`` stay empty here.

    Parameters
    ----------
    actions : pd.DataFrame
        Actions of one game with (at least) ``ACTION_REQUIRED_COLUMNS``, as ``veo.build_actions`` returns them or
        as they are read from ``veo_games_actions``.
    events : pd.DataFrame
        Events of the same game with (at least) ``EVENT_REQUIRED_COLUMNS``, as ``veo.build_events`` returns them or
        as they are read from ``veo_games_events``. An event belongs to the action with its ``action_id``.

    Returns
    -------
    tuple[pd.DataFrame, pd.DataFrame]
        The plays (columns ``PLAY_COLUMNS``, one row per play, ``play_id`` from 1 in time order) and the events (all
        of them, in their order and with their index, with ``EVENT_PLAY_COLUMNS`` added; ``play_id`` and
        ``play_team_id`` are ``Int64`` and empty outside every play).

    Raises
    ------
    VeoPlaysError
        If ``actions`` or ``events`` lack a column it needs; the message names them.
    """
    _check_columns(actions, events)
    played = events.copy()
    for column in EVENT_PLAY_COLUMNS:
        played[column] = None
    if actions.empty or events.empty:
        played['play_id'] = _empty_ids(len(played))
        played['play_team_id'] = _empty_ids(len(played))
        return _empty_plays(), played

    rows = _prepare_rows(actions)
    numeric = events.reset_index(drop=True)
    for column in ['action_id', 'event_id', 'team_id']:
        numeric[column] = pd.to_numeric(numeric[column], errors='coerce').astype('float64')
    plays, assigned = _walk(rows, numeric)

    play_ids = pd.Series(assigned, index=played.index, dtype='float64')
    played['play_id'] = play_ids.astype('Int64')
    if not plays:
        played['play_team_id'] = _empty_ids(len(played))
        return _empty_plays(), played

    frame = pd.DataFrame(plays)
    teams = rows.dropna(subset=['team_id']).drop_duplicates('team_id').set_index('team_id')['team']
    frame['team'] = frame['team_id'].map(teams)
    frame['tsec_end'] = pd.to_numeric(frame['tsec_end'], errors='coerce').astype('float64')
    frame['duration'] = frame['tsec_end'] - frame['tsec_start']
    frame['second_start'] = pd.to_numeric(frame['second_start'], errors='coerce').astype('float64')
    frame['minute'] = frame['second_start'] // 60
    frame['second_end'] = frame['second_start'] + frame['duration'].round()
    event_ids = pd.DataFrame({'play_id': play_ids.to_numpy(), 'event_id': numeric['event_id'].to_numpy()})
    bounds = event_ids.dropna(subset=['play_id']).groupby('play_id')['event_id'].agg(['min', 'max'])
    frame['event_start'] = frame['play_id'].map(bounds['min'])
    frame['event_end'] = frame['play_id'].map(bounds['max'])

    team_of = frame.set_index('play_id')['team_id']
    played['play_team_id'] = play_ids.map(team_of).astype('float64').astype('Int64')
    return _typed_plays(frame), played
