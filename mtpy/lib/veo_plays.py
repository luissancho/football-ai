"""Plays (possessions) deduced from the actions and events of one Veo game.

Veo gives actions and events but no plays. ``build_plays`` cuts each half into plays: a play changes when the other
team gets the ball or the game stops (section 6.2 of ``docs/superpowers/specs/2026-12-02-veo-plays-design.md``), and
gives each play its deciding event, its type of attack and its counts (sections 6.3 and 6.4), with the three rules
added after the review with the video (section 6.10). Like ``veo.py``, this module has no database or ``App`` access.
"""
import math

import pandas as pd

from mtpy.lib.veo import BALL_ACTIONS, PITCH_DIM, RESTARTS, _prepare_rows, _restarts, _within

MAX_GAP_S = 20
HALF_LINE = 52.5
FINAL_THIRD = 70
COUNTER_SECONDS = 12
COUNTER_PASSES = 4
THROW_IN_LEAD_S = 1.0
SHOT_OUTCOMES = ['goal', 'saved', 'wide']

PLAY_COLUMNS = ['play_id', 'team_id', 'team', 'split', 'minute', 'second_start', 'second_end', 'tsec_start',
                'tsec_end', 'event_start', 'event_end', 'event_id', 'event_type', 'event', 'outcome', 'play_type',
                'restart', 'end', 'duration', 'events', 'passes', 'shots', 'start_cx', 'third_seconds']
EVENT_PLAY_COLUMNS = ['play_id', 'play_team_id', 'play_type', 'play_outcome']

PLAY_INTEGER_COLUMNS = ['play_id', 'team_id', 'split', 'minute', 'second_start', 'second_end', 'event_start',
                        'event_end', 'event_id', 'events', 'passes', 'shots']
PLAY_FLOAT_COLUMNS = ['tsec_start', 'tsec_end', 'duration', 'start_cx', 'third_seconds']
ACTION_REQUIRED_COLUMNS = ['action_id', 'event_id', 'split', 'action', 'team_id', 'team', 'second', 'tsec', 'cx']
EVENT_REQUIRED_COLUMNS = ['action_id', 'event_id', 'team_id', 'event_type', 'event', 'success', 'outcome', 'position',
                          'cx', 'dx', 'tsec', 'tsec_end']
EVENT_NUMERIC_COLUMNS = ['action_id', 'event_id', 'team_id', 'cx', 'dx', 'tsec', 'tsec_end']
POSSESSION_ON_SUCCESS = ['pass', 'interception', 'pickup']
CUTTING_STOPPAGES = ['out_of_play', 'goal']
SET_PIECES = {'corner_kick': 'corner', 'penalty_kick': 'penalty'}
SET_PIECES_BY_PLACE = {'free_kick': ('free_kick', HALF_LINE), 'throw_in': ('throwin', FINAL_THIRD)}


class VeoPlaysError(ValueError):
    """Actions or events that cannot be cut into plays; the message is the reason, in Spanish."""


def is_shot(events: pd.DataFrame) -> pd.Series:
    """Tell which events are shots: ``event_type`` ``shot`` with an outcome in ``SHOT_OUTCOMES``.

    A ``shot`` that ends in neither a goal, a save nor a ball out for a goal kick has no outcome in ``veo.py``. In
    the reviewed game both such were attempts that did not reach the ball (section 6.10 of the design), so they do
    not count as shots. A shot blocked into play or out for a corner has no outcome either and does not count.

    Parameters
    ----------
    events : pd.DataFrame
        Events with ``event_type`` and ``outcome``.

    Returns
    -------
    pd.Series
        Boolean, with the index of ``events``.
    """
    return (events['event_type'].isin(['shot']) & events['outcome'].isin(SHOT_OUTCOMES)).astype(bool)


