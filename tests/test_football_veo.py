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
