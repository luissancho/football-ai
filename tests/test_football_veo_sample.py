import os

import pandas as pd
import pytest

from mtpy.lib import veo
from tests.veo_samples import GAME, TEAM_NAMES

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
PATHS = [
    os.path.join(ROOT, 'files', 'veo', 'es-2627', 'CDL', 'veo-events-es-2627-5-3-12-cdl-a-bez.csv'),
    os.path.join(ROOT, 'files', 'events', 'veo-L12-bezana-laredo-2026-11-21.csv'),
]


@pytest.fixture(scope='module')
def match():
    """Fuente, acciones y eventos del Bezana-Laredo real, o el test se salta si el fichero no está en `files/`."""
    path = next((p for p in PATHS if os.path.exists(p)), None)
    if path is None:
        pytest.skip('El CSV de Veo del partido no está en files/')
    source, _ = veo.parse_source(pd.read_csv(path, encoding='utf-8-sig'))
    actions = veo.build_actions(source, GAME, TEAM_NAMES)
    return source, actions, veo.build_events(actions)


def test_the_real_match_loads_with_its_attack_directions(match):
    """2.220 acciones, y el Laredo ataca hacia x = 1 en la primera parte y hacia x = 0 en la segunda."""
    source, actions, _ = match
    assert len(actions) == 2220 and veo.get_attack_directions(source) == {1: 1, 2: -1}
    first = actions[actions.action == 'pass'].iloc[0]
    assert (first.team_id, first.num, first.dnum) == (1, 8, 15)
    assert (first.cx, first.cy, first.dx, first.dy) == pytest.approx((56.0, 36.3, 32.3, 34.5), abs=0.1)
    penalty = actions[actions.action == 'penalty_kick'].iloc[0]
    assert (penalty.split, penalty.cx) == (1, pytest.approx(94.7, abs=0.1))


def test_the_real_match_has_its_shots_goals_and_fouls(match):
    """18 tiros (4 goles, 4 paradas, 8 fuera y 2 sin desenlace) y 27 faltas, una de ellas penalti."""
    events = match[2]
    shots = events[events.event_type == 'shot']
    assert shots.outcome.fillna('-').value_counts().to_dict() == {'wide': 8, 'goal': 4, 'saved': 4, '-': 2}
    assert shots[shots.outcome == 'goal'].team_id.value_counts().to_dict() == {1: 3, 2: 1}
    fouls = events[events.event_type == 'foul']
    assert len(fouls) == 27 and fouls.event.value_counts().to_dict() == {'foul': 26, 'penalty': 1}
    penalty = fouls[fouls.event == 'penalty'].iloc[0]
    assert (penalty.team_id, penalty.num) == (2, 4) and penalty.tsec == pytest.approx(6497.133)


def test_the_real_match_keeps_the_model_consistent(match):
    """Cada pase de Veo da un evento, las tuplas tienen dos filas de equipos distintos y no hay claves repetidas."""
    _, actions, events = match
    passes = events[events.action == 'pass']
    assert len(passes) == 956 == (actions.action == 'pass').sum()
    assert set(passes.event_type) <= {'pass', 'interception'}
    assert not events.duplicated(['event_id', 'sub_id']).any() and not events.duplicated('action_id').any()
    tuples = events.groupby('tuple_id').team_id.agg(['size', 'nunique'])
    assert tuples['size'].max() == 2 and (tuples[tuples['size'] == 2]['nunique'] == 2).all()
    assert set(events.event_type) <= {'pass', 'shot', 'foul', 'duel', 'interception', 'pickup'}
    assert not events.action.isin(['out_of_play', 'throw_in', 'goal_kick', 'corner_kick', 'free_kick', 'kick_off',
                                   'penalty_kick', 'foul_target']).any()