def is_possession(events: pd.DataFrame) -> pd.Series:
    """Tell which events show that their team has got the ball.

    An event is of possession if it is a shot (``is_shot``, whatever its ``success``); a pass, an interception or a
    pickup with ``success`` 1; a pickup of a keeper (``position`` ``gk``) unless its ``success`` is 0, because Veo
    often leaves it empty when the ball falls to the keeper (section 6.10 of the design); a dribble (``event``
    ``dribble``) with ``success`` 1; or any event with ``outcome`` ``recovery`` (a won tackle among them). Otherwise
    an empty ``success`` never counts as 1.

    Parameters
    ----------
    events : pd.DataFrame
        Events with ``event_type``, ``event``, ``success``, ``outcome`` and ``position``; ``success`` may be
        ``Int64`` or float.

    Returns
    -------
    pd.Series
        Boolean, with the index of ``events``.
    """
    numeric = pd.to_numeric(events['success'], errors='coerce').astype('float64')
    success = numeric == 1
    kind = events['event_type']
    keeper = kind.isin(['pickup']) & events['position'].isin(['gk']) & (numeric != 0)
    possession = (is_shot(events)
                  | (kind.isin(POSSESSION_ON_SUCCESS) & success)
                  | keeper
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


def _late_throw_ins(rows: pd.DataFrame) -> dict[int, tuple]:
    """Find the throw-ins that Veo notes after the pass that takes them (rule 1 of section 6.10 of the design).

    A ``throw_in`` with no ``pass`` or ``shot`` of its team in its ``event_id`` is taken by the pass before it when
    the action of ``BALL_ACTIONS`` just before it in its ``split`` is a ``pass`` from beyond a touchline (``cy`` below
    0 or above the width of the pitch) at most ``THROW_IN_LEAD_S`` earlier. The team of the throw-in is then the
    pass's, whatever team Veo gives the throw-in.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as ``veo._prepare_rows`` returns them.

    Returns
    -------
    dict[int, tuple]
        The pass (a named tuple from ``itertuples``) of each such throw-in, by the throw-in's ``action_id``.
    """
    kicks = rows[rows['action'].isin(['pass', 'shot'])]
    ball = rows[rows['action'].isin(BALL_ACTIONS)]
    late = {}
    for restart in rows[rows['action'] == 'throw_in'].itertuples(index=False):
        mates = kicks[(kicks['event_id'] == restart.event_id) & (kicks['team_id'] == restart.team_id)]
        before = ball[(ball['split'] == restart.split) & (ball['action_id'] < restart.action_id)]
        if not mates.empty or before.empty:
            continue
        kick = next(before.iloc[[-1]].itertuples(index=False))
        beyond = pd.notna(kick.cy) and (kick.cy < 0 or kick.cy > PITCH_DIM[1])
        if kick.action == 'pass' and beyond and _within(restart.tsec - kick.tsec, THROW_IN_LEAD_S):
            late[int(restart.action_id)] = kick
    return late


def _anchors(rows: pd.DataFrame, late: dict[int, tuple]) -> dict[int, list[tuple[str, float, int]]]:
    """Find the action at which each restart opens its play, and its team.

    A restart with a ``pass`` or ``shot`` of its team in its ``event_id`` opens its play at the first action of that
    ``event_id``, because Veo often notes the kick a moment before the restart. A throw-in of ``late`` opens it at
    the first action of the ``event_id`` of its pass, for the pass's team. Any other lone restart opens it at its own
    action: the kick that ``veo._restarts`` links to a lone restart always comes after it, so the smaller of the two
    ``action_id`` is always the restart's.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as ``veo._prepare_rows`` returns them.
    late : dict[int, tuple]
        Throw-ins noted after their pass, as ``_late_throw_ins`` returns them.

    Returns
    -------
    dict[int, list[tuple[str, float, int]]]
        For each anchor ``action_id``, the restarts it opens, in ``action_id`` order, as (restart action, team_id,
        restart ``action_id``).
    """
    kicks = rows[rows['action'].isin(['pass', 'shot'])]
    first = rows.groupby(['split', 'event_id'])['action_id'].min()
    anchors = {}
    for restart in rows[rows['action'].isin(RESTARTS)].itertuples(index=False):
        mates = kicks[(kicks['event_id'] == restart.event_id) & (kicks['team_id'] == restart.team_id)]
        anchor, team_id = restart.action_id, restart.team_id
        kick = late.get(int(restart.action_id))
        if kick is not None:
            anchor, team_id = first.get((kick.split, kick.event_id), kick.action_id), kick.team_id
        elif not mates.empty:
            anchor = first.get((restart.split, restart.event_id), restart.action_id)
        anchors.setdefault(int(anchor), []).append((restart.action, team_id, int(restart.action_id)))
    return anchors


def _cutting_stoppages(rows: pd.DataFrame, late: dict[int, tuple]) -> set[int]:
    """Find the ``out_of_play``, ``goal`` and ``foul`` actions that end the play in course.

    ``out_of_play`` and ``goal`` always do. A ``foul`` does only if the next action of its ``split`` in
    ``BALL_ACTIONS`` or ``RESTARTS`` is a restart, shares its ``event_id`` with one (the kick noted a moment
    before its restart) or is the pass of a throw-in noted after it (``late``); otherwise the game went on
    (advantage). Restarts cut at their anchor (``_anchors``).

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as ``veo._prepare_rows`` returns them.
    late : dict[int, tuple]
        Throw-ins noted after their pass, as ``_late_throw_ins`` returns them.

    Returns
    -------
    set[int]
        The ``action_id`` of the stoppages that cut.
    """
    cutting = set(rows.loc[rows['action'].isin(CUTTING_STOPPAGES), 'action_id'].astype(int))
    ball = rows[rows['action'].isin(BALL_ACTIONS + RESTARTS)]
    restart_events = set(rows.loc[rows['action'].isin(RESTARTS), ['split', 'event_id']].itertuples(index=False,
                                                                                                    name=None))
    late_kicks = {int(kick.action_id) for kick in late.values()}
    for foul in rows[rows['action'] == 'foul'].itertuples(index=False):
        later = ball[(ball['split'] == foul.split) & (ball['action_id'] > foul.action_id)]
        if later.empty:
            continue
        following = later.iloc[0]
        if (following['action'] in RESTARTS or (following['split'], following['event_id']) in restart_events
                or int(following['action_id']) in late_kicks):
            cutting.add(int(foul.action_id))
    return cutting


def _walk(rows: pd.DataFrame, events: pd.DataFrame, late: dict[int, tuple]) -> tuple[list[dict], list]:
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
    late : dict[int, tuple]
        Throw-ins noted after their pass, as ``_late_throw_ins`` returns them.

    Returns
    -------
    tuple[list[dict], list]
        The plays in time order (``play_id`` from 1, ``team_id``, ``split``, ``second_start``, ``tsec_start``,
        ``tsec_end``, ``restart``, ``restart_action_id`` and ``end``), and the ``play_id`` of each event by position
        (``None`` outside every play).
    """
    anchors = _anchors(rows, late)
    cutting = _cutting_stoppages(rows, late)
    possession = is_possession(events).tolist()
    by_action = {}
    for position, action_id in enumerate(events['action_id']):
        if pd.notna(action_id):
            by_action.setdefault(int(action_id), []).append(position)

    plays = []
    assigned = [None] * len(events)

    def open_play(team_id: float, row: tuple, restart: str | None, restart_action_id: int | None = None) -> dict:
        """Open a play that starts at ``row`` and append it to ``plays``.

        Parameters
        ----------
        team_id : float
            Team of the play.
        row : tuple
            Action at which the play starts (a named tuple from ``itertuples``).
        restart : str | None
            Restart that opens the play, or ``None`` if it starts in play.
        restart_action_id : int | None
            ``action_id`` of that restart, or ``None``.

        Returns
        -------
        dict
            The new play.
        """
        play = {'play_id': len(plays) + 1, 'team_id': team_id, 'split': row.split, 'second_start': row.second,
                'tsec_start': row.tsec, 'tsec_end': None, 'restart': restart, 'restart_action_id': restart_action_id,
                'end': None, 'last_tsec': row.tsec}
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
            for restart, team_id, restart_id in anchors.get(action_id, []):
                close_play(current, row.tsec, restart)
                current = open_play(team_id, row, restart, restart_id) if pd.notna(team_id) else None
                dispute = None
            current, dispute = take_events(positions, row, current, dispute)
        close_play(current, current['last_tsec'] if current is not None else None, 'period_end')
    return plays, assigned


def _restart_places(rows: pd.DataFrame, late: dict[int, tuple]) -> dict[int, float]:
    """Find where each restart is taken, in the frame of its team.

    A throw-in noted after its pass (``late``) is taken where that pass starts. Any other restart is taken at its
    own ``cx``; without it, at the ``cx`` of the kick that executes it: the ``pass`` or
    ``shot`` of its team in its ``event_id`` (the closest in time), or, for a lone restart, the first later kick of
    its team in its ``split`` when ``veo._restarts`` links that kick to a restart of the same kind.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as ``veo._prepare_rows`` returns them.
    late : dict[int, tuple]
        Throw-ins noted after their pass, as ``_late_throw_ins`` returns them.

    Returns
    -------
    dict[int, float]
        ``cx`` of each restart by its ``action_id``; ``NaN`` when neither it nor its kick has one.
    """
    kicks = rows[rows['action'].isin(['pass', 'shot'])]
    links = _restarts(rows)
    places = {}
    for restart in rows[rows['action'].isin(RESTARTS)].itertuples(index=False):
        place = restart.cx
        if int(restart.action_id) in late:
            place = late[int(restart.action_id)].cx
        elif pd.isna(place):
            mates = kicks[kicks['team_id'] == restart.team_id]
            together = mates[mates['event_id'] == restart.event_id]
            if together.empty:
                kinds = ['pass', 'shot'] if restart.action == 'free_kick' else ['pass']
                later = mates[(mates['split'] == restart.split) & (mates['action_id'] > restart.action_id)
                              & mates['action'].isin(kinds)].iloc[:1]
                kick = later[later['action_id'].map(lambda action_id: links.get(int(action_id)) == restart.action)]
            else:
                kick = together.loc[[(together['tsec'] - restart.tsec).abs().idxmin()]]
            place = kick['cx'].iloc[0] if not kick.empty else math.nan
        places[int(restart.action_id)] = place
    return places


def _set_piece_type(restart: str, place: float) -> str:
    """Give the type of attack of a play opened by a restart (section 6.3 of the design).

    Parameters
    ----------
    restart : str
        Restart action (``corner_kick``, ``free_kick``…).
    place : float
        ``cx`` where it is taken, in the frame of its team; ``NaN`` if unknown.

    Returns
    -------
    str
        ``corner`` and ``penalty`` wherever they are taken; ``free_kick`` from ``HALF_LINE`` on and ``throwin`` from
        ``FINAL_THIRD`` on; ``positional`` for any other restart or place, an unknown one included.
    """
    if restart in SET_PIECES:
        return SET_PIECES[restart]
    if restart in SET_PIECES_BY_PLACE:
        name, line = SET_PIECES_BY_PLACE[restart]
        if pd.notna(place) and place >= line:
            return name
    return 'positional'


def _final_third(own: pd.DataFrame) -> tuple[float | None, int, bool]:
    """Find when a team reaches the final third in its play, how many passes it gives until then and how it starts.

    It reaches it at the first of its events with ``cx`` of at least ``FINAL_THIRD`` (at its ``tsec``) or that is a
    completed pass with ``dx`` of at least ``FINAL_THIRD`` (at its ``tsec_end``, or its ``tsec`` if it has none).

    Parameters
    ----------
    own : pd.DataFrame
        Events of the team of the play in that play, in time order.

    Returns
    -------
    tuple[float | None, int, bool]
        The video second at which it arrives (``None`` if it never does); the passes until then, that event
        included (all of its passes if it never arrives); and whether the first of those passes goes forward
        (``dx`` above ``cx``; a pass without ``dx`` or ``cx`` does not), ``True`` when there is none.
    """
    passes = 0
    forward = True
    completed = pd.to_numeric(own['success'], errors='coerce').astype('float64') == 1
    for event, done in zip(own.itertuples(index=False), completed):
        is_pass = event.event_type == 'pass'
        if is_pass and passes == 0:
            forward = bool(pd.notna(event.cx) and pd.notna(event.dx) and event.dx > event.cx)
        passes += int(is_pass)
        if pd.notna(event.cx) and event.cx >= FINAL_THIRD:
            return event.tsec, passes, forward
        if is_pass and done and pd.notna(event.dx) and event.dx >= FINAL_THIRD:
            return (event.tsec_end if pd.notna(event.tsec_end) else event.tsec), passes, forward
    return None, passes, forward


def _deciding_event(group: pd.DataFrame, own: pd.DataFrame) -> pd.Series | None:
    """Choose the event that decides a play, with the rule of Instat (section 4.1 of the design).

    Parameters
    ----------
    group : pd.DataFrame
        Events of the play, of either team, in time order.
    own : pd.DataFrame
        The events of ``group`` of the team of the play.

    Returns
    -------
    pd.Series | None
        Its last shot (``is_shot``); if none, its last foul; if none, the last event of its team that is not a shot
        without outcome (section 6.10), or the last of those if it has nothing else; ``None`` if there is none.
    """
    attempts = (own['event_type'] == 'shot') & ~is_shot(own)
    for candidates in [group[is_shot(group)], group[group['event_type'] == 'foul'], own[~attempts], own]:
        if not candidates.empty:
            return candidates.iloc[-1]
    return None


def _describe_plays(plays: list[dict], events: pd.DataFrame, assigned: list, places: dict[int, float]) -> None:
    """Add to each play its deciding event, its type of attack, its counts, ``start_cx`` and ``third_seconds``.

    The deciding event is ``_deciding_event``'s. ``events``, ``passes`` and ``shots`` (``is_shot``) count the events
    of the team of the play; ``start_cx`` is the ``cx`` of the first of them and ``third_seconds`` the seconds from
    the start of the play until it reaches the final third (``_final_third``). A play opened by a restart takes its
    type from ``_set_piece_type``. One that starts in play is a ``counter`` when the previous play of its ``split``
    ended with ``rival``, ``start_cx`` is below ``HALF_LINE``, it reaches the final third in ``COUNTER_SECONDS`` or
    less with ``COUNTER_PASSES`` passes or fewer and its first pass until then, if any, goes forward; otherwise it is
    ``positional`` (sections 6.3 and 6.10 of the design).

    Parameters
    ----------
    plays : list[dict]
        Plays as ``_walk`` returns them, in ``play_id`` order; updated in place.
    events : pd.DataFrame
        Events of the game with a ``0..n-1`` index and ``EVENT_NUMERIC_COLUMNS`` as floats.
    assigned : list
        ``play_id`` of each event by position, as ``_walk`` returns it.
    places : dict[int, float]
        Place of each restart by its ``action_id``, as ``_restart_places`` returns it.

    Returns
    -------
    None
    """
    ordered = events.assign(play_id=pd.Series(assigned, index=events.index, dtype='float64'))
    ordered = ordered.dropna(subset=['play_id']).sort_values('action_id', kind='stable')
    groups = {int(play_id): group for play_id, group in ordered.groupby('play_id', sort=True)}
    empty = ordered.iloc[:0]
    previous = None
    for play in plays:
        group = groups.get(play['play_id'], empty)
        own = group[group['team_id'] == play['team_id']]
        deciding = _deciding_event(group, own)
        arrival, passes_until, forward = _final_third(own)
        start_cx = own['cx'].iloc[0] if not own.empty else math.nan
        third_seconds = arrival - play['tsec_start'] if arrival is not None else math.nan
        if play['restart'] is not None:
            play_type = _set_piece_type(play['restart'], places.get(play['restart_action_id'], math.nan))
        elif (previous is not None and previous['split'] == play['split'] and previous['end'] == 'rival'
              and pd.notna(start_cx) and start_cx < HALF_LINE and arrival is not None
              and _within(third_seconds, COUNTER_SECONDS) and passes_until <= COUNTER_PASSES and forward):
            play_type = 'counter'
        else:
            play_type = 'positional'
        play.update({
            'event_id': deciding['event_id'] if deciding is not None else None,
            'event_type': deciding['event_type'] if deciding is not None else None,
            'event': deciding['event'] if deciding is not None else None,
            'outcome': deciding['outcome'] if deciding is not None else None,
            'play_type': play_type, 'events': len(own), 'passes': int((own['event_type'] == 'pass').sum()),
            'shots': int(is_shot(own).sum()), 'start_cx': start_cx, 'third_seconds': third_seconds,
        })
        previous = play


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

    The plays come from ``_walk`` (section 6.2 of the design, with the throw-ins of ``_late_throw_ins``).
    ``duration`` is ``tsec_end - tsec_start``, ``minute`` is ``second_start // 60`` and ``second_end`` is
    ``second_start`` plus the rounded ``duration``. ``event_start`` and ``event_end`` are the first and last
    ``event_id`` of the events of the play, of either team. The deciding event, ``play_type``, the counts,
    ``start_cx`` and ``third_seconds`` come from ``_describe_plays`` (sections 6.3 and 6.4); each event of a play
    gets its ``play_type`` and, as ``play_outcome``, its ``outcome``.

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
        ``play_team_id`` are ``Int64``, ``play_type`` and ``play_outcome`` are text, and all four are empty outside
        every play).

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
    for column in EVENT_NUMERIC_COLUMNS:
        numeric[column] = pd.to_numeric(numeric[column], errors='coerce').astype('float64')
    late = _late_throw_ins(rows)
    plays, assigned = _walk(rows, numeric, late)
    _describe_plays(plays, numeric, assigned, _restart_places(rows, late))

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

    by_play = frame.set_index('play_id')
    played['play_team_id'] = play_ids.map(by_play['team_id']).astype('float64').astype('Int64')
    for column, source in [('play_type', 'play_type'), ('play_outcome', 'outcome')]:
        values = play_ids.map(by_play[source]).astype('object')
        played[column] = values.where(values.notna(), None)
    return _typed_plays(frame), played
