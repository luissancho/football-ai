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
