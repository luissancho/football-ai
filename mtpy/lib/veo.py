"""Constants, CSV reading and translation into actions and events of the event files exported by Veo."""
import math
import re

import numpy as np
import pandas as pd

PITCH_DIM = (105, 68)
HALF_SECONDS = 2700
GROUP_TOLERANCE_MS = 200
RESTART_WINDOW_S = 3
GOAL_WINDOW_S = 3
SAVE_WINDOW_S = 2
NEXT_WINDOW_S = 5

SOURCE_COLUMNS = {
    'id': 'veo_id',
    'matchId': 'match_id',
    'team': 'team',
    'eventType': 'event_type',
    'outcome': 'outcome',
    'periodId': 'period_id',
    'periodTimeMs': 'period_time_ms',
    'periodClock': 'period_clock',
    'videoTimeMs': 'video_time_ms',
    'videoClock': 'video_clock',
    'x': 'x',
    'z': 'z',
    'playerJersey': 'player_jersey',
    'createdAt': 'created_at',
    'modifiedAt': 'modified_at',
    'attr_degree': 'degree',
    'attr_distance': 'distance',
    'attr_receiver_id': 'receiver_id',
    'attr_receiver_pts': 'receiver_pts',
    'attr_receiver_timestamp_ms': 'receiver_time_ms',
    'attr_receiver_x': 'receiver_x',
    'attr_receiver_z': 'receiver_z',
    'attr_receiver_jersey': 'receiver_jersey',
    'attr_outcome': 'shot_outcome',
    'attr_FootballAssist': 'assist'
}

KNOWN_ACTIONS = [
    'pass', 'possession', 'duel', 'out_of_play', 'throw_in', 'interception', 'tackle', 'tackle_target',
    'dribble_target', 'foul', 'dribble', 'goal_kick', 'foul_target', 'free_kick', 'shot', 'loose', 'save',
    'kick_off', 'corner_kick', 'goal', 'penalty_kick'
]

ACTION_COLUMNS = [
    'competition_id', 'day', 'game_id', 'event_id', 'action_id',
    'veo_id', 'team', 'player',
    'split', 'minute', 'second', 'action', 'outcome', 'team_id', 'position', 'num', 'x', 'z', 'cx', 'cy',
    'dnum', 'dx', 'dy', 'dtsec', 'distance', 'degree', 'shot_outcome', 'assist',
    'tsec', 'tsec_start', 'tsec_end'
]

EVENT_COLUMNS = [
    'competition_id', 'day', 'game_id', 'event_id', 'sub_id',
    'action_id', 'tuple_id', 'team', 'player',
    'split', 'minute', 'second', 'action', 'event_type', 'event', 'success', 'outcome', 'team_id', 'position',
    'num', 'cx', 'cy', 'dnum', 'dx', 'dy', 'dst', 'dadv',
    'tsec', 'tsec_start', 'tsec_end'
]


class VeoError(ValueError):
    """A Veo file that cannot be trusted; the message is the reason, in Spanish, shown by the pipeline."""


def to_action(event_type: str) -> str:
    """Turn a Veo ``eventType`` into a snake_case action without the ``Football`` prefix.

    Parameters
    ----------
    event_type : str
        Veo event type, e.g. ``FootballOutOfPlay`` or ``tackle_target``.

    Returns
    -------
    str
        Action name, e.g. ``out_of_play`` or ``tackle_target``.
    """
    name = re.sub(r'^Football', '', str(event_type))
    name = re.sub(r'(?<=[a-z0-9])(?=[A-Z])', '_', name)
    return name.lower()


