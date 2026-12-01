"""Synthetic rows in the shape of a Veo event CSV, for tests."""
import numpy as np
import pandas as pd

from mtpy.lib.veo import ACTION_COLUMNS, group_events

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


def match_rows(*extra: dict) -> pd.DataFrame:
    """Build a minimal synthetic match and append the ``extra`` rows.

    The match has two periods with a decidable attack direction, a pass with a receiver and a penalty.

    Parameters
    ----------
    *extra : dict
        Rows (overrides keyed by Veo header) appended after the seven base rows.

    Returns
    -------
    pd.DataFrame
        The seven base rows followed by ``extra``.
    """
    return veo_rows(
        {'eventType': 'FootballGoalKick', 'x': 0.02, 'playerJersey': 13, 'periodTimeMs': 1000},
        {'eventType': 'pass', 'outcome': 1, 'x': 0.6, 'z': 0.25, 'periodTimeMs': 61500, 'attr_receiver_x': 0.4,
         'attr_receiver_z': 0.5, 'attr_receiver_jersey': 15, 'attr_receiver_timestamp_ms': 1048000},
        {'eventType': 'possession', 'x': 0.4, 'z': 0.5, 'playerJersey': 15, 'periodTimeMs': 63000},
        {'eventType': 'FootballGoalKick', 'team': 'Opponent', 'x': 0.98, 'playerJersey': 1, 'periodTimeMs': 90000},
        {'eventType': 'FootballGoalKick', 'x': 0.98, 'playerJersey': 13, 'periodId': 2, 'periodTimeMs': 5000},
        {'eventType': 'FootballPenaltyKick', 'x': 0.1, 'z': 0.25, 'playerJersey': 10, 'periodId': 2, 'periodTimeMs': 9000},
        {'eventType': 'FootballShot', 'x': 0.1, 'z': 0.25, 'playerJersey': 10, 'periodId': 2, 'periodTimeMs': 9050},
        *extra,
    )


ACTION_INTEGER_COLUMNS = ['competition_id', 'day', 'game_id', 'event_id', 'action_id', 'split', 'minute', 'second',
                          'outcome', 'team_id', 'num', 'dnum', 'assist']
ACTION_TEXT_COLUMNS = ['veo_id', 'team', 'player', 'action', 'position', 'shot_outcome']


def make_actions(*rows: dict) -> pd.DataFrame:
    """Build actions as they come out of ``veo_games_actions``, one per dictionary.

    Defaults of row ``i``: action ``pass`` by player 8 (``fp``) of team 1 at (50, 34), first half, ``tsec``
    ``10 + 10 * i``, ``second`` its integer part, ``minute`` ``second // 60``, ``tsec_start`` and ``tsec_end``
    equal to ``tsec`` and the keys of ``GAME``; ``team`` is the name of ``team_id`` in ``TEAM_NAMES`` and every
    other column is empty. The rows are then sorted by ``tsec`` (stable), ``action_id`` numbers them from 1 and
    ``event_id`` groups them with ``group_events``; both are always computed, never taken from ``rows``.

    Parameters
    ----------
    *rows : dict
        Values that override the defaults of each row, keyed by column of ``ACTION_COLUMNS``.

    Returns
    -------
    pd.DataFrame
        Columns ``ACTION_COLUMNS``; integer columns are nullable ``Int64`` and the others float or object.
    """
    data = []
    for i, row in enumerate(rows):
        tsec = row.get('tsec', 10 + 10 * i)
        base = {column: None for column in ACTION_COLUMNS}
        base.update({
            'competition_id': GAME['competition_id'], 'day': GAME['day'], 'game_id': GAME['id'],
            'action': 'pass', 'team_id': 1, 'num': 8, 'position': 'fp', 'split': 0,
            'tsec': tsec, 'second': int(tsec), 'tsec_start': tsec, 'tsec_end': tsec, 'cx': 50, 'cy': 34,
        })
        base.update(row)
        if 'team' not in row:
            base['team'] = TEAM_NAMES.get(base['team_id'])
        if 'minute' not in row:
            base['minute'] = base['second'] // 60
        data.append(base)

    actions = pd.DataFrame(data, columns=ACTION_COLUMNS)
    for column in ACTION_COLUMNS:
        if column not in ACTION_TEXT_COLUMNS:
            actions[column] = pd.to_numeric(actions[column], errors='coerce').astype('float64')
    actions = actions.sort_values('tsec', kind='stable').reset_index(drop=True)
    actions['action_id'] = range(1, len(actions) + 1)
    actions['event_id'] = group_events(actions['tsec'] * 1000)
    for column in ACTION_INTEGER_COLUMNS:
        actions[column] = actions[column].astype('float64').astype('Int64')
    return actions
