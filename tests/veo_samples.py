"""Synthetic rows in the shape of a Veo event CSV, for tests."""
import numpy as np
import pandas as pd

GAME = {'competition_id': 3, 'day': 12, 'id': 99, 'team_id': 1, 'team_rival_id': 2, 'loc': 'away',
        'score_team': 3, 'score_rival': 1}
TEAM_NAMES = {1: 'CD Laredo', 2: 'CD Bezana'}

VEO_HEADERS = ['id', 'matchId', 'team', 'eventType', 'outcome', 'periodId', 'periodTimeMs', 'periodClock',
               'videoTimeMs', 'videoClock', 'x', 'z', 'playerJersey', 'createdAt', 'modifiedAt',
               'attr_degree', 'attr_distance', 'attr_receiver_id', 'attr_receiver_pts',
               'attr_receiver_timestamp_ms', 'attr_receiver_x', 'attr_receiver_z', 'attr_receiver_jersey',
               'attr_outcome', 'attr_FootballAssist']

VIDEO_OFFSET_MS = {1: 985000, 2: 4542000}


def veo_rows(*rows: dict) -> pd.DataFrame:
    """Build a frame with the 25 Veo headers, one row per dictionary.

    Parameters
    ----------
    *rows : dict
        Values that override the defaults of each row, keyed by Veo header.

    Returns
    -------
    pd.DataFrame
        One row per dictionary; unspecified columns hold defaults or NaN.
    """
    data = []
    for i, row in enumerate(rows):
        period = row.get('periodId', 1)
        period_time = row.get('periodTimeMs', i * 1000)
        base = {header: np.nan for header in VEO_HEADERS}
        base.update({
            'id': f'r{i}', 'matchId': 'm1', 'team': 'Own', 'eventType': 'pass', 'periodId': period,
            'periodTimeMs': period_time, 'periodClock': '', 'videoClock': '', 'createdAt': '',
            'videoTimeMs': VIDEO_OFFSET_MS.get(period, 0) + period_time,
            'x': 0.5, 'z': 0.5, 'playerJersey': 8
        })
        base.update(row)
        data.append(base)
    return pd.DataFrame(data, columns=VEO_HEADERS)