def parse_source(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Validate a raw Veo events frame and rename its columns.

    Parameters
    ----------
    raw : pd.DataFrame
        The CSV as read, with Veo's headers.

    Returns
    -------
    tuple[pd.DataFrame, list[str]]
        Frame with the columns of ``SOURCE_COLUMNS`` (own names) and the list of extra columns found.

    Raises
    ------
    VeoError
        If a column is missing, the file is empty, a row has no ``matchId``, ``team``, ``periodId`` or
        ``videoTimeMs``, or the file mixes matches, has an unknown team or an unknown period.
    """
    missing = [column for column in SOURCE_COLUMNS if column not in raw.columns]
    if missing:
        raise VeoError(f"Al fichero le faltan columnas: {', '.join(missing)}")
    if raw.empty:
        raise VeoError('El fichero no tiene ninguna fila')
    for column in ('matchId', 'team', 'periodId', 'videoTimeMs'):
        empty = int(raw[column].isna().sum())
        if empty:
            raise VeoError(f"Hay {empty} {'fila' if empty == 1 else 'filas'} sin {column}")
    matches = raw['matchId'].unique()
    if len(matches) > 1:
        raise VeoError(f'El fichero mezcla {len(matches)} partidos (matchId)')
    unknown = sorted(set(raw['team'].unique()) - {'Own', 'Opponent'})
    if unknown:
        raise VeoError(f"Equipo desconocido: {', '.join(map(str, unknown))}")
    periods = sorted(set(raw['periodId'].unique()) - {1, 2})
    if periods:
        raise VeoError(f"Hay filas de un periodo que no es 1 ni 2: {', '.join(map(str, periods))}")

    extra = [column for column in raw.columns if column not in SOURCE_COLUMNS]
    df = raw[list(SOURCE_COLUMNS)].rename(columns=SOURCE_COLUMNS).reset_index(drop=True)
    return df, extra


def get_attack_directions(df: pd.DataFrame) -> dict[int, int]:
    """Decide, per period, which goal ``Own`` attacks, voting with the rows next to the goal lines.

    Goal kicks and saves happen next to the goal of the team that makes them, and shots next to the rival's.
    Every row with an ``x`` other than 0.5 votes; the sign of the sum of the votes is the direction.

    Parameters
    ----------
    df : pd.DataFrame
        Frame returned by ``parse_source``.

    Returns
    -------
    dict[int, int]
        For each ``period_id``, ``1`` if ``Own`` attacks towards ``x = 1`` and ``-1`` if it attacks towards ``x = 0``.

    Raises
    ------
    VeoError
        If a period has no votes or a tied sum, or if the file has two periods with the same direction.
    """
    valid = df['x'].notna() & (df['x'] != 0.5)
    own_sign = df['team'].map({'Own': 1, 'Opponent': -1})
    near_own_goal = df['event_type'].isin(['FootballGoalKick', 'save'])
    near_rival_goal = df['event_type'] == 'FootballShot'
    toward_right = (df['x'] < 0.5).map({True: 1, False: -1})
    shot_toward_right = (df['x'] > 0.5).map({True: 1, False: -1})

    votes = pd.Series(0, index=df.index, dtype=int)
    votes[near_own_goal & valid] = toward_right
    votes[near_rival_goal & valid] = shot_toward_right
    votes = votes * own_sign.fillna(0).astype(int)

    directions = {}
    for period in sorted(df['period_id'].dropna().unique()):
        total = int(votes[df['period_id'] == period].sum())
        if total == 0:
            raise VeoError(
                f'No se puede decidir el sentido del ataque del periodo {int(period)}: '
                'no hay filas junto a las líneas de fondo o sus votos empatan'
            )
        directions[int(period)] = 1 if total > 0 else -1
    if len(directions) == 2 and len(set(directions.values())) == 1:
        raise VeoError(
            'No se puede decidir el sentido del ataque: los dos periodos salen en el mismo sentido '
            'y los equipos deberían cambiar de campo en el descanso'
        )
    return directions


def convert_coords(x: pd.Series, z: pd.Series, forward: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Scale Veo coordinates to a 105x68 pitch seen from the attacking team (towards ``cx = 105``).

    Parameters
    ----------
    x, z : pd.Series
        Veo coordinates, absolute and normalised (about 0 to 1).
    forward : pd.Series
        Boolean, true on the rows whose team attacks towards ``x = 1``; the others are turned 180 degrees.

    Returns
    -------
    tuple[pd.Series, pd.Series]
        ``cx`` and ``cy`` rounded to two decimals. Values outside the pitch are kept, and missing values stay missing.
    """
    length, width = PITCH_DIM
    cx = (x * length).where(forward, (1 - x) * length)
    cy = (z * width).where(forward, (1 - z) * width)
    return cx.round(2), cy.round(2)


def group_events(time_ms: pd.Series, tolerance: int = GROUP_TOLERANCE_MS) -> pd.Series:
    """Number the rows that happen at the same moment.

    A new group starts with the row that lies more than ``tolerance`` after the first row of the current group.

    Parameters
    ----------
    time_ms : pd.Series
        Times in milliseconds, sorted ascending.
    tolerance : int, default ``GROUP_TOLERANCE_MS``
        Maximum distance in milliseconds from the first row of a group.

    Returns
    -------
    pd.Series
        Group number, from 1, with the index of ``time_ms``.
    """
    groups = []
    group = 0
    start = None
    for value in time_ms:
        if start is None or value - start > tolerance:
            group += 1
            start = value
        groups.append(group)
    return pd.Series(groups, index=time_ms.index, dtype='int64')


def build_actions(df: pd.DataFrame, game: dict, teams: dict[int, str]) -> pd.DataFrame:
    """Translate the rows of a Veo CSV into the frame of ``veo_games_actions``.

    Parameters
    ----------
    df : pd.DataFrame
        Frame returned by ``parse_source`` (read with plain types or already coerced by the source model).
    game : dict
        Row of ``teams_games`` with ``competition_id``, ``day``, ``id``, ``team_id`` and ``team_rival_id``.
    teams : dict[int, str]
        Team name by ``team_id``.

    Returns
    -------
    pd.DataFrame
        Columns ``ACTION_COLUMNS``, sorted by ``action_id``; integer columns are nullable ``Int64``.

    Raises
    ------
    VeoError
        If the attack direction of a period cannot be decided.
    """
    directions = get_attack_directions(df)
    data = df.reset_index(drop=True)
    data = data.iloc[pd.Series(data['video_time_ms'].astype('float64')).argsort(kind='stable').to_numpy()]
    data = data.reset_index(drop=True)

    def number(column: str) -> pd.Series:
        """Read a column of the sorted rows as ``float64``, with ``NaN`` for missing or non-numeric values.

        Parameters
        ----------
        column : str
            Column of ``data``.

        Returns
        -------
        pd.Series
            The values as floats, with the index of ``data``.
        """
        return pd.to_numeric(data[column], errors='coerce').astype('float64')

    video_time_ms = number('video_time_ms')
    forward = (data['period_id'].map(directions).astype('int64') * data['team'].map({'Own': 1, 'Opponent': -1})) > 0
    x, z = number('x'), number('z')
    cx, cy = convert_coords(x, z, forward)
    dx, dy = convert_coords(number('receiver_x'), number('receiver_z'), forward)

    split = number('period_id') - 1
    second = (number('period_time_ms') // 1000 + HALF_SECONDS * split)
    tsec = video_time_ms / 1000
    dtsec = number('receiver_time_ms') / 1000
    team_id = data['team'].map({'Own': game['team_id'], 'Opponent': game['team_rival_id']})
    action = data['event_type'].map(to_action)

    keeper_rows = action.isin(['save', 'goal_kick']) & data['player_jersey'].notna()
    keepers = {}
    for team, rows in data[keeper_rows].groupby(team_id[keeper_rows]):
        counts = rows['player_jersey'].astype('float64').value_counts()
        keepers[team] = counts[counts == counts.max()].index.min()
    keeper = team_id.map(keepers)
    is_keeper = keeper.notna() & (number('player_jersey') == keeper)

    actions = pd.DataFrame({
        'competition_id': game['competition_id'],
        'day': game['day'],
        'game_id': game['id'],
        'event_id': group_events(video_time_ms),
        'action_id': range(1, len(data) + 1),
        'veo_id': data['veo_id'],
        'team': team_id.map(teams),
        'player': None,
        'split': split,
        'minute': second // 60,
        'second': second,
        'action': action,
        'outcome': number('outcome'),
        'team_id': team_id,
        'position': is_keeper.map({True: 'gk', False: 'fp'}),
        'num': number('player_jersey'),
        'x': x,
        'z': z,
        'cx': cx,
        'cy': cy,
        'dnum': number('receiver_jersey'),
        'dx': dx,
        'dy': dy,
        'dtsec': dtsec,
        'distance': number('distance'),
        'degree': number('degree'),
        'shot_outcome': data['shot_outcome'],
        'assist': number('assist'),
        'tsec': tsec,
        'tsec_start': tsec,
        'tsec_end': dtsec.fillna(tsec),
    })
    for column in ['competition_id', 'day', 'game_id', 'event_id', 'action_id', 'split', 'minute', 'second',
                   'outcome', 'team_id', 'num', 'dnum', 'assist']:
        actions[column] = actions[column].astype('Int64')
    return actions[ACTION_COLUMNS]


# Events: from the actions of a game (rows of ``veo_games_actions``) to the own event model.

RESTARTS = ['throw_in', 'goal_kick', 'free_kick', 'corner_kick', 'kick_off', 'penalty_kick']
BALL_ACTIONS = ['pass', 'possession', 'interception', 'dribble', 'shot', 'loose', 'save']
STOPPAGES = ['out_of_play', 'foul', 'goal', *RESTARTS]
RECEPTION_WINDOW_S = GROUP_TOLERANCE_MS / 1000
TIME_EPSILON_S = 1e-6

PASS_EVENTS = {'throw_in': 'throwin', 'goal_kick': 'goal_kick', 'free_kick': 'free_kick_pass',
               'corner_kick': 'corner_pass'}
SHOT_EVENTS = {'free_kick': 'free_kick_shot', 'penalty_kick': 'penalty_shot'}
GOAL_CENTRE = (PITCH_DIM[0], PITCH_DIM[1] / 2)
SUB_ORDER = ['pickup', 'duel', 'pass', 'shot', 'interception', 'foul']
BUILDER_COLUMNS = ['action_id', 'tuple_id', 'event_type', 'event', 'success', 'outcome', 'dnum', 'dx', 'dy']
ACTION_TEXT_COLUMNS = ['veo_id', 'team', 'player', 'action', 'position', 'shot_outcome']
EVENT_TEXT_COLUMNS = ['team', 'player', 'action', 'event_type', 'event', 'outcome', 'position']
EVENT_INTEGER_COLUMNS = ['competition_id', 'day', 'game_id', 'event_id', 'sub_id', 'action_id', 'tuple_id', 'split',
                         'minute', 'second', 'success', 'team_id', 'num', 'dnum']


def _within(delta: float, limit: float) -> bool:
    """Tell whether a time difference is at most ``limit`` seconds, ignoring float rounding.

    Parameters
    ----------
    delta : float
        Time difference in seconds; ``NaN`` is never within.
    limit : float
        Tolerance in seconds.

    Returns
    -------
    bool
        ``True`` if ``delta <= limit``.
    """
    return bool(delta <= limit + TIME_EPSILON_S)


def _prepare_rows(actions: pd.DataFrame) -> pd.DataFrame:
    """Normalise the actions of one game into the ``rows`` every event builder receives.

    Parameters
    ----------
    actions : pd.DataFrame
        Actions with ``ACTION_COLUMNS``, as ``build_actions`` returns them or as they are read from the table:
        integer columns may be nullable ``Int64`` or floats with ``NaN``, and the index does not matter.

    Returns
    -------
    pd.DataFrame
        Copy sorted by ``action_id`` with a fresh ``0..n-1`` index. Every column except ``ACTION_TEXT_COLUMNS``
        is ``float64`` with ``NaN`` for missing values (so ``team_id``, ``num`` or ``event_id`` compare as floats);
        text columns are left as they are.
    """
    rows = actions.copy()
    for column in rows.columns:
        if column not in ACTION_TEXT_COLUMNS:
            rows[column] = pd.to_numeric(rows[column], errors='coerce').astype('float64')
    return rows.sort_values('action_id', kind='stable').reset_index(drop=True)


def _ball_after(rows: pd.DataFrame, action_id: int) -> tuple[float, str | None]:
    """Find which team has the ball after an action.

    Walks the rows of the same ``split`` with a greater ``action_id``. The first one whose action is in
    ``BALL_ACTIONS`` decides: its ``team_id`` if it comes ``NEXT_WINDOW_S`` or less after the action, else ``NaN``.
    A row in ``STOPPAGES`` (``out_of_play``, ``foul``, ``goal`` or a restart) found before it ends the search with
    ``NaN``. Rows of any other action are skipped.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).
    action_id : int
        Action from which to look forward.

    Returns
    -------
    tuple[float, str | None]
        The ``team_id`` that has the ball (a float, or ``NaN`` when it cannot be known) and the action of the row
        that ended the search (``'out_of_play'``, ``'foul'``, ``'goal'`` or a restart), or ``None`` when no
        stoppage ended it.
    """
    origin = rows[rows['action_id'] == action_id].iloc[0]
    later = rows[(rows['split'] == origin['split']) & (rows['action_id'] > action_id)]
    for row in later.itertuples(index=False):
        if row.action in BALL_ACTIONS:
            team = row.team_id if _within(row.tsec - origin['tsec'], NEXT_WINDOW_S) else math.nan
            return team, None
        if row.action in STOPPAGES:
            return math.nan, row.action
    return math.nan, None


def _restarts(rows: pd.DataFrame) -> pd.Series:
    """Match each restart with the ``pass`` or ``shot`` it qualifies.

    A restart qualifies the ``pass`` or ``shot`` of its team in its own ``event_id`` (the closest in time if there
    are several). A lone restart, without such a row, qualifies the first later ``pass`` of its team (``pass`` or
    ``shot`` for a ``free_kick``) in the same ``split``, if it comes ``RESTART_WINDOW_S`` or less after it;
    otherwise it qualifies nothing. A row gets at most one restart: the closest in time.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).

    Returns
    -------
    pd.Series
        Restart action (e.g. ``'throw_in'``) indexed by the integer ``action_id`` of the ``pass`` or ``shot`` row it
        qualifies; rows without a restart are absent, so look them up with ``.get(action_id)``.
    """
    best = {}
    kicks = rows[rows['action'].isin(['pass', 'shot'])]
    for restart in rows[rows['action'].isin(RESTARTS)].itertuples(index=False):
        mates = kicks[kicks['team_id'] == restart.team_id]
        together = mates[mates['event_id'] == restart.event_id]
        if together.empty:
            kinds = ['pass', 'shot'] if restart.action == 'free_kick' else ['pass']
            later = mates[(mates['split'] == restart.split) & (mates['action_id'] > restart.action_id)
                          & mates['action'].isin(kinds)]
            if later.empty or not _within(later['tsec'].iloc[0] - restart.tsec, RESTART_WINDOW_S):
                continue
            target = later.iloc[0]
        else:
            target = together.loc[(together['tsec'] - restart.tsec).abs().idxmin()]
        distance = abs(target['tsec'] - restart.tsec)
        key = int(target['action_id'])
        if key not in best or distance < best[key][0]:
            best[key] = (distance, restart.action)
    index = pd.Index(list(best), dtype='int64', name='action_id')
    return pd.Series([action for _, action in best.values()], index=index, dtype='object')


def _assists(rows: pd.DataFrame) -> set[int]:
    """Find the passes that are the assist of a goal.

    For each ``goal`` row with ``assist``, the last completed ``pass`` of its team and ``split`` before the goal
    whose ``num`` is that ``assist``.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).

    Returns
    -------
    set[int]
        ``action_id`` of the assisting passes.
    """
    completed = rows[(rows['action'] == 'pass') & (rows['outcome'] == 1)]
    found = set()
    for goal in rows[(rows['action'] == 'goal') & rows['assist'].notna()].itertuples(index=False):
        candidates = completed[(completed['team_id'] == goal.team_id) & (completed['split'] == goal.split)
                               & (completed['action_id'] < goal.action_id) & (completed['num'] == goal.assist)]
        if not candidates.empty:
            found.add(int(candidates['action_id'].iloc[-1]))
    return found


def _at_reception(rows: pd.DataFrame, passed: tuple, action: str, same_team: bool) -> bool:
    """Tell whether the receiver of a pass appears in an ``action`` row at the moment of the reception.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).
    passed : tuple
        The ``pass`` row (a named tuple from ``itertuples``).
    action : str
        Action to look for, e.g. ``'interception'`` or ``'foul_target'``.
    same_team : bool
        Look in the passer's team (``True``) or in the other team (``False``).

    Returns
    -------
    bool
        ``True`` if a row of that action and team with ``num == dnum`` lies ``RECEPTION_WINDOW_S`` or less from
        ``dtsec``; ``False`` without ``dnum`` or ``dtsec``.
    """
    if pd.isna(passed.dnum) or pd.isna(passed.dtsec):
        return False
    if same_team:
        team = rows['team_id'] == passed.team_id
    else:
        team = rows['team_id'].notna() & (rows['team_id'] != passed.team_id)
    found = rows[team & (rows['action'] == action) & (rows['num'] == passed.dnum)]
    return bool(((found['tsec'] - passed.dtsec).abs() <= RECEPTION_WINDOW_S + TIME_EPSILON_S).any())


def _receiver_shoots(rows: pd.DataFrame, passed: tuple) -> bool:
    """Tell whether the next action of the receiver of a pass is a shot.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).
    passed : tuple
        The ``pass`` row (a named tuple from ``itertuples``).

    Returns
    -------
    bool
        ``True`` if the first later row of the receiver (same team and ``split``, ``num == dnum``,
        ``tsec >= dtsec``) that is not a ``possession`` is a ``shot`` within ``NEXT_WINDOW_S`` of ``dtsec``.
    """
    if pd.isna(passed.dnum) or pd.isna(passed.dtsec):
        return False
    receiver = rows[(rows['team_id'] == passed.team_id) & (rows['num'] == passed.dnum)
                    & (rows['split'] == passed.split) & (rows['action_id'] > passed.action_id)
                    & (rows['tsec'] >= passed.dtsec - TIME_EPSILON_S) & (rows['action'] != 'possession')]
    if receiver.empty:
        return False
    first = receiver.iloc[0]
    return first['action'] == 'shot' and _within(first['tsec'] - passed.dtsec, NEXT_WINDOW_S)


def _goes_out(rows: pd.DataFrame, passed: tuple) -> bool:
    """Tell whether the ball goes out after a row: the next row of the same ``split`` and another ``event_id``.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).
    passed : tuple
        The row (a named tuple from ``itertuples``).

    Returns
    -------
    bool
        ``True`` if that next row is ``out_of_play``.
    """
    later = rows[(rows['split'] == passed.split) & (rows['action_id'] > passed.action_id)
                 & (rows['event_id'] != passed.event_id)]
    return not later.empty and later['action'].iloc[0] == 'out_of_play'


def _next_spot(rows: pd.DataFrame, passed: tuple) -> tuple[float, float]:
    """Find where the ball is next seen after a pass, in the passer's frame.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).
    passed : tuple
        The ``pass`` row (a named tuple from ``itertuples``).

    Returns
    -------
    tuple[float, float]
        ``cx`` and ``cy`` of the next row of the same ``split`` and another ``event_id`` with ``cx`` (the rows of
        the pass's own moment are not where the ball goes), turned (``105 - cx``, ``68 - cy``) if it belongs to the
        other team; ``NaN`` if there is none.
    """
    later = rows[(rows['split'] == passed.split) & (rows['action_id'] > passed.action_id)
                 & (rows['event_id'] != passed.event_id) & rows['cx'].notna()]
    if later.empty:
        return math.nan, math.nan
    spot = later.iloc[0]
    if pd.notna(spot['team_id']) and spot['team_id'] != passed.team_id:
        length, width = PITCH_DIM
        return round(length - spot['cx'], 2), round(width - spot['cy'], 2)
    return spot['cx'], spot['cy']


def _pass_outcome(rows: pd.DataFrame, passed: tuple, assists: set[int]) -> str | None:
    """Give the outcome of a ``pass`` event.

    Completed (Veo ``outcome`` 1): ``goal`` if it is an assist, ``shot`` if the receiver shoots next, ``foul`` if
    the receiver is fouled at the reception, else ``completed``. Failed (``outcome`` 0): ``out`` if the ball goes
    out next, ``interception`` if a rival intercepts it at the reception, ``loss`` if it has a receiver and no such
    interception, else ``None``. Without a Veo ``outcome``: ``None``.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).
    passed : tuple
        The ``pass`` row (a named tuple from ``itertuples``).
    assists : set[int]
        ``action_id`` of the assisting passes, from ``_assists``.

    Returns
    -------
    str | None
        The outcome, or ``None`` when it cannot be known.
    """
    if passed.outcome == 1:
        if int(passed.action_id) in assists:
            return 'goal'
        if _receiver_shoots(rows, passed):
            return 'shot'
        if _at_reception(rows, passed, 'foul_target', same_team=True):
            return 'foul'
        return 'completed'
    if passed.outcome == 0:
        if _goes_out(rows, passed):
            return 'out'
        if pd.notna(passed.dnum):
            return 'interception' if _at_reception(rows, passed, 'interception', same_team=False) else 'loss'
    return None


def _passes(rows: pd.DataFrame) -> pd.DataFrame:
    """Build one event per ``pass`` row.

    The event is ``pass`` / ``pass``, or the subtype of the restart that ``_restarts`` gives it (``PASS_EVENTS``;
    ``kick_off`` and ``penalty_kick`` keep ``pass``). ``success`` is Veo's ``outcome`` and the outcome comes from
    ``_pass_outcome``. A pass with an ``interception`` row of the same player (team and ``num``) in its
    ``event_id`` is instead one ``interception`` / ``interception_pass`` event, with the pass's ``success`` and
    destination and outcome ``recovery`` if completed, else ``out`` or ``loss``; the ``interception`` row itself
    must not produce another event. The destination is the receiver (``dnum``, ``dx``, ``dy``); without
    ``dx``, it is where the ball is next seen (``_next_spot``) and ``dnum`` stays as Veo gives it.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).

    Returns
    -------
    pd.DataFrame
        Columns ``BUILDER_COLUMNS``, one row per ``pass`` row, with ``tuple_id`` equal to ``action_id``.
    """
    restarts = _restarts(rows)
    assists = _assists(rows)
    interceptions = rows[(rows['action'] == 'interception') & rows['num'].notna()]
    records = []
    for passed in rows[rows['action'] == 'pass'].itertuples(index=False):
        dx, dy = (passed.dx, passed.dy) if pd.notna(passed.dx) else _next_spot(rows, passed)
        record = {
            'action_id': passed.action_id, 'tuple_id': passed.action_id, 'event_type': 'pass',
            'event': PASS_EVENTS.get(restarts.get(passed.action_id), 'pass'), 'success': passed.outcome,
            'outcome': _pass_outcome(rows, passed, assists), 'dnum': passed.dnum, 'dx': dx, 'dy': dy,
        }
        intercepted = interceptions[(interceptions['event_id'] == passed.event_id)
                                    & (interceptions['team_id'] == passed.team_id)
                                    & (interceptions['num'] == passed.num)]
        if not intercepted.empty:
            if passed.outcome == 1:
                outcome = 'recovery'
            else:
                outcome = 'out' if _goes_out(rows, passed) else 'loss'
            record.update(event_type='interception', event='interception_pass', outcome=outcome)
        records.append(record)
    return pd.DataFrame(records, columns=BUILDER_COLUMNS)


def _rivals(rows: pd.DataFrame, team_id: float) -> pd.Series:
    """Mark the rows of the team that is not ``team_id``.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``), or a subset of them.
    team_id : float
        Team of reference; ``NaN`` has no rival.

    Returns
    -------
    pd.Series
        Boolean mask with the index of ``rows``: ``True`` where ``team_id`` is known and differs from the given one.
    """
    if pd.isna(team_id):
        return pd.Series(False, index=rows.index)
    return rows['team_id'].notna() & (rows['team_id'] != team_id)


def _scoring_shots(rows: pd.DataFrame) -> tuple[set[int], list[int]]:
    """Match each ``goal`` row with the shot that scored it.

    The shots of a goal are those of its team and ``split`` that lie ``GOAL_WINDOW_S`` or less before it. If one of
    them has ``shot_outcome`` ``goal``, the goal is that shot (the last such one) and no other shot receives it;
    otherwise the last of them (by ``action_id``) is the goal; with none, the goal has no shot.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).

    Returns
    -------
    tuple[set[int], list[int]]
        ``action_id`` of the shots that are a goal, and ``action_id`` of the ``goal`` rows without a shot.
    """
    shots = rows[rows['action'] == 'shot']
    scoring, alone = set(), []
    for goal in rows[rows['action'] == 'goal'].itertuples(index=False):
        delay = goal.tsec - shots['tsec']
        before = shots[(shots['team_id'] == goal.team_id) & (shots['split'] == goal.split)
                       & (delay >= -TIME_EPSILON_S) & (delay <= GOAL_WINDOW_S + TIME_EPSILON_S)]
        if before.empty:
            alone.append(int(goal.action_id))
            continue
        tagged = before[before['shot_outcome'] == 'goal']
        scorer = tagged if not tagged.empty else before
        scoring.add(int(scorer['action_id'].iloc[-1]))
    return scoring, alone


def _shot_ending(rows: pd.DataFrame, shot: tuple, scored: bool) -> tuple[float, str | None, float]:
    """Tell how a shot ended, only from what Veo tags.

    In order of preference: ``goal`` if the shot has ``shot_outcome`` ``goal`` or ``scored`` is true; ``saved`` if a
    rival ``save`` lies between the shot and ``SAVE_WINDOW_S`` after it (``dnum`` is the keeper, the first such
    save); ``wide`` if the first row of the same ``split`` in a later ``event_id`` that is not a ``save`` is
    ``out_of_play`` and the first restart after that ``out_of_play`` is a rival ``goal_kick`` (rows of the shot's
    own ``event_id``, such as its restart, are skipped); otherwise it cannot be known.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).
    shot : tuple
        The ``shot`` row (a named tuple from ``itertuples``).
    scored : bool
        Whether a ``goal`` row is given to this shot (see ``_scoring_shots``).

    Returns
    -------
    tuple[float, str | None, float]
        ``success`` (1, 0 or ``NaN``), ``outcome`` (``'goal'``, ``'saved'``, ``'wide'`` or ``None``) and ``dnum``
        (the keeper's ``num`` on a save, else ``NaN``).
    """
    if scored or shot.shot_outcome == 'goal':
        return 1, 'goal', math.nan
    delay = rows['tsec'] - shot.tsec
    saves = rows[(rows['action'] == 'save') & _rivals(rows, shot.team_id) & (delay >= -TIME_EPSILON_S)
                 & (delay <= SAVE_WINDOW_S + TIME_EPSILON_S)]
    if not saves.empty:
        return 1, 'saved', saves.sort_values('tsec', kind='stable')['num'].iloc[0]
    later = rows[(rows['split'] == shot.split) & (rows['action_id'] > shot.action_id)
                 & (rows['event_id'] != shot.event_id)]
    played = later[later['action'] != 'save']
    if not played.empty and played['action'].iloc[0] == 'out_of_play':
        out_id = played['action_id'].iloc[0]
        restart = later[(later['action_id'] > out_id) & later['action'].isin(RESTARTS)].iloc[:1]
        if (restart['action'] == 'goal_kick').any() and _rivals(restart, shot.team_id).any():
            return 0, 'wide', math.nan
    return math.nan, None, math.nan


def _shots(rows: pd.DataFrame) -> pd.DataFrame:
    """Build one event per ``shot`` row, and one per ``goal`` row that has no shot.

    A ``shot`` row is ``shot`` / ``shot``, or ``free_kick_shot`` or ``penalty_shot`` when ``_restarts`` gives it a
    ``free_kick`` or a ``penalty_kick`` (``SHOT_EVENTS``). Its destination is the centre of the goal
    (``GOAL_CENTRE``) and ``success``, ``outcome`` and ``dnum`` come from ``_shot_ending``; the shot that
    ``_scoring_shots`` gives a ``goal`` row (the one tagged ``goal`` in the window, else the last shot of the team
    before the goal) is the goal even without ``shot_outcome``. A ``goal`` row
    without a ``shot`` of its team and ``split`` in the ``GOAL_WINDOW_S`` before it is a ``shot`` / ``shot`` event
    with ``success`` 1 and outcome ``goal``, so that no goal is lost; it has no destination, and since Veo gives
    such rows no coordinates, ``_finish`` leaves ``dx``, ``dy``, ``dst`` and ``dadv`` empty. The other ``goal``
    rows give nothing.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).

    Returns
    -------
    pd.DataFrame
        Columns ``BUILDER_COLUMNS``, with ``tuple_id`` equal to ``action_id``.
    """
    restarts = _restarts(rows)
    scoring, alone = _scoring_shots(rows)
    records = []
    for shot in rows[rows['action'] == 'shot'].itertuples(index=False):
        success, outcome, dnum = _shot_ending(rows, shot, int(shot.action_id) in scoring)
        records.append({
            'action_id': shot.action_id, 'tuple_id': shot.action_id, 'event_type': 'shot',
            'event': SHOT_EVENTS.get(restarts.get(shot.action_id), 'shot'), 'success': success,
            'outcome': outcome, 'dnum': dnum, 'dx': GOAL_CENTRE[0], 'dy': GOAL_CENTRE[1],
        })
    for action_id in alone:
        records.append({
            'action_id': action_id, 'tuple_id': action_id, 'event_type': 'shot', 'event': 'shot',
            'success': 1, 'outcome': 'goal', 'dnum': math.nan, 'dx': math.nan, 'dy': math.nan,
        })
    return pd.DataFrame(records, columns=BUILDER_COLUMNS)


def _fouls(rows: pd.DataFrame) -> pd.DataFrame:
    """Build one event per ``foul`` row.

    The event is ``foul`` / ``foul`` with ``success`` 0 and outcome ``foul``. ``dnum`` is the ``num`` of a rival
    ``foul_target`` row in the same ``event_id`` (the player who receives the foul). It is ``penalty`` (event and
    outcome) when the first restart of the same ``split`` after the foul is a rival ``penalty_kick`` and no other
    foul of the same team lies between them. A ``foul_target`` row gives no event of its own.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).

    Returns
    -------
    pd.DataFrame
        Columns ``BUILDER_COLUMNS``, one row per ``foul`` row, with ``tuple_id`` equal to ``action_id``; the
        destination is left empty (it is the origin).
    """
    fouls = rows[rows['action'] == 'foul']
    targets = rows[rows['action'] == 'foul_target']
    restarts = rows[rows['action'].isin(RESTARTS)]
    records = []
    for foul in fouls.itertuples(index=False):
        received = targets[(targets['event_id'] == foul.event_id) & _rivals(targets, foul.team_id)]
        name = 'foul'
        kick = restarts[(restarts['split'] == foul.split) & (restarts['action_id'] > foul.action_id)].iloc[:1]
        if (kick['action'] == 'penalty_kick').any() and _rivals(kick, foul.team_id).any():
            kick_id = kick['action_id'].iloc[0]
            between = fouls[(fouls['team_id'] == foul.team_id) & (fouls['action_id'] > foul.action_id)
                            & (fouls['action_id'] < kick_id)]
            if between.empty:
                name = 'penalty'
        records.append({
            'action_id': foul.action_id, 'tuple_id': foul.action_id, 'event_type': 'foul', 'event': name,
            'success': 0, 'outcome': name, 'dnum': received['num'].iloc[0] if not received.empty else math.nan,
            'dx': math.nan, 'dy': math.nan,
        })
    return pd.DataFrame(records, columns=BUILDER_COLUMNS)


DISPUTE_ACTIONS = ['duel', 'dribble', 'dribble_target', 'tackle', 'tackle_target']
DISPUTE_COUNTERPARTS = {'tackle': 'tackle_target', 'tackle_target': 'tackle', 'dribble': 'dribble_target',
                        'dribble_target': 'dribble'}
DISPUTE_SPECIFICITY = {'tackle': 0, 'dribble': 0, 'tackle_target': 1, 'dribble_target': 1, 'duel': 2}
DISPUTE_ROLES = {'tackle': 'tackle', 'dribble': 'dribble', 'tackle_target': 'dribble', 'dribble_target': 'tackle'}
DISPUTE_OPPOSITE = {'tackle': 'dribble', 'dribble': 'tackle'}
BALL_WON_ACTIONS = ['interception', 'possession', 'loose', 'save']


def _player(row: tuple) -> tuple[float | None, float | None]:
    """Identify the player of a row by team and shirt number.

    Parameters
    ----------
    row : tuple
        A row of the actions (a named tuple from ``itertuples`` or a ``pd.Series``).

    Returns
    -------
    tuple[float | None, float | None]
        ``(team_id, num)`` with ``None`` for a missing value, so that two keys compare equal when both are missing.
    """
    return (None if pd.isna(row.team_id) else row.team_id, None if pd.isna(row.num) else row.num)


def _success(team_after: float, team_id: float) -> float:
    """Tell whether a team keeps the ball, given the team that has it afterwards.

    Parameters
    ----------
    team_after : float
        Team that has the ball after the action, as ``_ball_after`` gives it (``NaN`` when it cannot be known).
    team_id : float
        Team of the player whose event it is.

    Returns
    -------
    float
        1 if both are known and equal, 0 if both are known and differ, else ``NaN``.
    """
    if pd.isna(team_after) or pd.isna(team_id):
        return math.nan
    return float(team_after == team_id)


def _pair_players(group: pd.DataFrame) -> list[list[tuple]]:
    """Split the players of the dispute rows of one ``event_id`` into disputes of one or two players.

    Players (``_player``) are paired one of each team, walking the rows by ``action_id``: first through a pair of
    rows (a ``tackle`` with a rival ``tackle_target``, a ``dribble`` with a rival ``dribble_target``), then through
    the ``duel`` rows of the players still free. A player left without a rival is a dispute of their own.

    Parameters
    ----------
    group : pd.DataFrame
        Rows of one ``event_id`` whose action is in ``DISPUTE_ACTIONS``, sorted by ``action_id``.

    Returns
    -------
    list[list[tuple]]
        One list per dispute with its one or two players, in the order of the first row of either of them.
    """
    partners = {}
    for counterparts in (DISPUTE_COUNTERPARTS, {'duel': 'duel'}):
        for row in group.itertuples(index=False):
            player = _player(row)
            if row.action not in counterparts or player in partners:
                continue
            mates = group[(group['action'] == counterparts[row.action]) & _rivals(group, row.team_id)]
            for mate in mates.itertuples(index=False):
                rival = _player(mate)
                if rival not in partners:
                    partners[player], partners[rival] = rival, player
                    break
    disputes, seen = [], set()
    for row in group.itertuples(index=False):
        player = _player(row)
        if player in seen:
            continue
        together = [player, partners[player]] if player in partners else [player]
        seen.update(together)
        disputes.append(together)
    return disputes


def _dispute_roles(dispute: pd.DataFrame, players: list[tuple]) -> dict[tuple, str]:
    """Give each player of a dispute their subtype: ``tackle``, ``dribble`` or ``duel``.

    With a ``tackle`` row, its player is ``tackle`` and the other ``dribble``; else, with a ``dribble`` row, its
    player is ``dribble`` and the other ``tackle``; else, with a ``*_target`` row, its player takes the side
    opposite to the name (``dribble`` for a ``tackle_target``) and the other the remaining one; else both are
    ``duel``. When a kind has several rows, the first one by ``action_id`` decides.

    Parameters
    ----------
    dispute : pd.DataFrame
        All the rows of the dispute, sorted by ``action_id``.
    players : list[tuple]
        Its one or two players (``_player`` keys).

    Returns
    -------
    dict[tuple, str]
        Subtype by player.
    """
    for kinds in (['tackle'], ['dribble'], ['tackle_target', 'dribble_target']):
        tagged = dispute[dispute['action'].isin(kinds)]
        if not tagged.empty:
            first = tagged.iloc[0]
            role = DISPUTE_ROLES[first['action']]
            return {player: role if player == _player(first) else DISPUTE_OPPOSITE[role] for player in players}
    return {player: 'duel' for player in players}


def _disputes(rows: pd.DataFrame) -> pd.DataFrame:
    """Build the ``duel`` events: one per player in a dispute, a tuple of two when the player has a rival.

    In each ``event_id`` the rows in ``DISPUTE_ACTIONS`` are split into disputes by ``_pair_players``; all the rows
    of the one or two players are one dispute, however many there are. Each player gives one event from their most
    specific row (``tackle`` or ``dribble``, then ``*_target``, then ``duel``; ``DISPUTE_SPECIFICITY``), which
    gives the ``action_id``, with the subtype of ``_dispute_roles``. The team that wins is the one ``_ball_after``
    finds after the last row of the dispute: its player has ``success`` 1 and the rival 0, both empty when it
    cannot be known. The outcome is ``out`` for both when an ``out_of_play`` ended the search; otherwise a winning
    ``tackle`` is ``recovery`` and its rival ``loss``; anything else is empty. The main row of a tuple is the
    winner's or, when unknown, the one with the lower ``action_id``; both rows take its ``action_id`` as
    ``tuple_id``, and ``dnum`` is the rival's ``num``. A lone player is a tuple of their own, without ``dnum``.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).

    Returns
    -------
    pd.DataFrame
        Columns ``BUILDER_COLUMNS``, one row per player and dispute; the destination is left empty (it is the
        origin).
    """
    candidates = rows[rows['action'].isin(DISPUTE_ACTIONS)]
    records = []
    for event_id in candidates['event_id'].unique():
        group = candidates[candidates['event_id'] == event_id]
        owners = [_player(row) for row in group.itertuples(index=False)]
        for players in _pair_players(group):
            dispute = group[[owner in players for owner in owners]]
            roles = _dispute_roles(dispute, players)
            team_after, cut = _ball_after(rows, dispute['action_id'].max())
            events = []
            for player in players:
                own = group[[owner == player for owner in owners]]
                source = own.assign(_specificity=own['action'].map(DISPUTE_SPECIFICITY)).sort_values(
                    ['_specificity', 'action_id'], kind='stable').iloc[0]
                events.append({'player': player, 'role': roles[player], 'action_id': source['action_id'],
                               'success': _success(team_after, source['team_id'])})
            winners = [item for item in events if item['success'] == 1]
            main = winners[0] if winners else min(events, key=lambda item: item['action_id'])
            tackle_won = any(item['role'] == 'tackle' for item in winners)
            for item in events:
                rivals = [other for other in events if other is not item]
                if cut == 'out_of_play':
                    outcome = 'out'
                elif tackle_won:
                    outcome = 'recovery' if item['success'] == 1 else 'loss'
                else:
                    outcome = None
                rival_num = rivals[0]['player'][1] if rivals else None
                records.append({
                    'action_id': item['action_id'], 'tuple_id': main['action_id'], 'event_type': 'duel',
                    'event': item['role'], 'success': item['success'], 'outcome': outcome,
                    'dnum': math.nan if rival_num is None else rival_num, 'dx': math.nan, 'dy': math.nan,
                })
    return pd.DataFrame(records, columns=BUILDER_COLUMNS)


def _ball_won(rows: pd.DataFrame) -> pd.DataFrame:
    """Build the ``interception`` and ``pickup`` events: at most one per player and ``event_id``.

    The rows in ``BALL_WON_ACTIONS`` are grouped by ``event_id`` and player (``_player``). Some rows do not count:
    a ``possession`` of a team with a completed ``pass`` whose ``dtsec`` lies ``RECEPTION_WINDOW_S`` or less from
    it (the reception, already the destination of the pass), and a ``save`` with a rival ``shot`` in the
    ``SAVE_WINDOW_S`` before it (already the outcome of the shot). A player whose ``interception`` belongs to a
    ``pass`` of theirs in the same ``event_id`` already has their ``interception_pass`` event (``_passes``), so
    none of their rows gives another. With the rows that count, the event is ``interception`` / ``interception``
    from the first ``interception`` row if there is one, else ``pickup`` / ``pickup`` from the first row.
    ``success`` comes from ``_ball_after`` after the player's last row of the group (counted or not): 1 if their
    team has the ball, 0 if the rival has it, empty if it cannot be known. The outcome is ``out`` when an
    ``out_of_play`` ended that search, else ``recovery`` (``posession`` in a ``pickup``) or ``loss``.

    Parameters
    ----------
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).

    Returns
    -------
    pd.DataFrame
        Columns ``BUILDER_COLUMNS``, with ``tuple_id`` equal to ``action_id`` and the destination left empty.
    """
    passes = rows[rows['action'] == 'pass']
    completed = passes[passes['outcome'] == 1]
    shots = rows[rows['action'] == 'shot']

    def absorbed(row: tuple) -> bool:
        """Tell whether an ``interception`` row is part of a ``pass`` of the same player (see ``_passes``).

        Parameters
        ----------
        row : tuple
            A row of ``BALL_WON_ACTIONS`` (a named tuple from ``itertuples``).

        Returns
        -------
        bool
            ``True`` for an ``interception`` with ``num`` and a ``pass`` of the same team and ``num`` in its
            ``event_id``.
        """
        return row.action == 'interception' and pd.notna(row.num) and bool(
            ((passes['event_id'] == row.event_id) & (passes['team_id'] == row.team_id)
             & (passes['num'] == row.num)).any())

    def counts(row: tuple) -> bool:
        """Tell whether a row counts towards a ball-won event.

        Parameters
        ----------
        row : tuple
            A row of ``BALL_WON_ACTIONS`` (a named tuple from ``itertuples``).

        Returns
        -------
        bool
            ``False`` for the reception of a completed pass and for the save that follows a shot, else ``True``.
        """
        if row.action == 'possession':
            return not bool(((completed['team_id'] == row.team_id)
                             & ((completed['dtsec'] - row.tsec).abs() <= RECEPTION_WINDOW_S + TIME_EPSILON_S)).any())
        if row.action == 'save':
            delay = row.tsec - shots['tsec']
            return not bool((_rivals(shots, row.team_id) & (delay >= -TIME_EPSILON_S)
                             & (delay <= SAVE_WINDOW_S + TIME_EPSILON_S)).any())
        return True

    groups = {}
    for row in rows[rows['action'].isin(BALL_WON_ACTIONS)].itertuples(index=False):
        groups.setdefault((row.event_id, _player(row)), []).append(row)
    records = []
    for group in groups.values():
        counted = [row for row in group if counts(row)]
        if not counted or any(absorbed(row) for row in group):
            continue
        interceptions = [row for row in counted if row.action == 'interception']
        source = interceptions[0] if interceptions else counted[0]
        name = 'interception' if interceptions else 'pickup'
        team_after, cut = _ball_after(rows, group[-1].action_id)
        success = _success(team_after, source.team_id)
        if cut == 'out_of_play':
            outcome = 'out'
        elif pd.isna(success):
            outcome = None
        elif success == 1:
            outcome = 'recovery' if interceptions else 'posession'
        else:
            outcome = 'loss'
        records.append({
            'action_id': source.action_id, 'tuple_id': source.action_id, 'event_type': name, 'event': name,
            'success': success, 'outcome': outcome, 'dnum': math.nan, 'dx': math.nan, 'dy': math.nan,
        })
    return pd.DataFrame(records, columns=BUILDER_COLUMNS)


# The builders, called in this order by ``build_events``; a new one is defined above and appended here.
BUILDERS = [_passes, _shots, _fouls, _disputes, _ball_won]


def _typed_events(events: pd.DataFrame) -> pd.DataFrame:
    """Order the columns as ``EVENT_COLUMNS`` and give them the table's types.

    Parameters
    ----------
    events : pd.DataFrame
        Events with (at least) the columns of ``EVENT_COLUMNS``; missing ones are added empty.

    Returns
    -------
    pd.DataFrame
        ``EVENT_INTEGER_COLUMNS`` as nullable ``Int64``, ``EVENT_TEXT_COLUMNS`` untouched, the rest ``float64``.
    """
    events = events.reindex(columns=EVENT_COLUMNS)
    for column in EVENT_COLUMNS:
        if column in EVENT_TEXT_COLUMNS:
            continue
        values = pd.to_numeric(events[column], errors='coerce').astype('float64')
        events[column] = values.astype('Int64') if column in EVENT_INTEGER_COLUMNS else values
    return events


def _finish(events: pd.DataFrame, rows: pd.DataFrame) -> pd.DataFrame:
    """Complete the events the builders return and give them the shape of ``veo_games_events``.

    Each event takes from its action (joined by ``action_id``) the keys, ``event_id``, team, player, time,
    ``action``, ``position``, ``num``, ``cx`` and ``cy``. An empty ``dx`` or ``dy`` becomes ``cx`` or ``cy`` (the
    destination is the origin). ``dst`` is the distance from origin to destination with one decimal and ``dadv``
    is ``dx - cx``. ``sub_id`` numbers the events of each ``event_id`` by ``event_type`` in ``SUB_ORDER``, then by
    ``tuple_id`` (the two rows of a tuple stay together), then the main row of the tuple (``action_id == tuple_id``)
    first, then by ``action_id``.

    Parameters
    ----------
    events : pd.DataFrame
        Rows with ``BUILDER_COLUMNS``, as builders return them (several builders' output put together).
    rows : pd.DataFrame
        Actions of the game as builders receive them (see ``_prepare_rows``).

    Returns
    -------
    pd.DataFrame
        Columns ``EVENT_COLUMNS`` typed by ``_typed_events``, sorted by ``event_id`` and ``sub_id``, index ``0..n-1``.
    """
    data = events[BUILDER_COLUMNS].copy()
    for column in ['action_id', 'tuple_id', 'success', 'dnum', 'dx', 'dy']:
        data[column] = pd.to_numeric(data[column], errors='coerce').astype('float64')
    inherited = [column for column in EVENT_COLUMNS if column in ACTION_COLUMNS and column not in BUILDER_COLUMNS]
    data = data.merge(rows[['action_id', *inherited]], on='action_id', how='left', validate='many_to_one')

    data['dx'] = data['dx'].fillna(data['cx'])
    data['dy'] = data['dy'].fillna(data['cy'])
    data['dst'] = np.hypot(data['dx'] - data['cx'], data['dy'] - data['cy']).round(1)
    data['dadv'] = (data['dx'] - data['cx']).round(2)

    rank = data['event_type'].map({name: i for i, name in enumerate(SUB_ORDER)}).astype('float64')
    data['_rank'] = rank.fillna(len(SUB_ORDER))
    data['_partner'] = data['action_id'] != data['tuple_id']
    data = data.sort_values(['event_id', '_rank', 'tuple_id', '_partner', 'action_id'],
                            kind='stable').reset_index(drop=True)
    data['sub_id'] = data.groupby('event_id').cumcount() + 1
    return _typed_events(data)


def build_events(actions: pd.DataFrame) -> pd.DataFrame:
    """Translate the actions of one game into the events of ``veo_games_events``.

    Every function of ``BUILDERS`` is called in order with the normalised rows (``_prepare_rows``) and returns
    ``BUILDER_COLUMNS``: one row per event, with ``action_id`` (the action it comes from), ``tuple_id``,
    ``event_type``, ``event``, ``success``, ``outcome``, ``dnum``, ``dx`` and ``dy``, or no rows. ``_finish``
    completes what they return together.

    Parameters
    ----------
    actions : pd.DataFrame
        Actions of one game with ``ACTION_COLUMNS``, as ``build_actions`` returns them or as they are read from
        ``veo_games_actions`` (integer columns ``Int64`` or float, any index).

    Returns
    -------
    pd.DataFrame
        Columns ``EVENT_COLUMNS`` sorted by ``event_id`` and ``sub_id``; an empty frame with those columns when
        there are no actions or no events.
    """
    if actions.empty:
        return _typed_events(pd.DataFrame(columns=EVENT_COLUMNS))
    rows = _prepare_rows(actions)
    records = []
    for builder in BUILDERS:
        records.extend(builder(rows).to_dict('records'))
    if not records:
        return _typed_events(pd.DataFrame(columns=EVENT_COLUMNS))
    return _finish(pd.DataFrame(records, columns=BUILDER_COLUMNS), rows)
