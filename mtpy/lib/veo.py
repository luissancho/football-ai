"""Constants and CSV reading for the event files exported by Veo."""
import re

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
        If a column is missing, the file is empty, mixes matches, has an unknown team or an unknown period.
    """
    missing = [column for column in SOURCE_COLUMNS if column not in raw.columns]
    if missing:
        raise VeoError(f"Al fichero le faltan columnas: {', '.join(missing)}")
    if raw.empty:
        raise VeoError('El fichero no tiene ninguna fila')
    matches = raw['matchId'].dropna().unique()
    if len(matches) > 1:
        raise VeoError(f'El fichero mezcla {len(matches)} partidos (matchId)')
    unknown = sorted(set(raw['team'].dropna().unique()) - {'Own', 'Opponent'})
    if unknown:
        raise VeoError(f"Equipo desconocido: {', '.join(map(str, unknown))}")
    periods = sorted(set(raw['periodId'].dropna().unique()) - {1, 2})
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
