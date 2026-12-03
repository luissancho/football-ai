import os

import pandas as pd
import pytest

from mtpy.lib import veo, veo_game
from mtpy.lib.veo_plays import build_plays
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


@pytest.fixture(scope='module')
def plays(match):
    """Jugadas y eventos con su jugada del Bezana-Laredo real, calculados con `build_plays`."""
    _, actions, events = match
    return build_plays(actions, events)


def test_the_real_match_plays_never_cross_half_time_nor_overlap(match, plays):
    """Cada jugada es de una sola parte, y en cada parte ninguna termina después de que empiece la siguiente."""
    _, actions, _ = match
    table, played = plays
    assert not table.empty and table.split.notna().all()
    halves = played.dropna(subset=['play_id']).groupby('play_id').split.nunique()
    assert (halves == 1).all()
    for _, half in table.sort_values('play_id').groupby('split'):
        assert (half.tsec_end.iloc[:-1].to_numpy() <= half.tsec_start.iloc[1:].to_numpy()).all()
        assert (half.tsec_start.diff().dropna() >= 0).all()


def test_the_real_match_shots_are_in_plays_of_their_team(plays):
    """Todo tiro tiene jugada, y esa jugada es de su mismo equipo."""
    played = plays[1]
    shots = played[played.event_type == 'shot']
    assert not shots.empty and shots.play_id.notna().all()
    assert (shots.play_team_id.astype(int) == shots.team_id.astype(int)).all()


def test_the_real_match_losses_and_recoveries_pair_up(plays):
    """Las pérdidas del Laredo son tantas como las recuperaciones del Bezana, y al revés."""
    table, played = plays
    laredo, bezana = GAME['team_id'], GAME['team_rival_id']
    assert len(veo_game.losses(played, table, laredo)) == len(veo_game.recoveries(played, table, bezana)) > 0
    assert len(veo_game.losses(played, table, bezana)) == len(veo_game.recoveries(played, table, laredo)) > 0


def test_the_real_match_has_no_phantom_restart_plays(plays):
    """Ninguna jugada acaba en un saque de su propio equipo a menos de 0,2 s de su inicio."""
    table = plays[0].sort_values('play_id')
    following = table.groupby('split').team_id.shift(-1)
    restarted = table[table.end.isin(veo.RESTARTS) & (following == table.team_id)]
    phantom = restarted[restarted.duration < veo.GROUP_TOLERANCE_MS / 1000]
    assert phantom.empty, phantom[['play_id', 'team', 'end', 'tsec_start', 'tsec_end']].to_string()


def test_the_real_match_plays_match_the_review_with_the_video(plays):
    """Tras la revisión con el vídeo (6.10 del diseño): 222 jugadas, 7 contraataques (los que Luis dio por buenos), 16 con tiro, los tres saques de banda apuntados tarde, la recogida del portero que corta la jugada del rival y el 59,4 % de posesión del Laredo."""
    table, played = plays
    laredo, bezana = GAME['team_id'], GAME['team_rival_id']
    assert table.team_id.value_counts().to_dict() == {laredo: 110, bezana: 112}
    assert table.groupby(['team_id', 'play_type']).size().to_dict() == {
        (laredo, 'corner'): 4, (laredo, 'counter'): 6, (laredo, 'free_kick'): 5, (laredo, 'penalty'): 1,
        (laredo, 'positional'): 77, (laredo, 'throwin'): 17,
        (bezana, 'corner'): 1, (bezana, 'counter'): 1, (bezana, 'free_kick'): 3, (bezana, 'positional'): 104,
        (bezana, 'throwin'): 3,
    }
    counters = table[table.play_type == 'counter']
    assert counters.tsec_start.tolist() == pytest.approx([1214.0, 2405.633, 3245.333, 4704.0, 6406.167, 6732.267,
                                                         6781.767], abs=0.01)
    assert int((table.shots > 0).sum()) == int(table.shots.sum()) == 16
    assert int((counters.shots > 0).sum()) == 2
    late = table[table.tsec_start.round(2).isin([1633.07, 2161.5, 6623.7])]
    assert late.restart.tolist() == ['throw_in'] * 3 and late.team_id.tolist() == [laredo, laredo, bezana]
    keeper = table[(table.tsec_start - 6312.8).abs() < 0.1]
    assert keeper.team_id.tolist() == [bezana] and keeper.restart.isna().all()
    previous = table[table.play_id == keeper.play_id.iloc[0] - 1].iloc[0]
    assert (previous.team_id, previous.end, previous.event_type) == (laredo, 'rival', 'duel')
    assert veo_game.possession(table)[laredo] == pytest.approx(0.5941, abs=0.0001)
    assert len(veo_game.losses(played, table, laredo)) == len(veo_game.recoveries(played, table, bezana)) == 51
    assert len(veo_game.losses(played, table, bezana)) == len(veo_game.recoveries(played, table, laredo)) == 53
