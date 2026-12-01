import pandas as pd
import pytest

from mtpy.lib import veo
from mtpy.models import football as models
from mtpy.models.sources import football as sources
from tests.veo_samples import GAME, TEAM_NAMES, veo_rows


def test_veo_models_follow_the_instat_event_tables(fresh_app):
    """Las tablas de Veo tienen su clave y sus columnas, y la de eventos es idéntica a la de Instat."""
    actions, events, instat = models.VeoGamesActions(), models.VeoGamesEvents(), models.InstatGamesEvents()
    assert actions.table == 'football.veo_games_actions' and events.table == 'football.veo_games_events'
    assert actions.key == actions.sort == ['competition_id', 'day', 'game_id', 'event_id', 'action_id']
    assert actions.columns == veo.ACTION_COLUMNS and events.columns == veo.EVENT_COLUMNS
    assert events.meta == instat.meta and events.key == instat.key and events.sort == instat.sort
    assert sources.VeoGamesActions().columns == list(veo.SOURCE_COLUMNS.values())
    assert len(veo.SOURCE_COLUMNS) == 25 and len(veo.KNOWN_ACTIONS) == 21


@pytest.mark.parametrize('name, action', [
    ('pass', 'pass'), ('FootballThrowIn', 'throw_in'), ('FootballOutOfPlay', 'out_of_play'),
    ('tackle_target', 'tackle_target'), ('FootballShot', 'shot'), ('FootballPenaltyKick', 'penalty_kick'),
])
def test_veo_event_types_become_snake_case_actions(name, action):
    """El tipo de Veo pasa a minúsculas con guiones bajos y sin el prefijo `Football`."""
    assert veo.to_action(name) == action


def test_parse_source_renames_the_veo_columns_and_reports_the_new_ones():
    """`parse_source` devuelve las 25 columnas con su nombre propio y nombra las que Veo haya añadido."""
    raw = veo_rows({}, {'eventType': 'possession'}).assign(attr_new=1)
    df, extra = veo.parse_source(raw)
    assert list(df.columns) == list(veo.SOURCE_COLUMNS.values()) and extra == ['attr_new']
    assert df.event_type.tolist() == ['pass', 'possession']


@pytest.mark.parametrize('change, word', [
    (lambda raw: raw.drop(columns=['videoTimeMs']), 'videoTimeMs'),
    (lambda raw: raw.assign(matchId=['m1', 'm2']), 'matchId'),
    (lambda raw: raw.assign(team=['Own', 'Home']), 'Home'),
    (lambda raw: raw.assign(periodId=[1, 3]), 'periodo'),
    (lambda raw: raw.iloc[:0], 'ninguna fila'),
])
def test_parse_source_rejects_a_file_it_cannot_trust(change, word):
    """Un CSV sin una columna, con dos partidos, con otro equipo, con otro periodo o vacío se rechaza diciendo por qué."""
    with pytest.raises(veo.VeoError, match=word):
        veo.parse_source(change(veo_rows({}, {})))


def test_attack_direction_comes_from_the_rows_next_to_each_goal_line():
    """Saques de puerta y paradas están junto a la portería propia y los tiros junto a la rival."""
    df, _ = veo.parse_source(veo_rows(
        {'eventType': 'FootballGoalKick', 'x': 0.02},
        {'eventType': 'FootballShot', 'team': 'Opponent', 'x': 0.10},
        {'eventType': 'save', 'x': 0.99, 'periodId': 2},
        {'eventType': 'FootballShot', 'x': 0.15, 'periodId': 2},
    ))
    assert veo.get_attack_directions(df) == {1: 1, 2: -1}


def test_a_file_with_one_period_gets_its_direction():
    """Con un solo periodo grabado no se exige el cambio de campo."""
    df, _ = veo.parse_source(veo_rows({'eventType': 'FootballGoalKick', 'x': 0.98}))
    assert veo.get_attack_directions(df) == {1: -1}


@pytest.mark.parametrize('rows', [
    [{'eventType': 'pass'}],
    [{'eventType': 'FootballGoalKick', 'x': 0.02}, {'eventType': 'FootballGoalKick', 'x': 0.98}],
    [{'eventType': 'FootballGoalKick', 'x': 0.02}, {'eventType': 'FootballGoalKick', 'x': 0.02, 'periodId': 2}],
    [{'eventType': 'FootballGoalKick', 'x': float('nan')}],
])
def test_an_attack_direction_that_cannot_be_trusted_is_an_error(rows):
    """Sin filas junto a las líneas de fondo, con empate o sin cambio de campo, no se cargan coordenadas."""
    df, _ = veo.parse_source(veo_rows(*rows))
    with pytest.raises(veo.VeoError, match='sentido del ataque'):
        veo.get_attack_directions(df)


def test_coordinates_turn_with_the_attacking_team():
    """El equipo que ataca hacia x = 1 se escala; el otro gira 180 grados. No se recorta ni se rellena."""
    x, z = pd.Series([0.6, 0.1, 1.02, float('nan')]), pd.Series([0.25, 0.25, -0.03, 0.5])
    cx, cy = veo.convert_coords(x, z, pd.Series([True, False, True, True]))
    assert cx.iloc[:3].tolist() == pytest.approx([63.0, 94.5, 107.1], abs=0.01)
    assert cy.iloc[:3].tolist() == pytest.approx([17.0, 51.0, -2.04], abs=0.01)
    assert pd.isna(cx.iloc[3])
