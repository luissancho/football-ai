"""Tests de los pipelines de fútbol sin base de datos ni red: importación, chunks, lectura de ficheros y borrado.

La base de datos se sustituye por un adaptador SQL que anota las sentencias en lugar de ejecutarlas, y `files/` por
una carpeta temporal con la misma disposición (`catapult/`, `instat/`, `static/`).
"""
import glob
import json
import os
import sys

import pandas as pd
import pytest

from tests.veo_samples import GAME as VEO_GAME, match_rows, veo_rows

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
PIPELINES = sorted(
    os.path.basename(path)[:-3] for path in glob.glob(os.path.join(ROOT, 'mtpy', 'pipelines', '*.py'))
    if not os.path.basename(path).startswith('_')
)
GAME = {'competition_id': 3, 'day': 7, 'game_id': 99}
TEAMS = pd.DataFrame({'team_id': [1, 2], 'code': ['CDL', 'GIM']})
CATAPULT_GAME = {'competition_id': 3, 'day': 14, 'id': 99, 'team_id': 1, 'team_rival_id': 2, 'loc': 'away'}
VEO_CHUNK = 'es-2627-5-3-12-cdl-a-bez'
VEO_FILE = 'veo/es-2627/CDL/veo-events-es-2627-5-3-12-cdl-a-bez.csv'
VEO_TEAMS = pd.DataFrame({'team_id': [1, 2], 'code': ['CDL', 'BEZ'], 'name': ['CD Laredo', 'CD Bezana']})
VEO_WHERE = 'competition_id = 3 AND day = 12 AND game_id = 99'


def build_pipeline(name):
    """Pipeline `name` recién construido, resuelto por el registro de `mtpy.pipelines` como hace `pipeline.py`."""
    from mtpy import pipelines

    return getattr(pipelines, name)()


def write_file(root, relative, content=''):
    """Escribe `content` en `relative` bajo la carpeta de datos temporal, creando las carpetas que falten."""
    path = os.path.join(str(root), relative)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as handle:
        handle.write(content)


def stub_lookups(monkeypatch, pipeline):
    """Sustituye las consultas de competición y equipos del módulo del pipeline por valores fijos."""
    module = sys.modules[type(pipeline).__module__]
    monkeypatch.setattr(module, 'get_competition', lambda ckey: {'id': 3})
    monkeypatch.setattr(module, 'get_competitions_teams', lambda competition_id: TEAMS)


@pytest.mark.parametrize('name', PIPELINES)
def test_every_pipeline_imports_and_is_built_with_its_actions(football_app, name):
    """Cada fichero de `mtpy/pipelines` se importa y su pipeline se construye con las acciones de carga y borrado."""
    assert {'bulk', 'rebulk', 'remove'} <= set(build_pipeline(name).pipes)


def test_catapult_chunks_are_listed_from_the_catapult_folder(football_app, tmp_path):
    """`get_chunks` lista las sesiones guardadas en `catapult/<torneo>-<temporada>/<EQUIPO>/`."""
    write_file(tmp_path, 'catapult/es-2223/CDL/catapult-session-es-2223-4-1-10-cdl-a-gim.csv')
    assert build_pipeline('CatapultSessions').get_chunks() == ['es-2223-4-1-10-cdl-a-gim']


@pytest.mark.parametrize('name, suffix', [('InstatGamesPlayersFp', 'fp'), ('InstatGamesPlayersGk', 'gk')])
def test_instat_game_chunks_are_listed_from_the_instat_folder(football_app, tmp_path, name, suffix):
    """`get_chunks` lista los informes de partido guardados en `instat/<torneo>-<temporada>/games/`."""
    write_file(tmp_path, 'instat/es-2223/games/instat-game-es-2223-2-1-01-rac-vil-{}.xlsx'.format(suffix))
    assert build_pipeline(name).get_chunks() == ['es-2223-2-1-01-rac-vil']


def test_catapult_reads_the_session_file_of_its_game(football_app, tmp_path):
    """`read_task` lee el CSV de la sesión en `catapult/` con las columnas del modelo fuente y las fechas de Excel."""
    pipeline = build_pipeline('CatapultSessions')
    columns = list(pipeline.source.meta)
    dates = ('date', 'split_start_time', 'split_end_time')
    header = ['Max Deceleration (m/s/s)' if column == 'max_deceleration' else column for column in columns]
    values = ['45000.5' if column in dates else '1' for column in columns]
    write_file(
        tmp_path, 'catapult/es-2223/CDL/catapult-session-es-2223-4-1-10-cdl-a-gim.csv',
        '{}\n{}\n'.format(','.join(header), ','.join(values))
    )
    pipeline.ckey = ['es', '2223', '4', '1']
    pipeline.cgame = {'day': 10, 'loc': 'away', 'team_id': 1, 'team_rival_id': 2}
    pipeline.cteams = TEAMS

    pipeline.read_task()

    assert pipeline.rows == 1 and list(pipeline.data.columns) == columns
    assert pipeline.data.date.iloc[0] == pd.Timestamp('2023-03-15 12:00')


def test_catapult_looks_for_the_session_file_as_it_is_named_on_disk(football_app, tmp_path, monkeypatch):
    """`read_task` busca la sesión con el día a dos cifras y la carpeta del equipo en mayúsculas, como se guarda."""
    pipeline = build_pipeline('CatapultSessions')
    write_file(tmp_path, 'catapult/es-2223/CDL/catapult-session-es-2223-4-1-07-cdl-a-gim.csv')
    searched = []
    monkeypatch.setattr(pipeline, 'read_csv', lambda path: searched.append(path) or pd.DataFrame())
    pipeline.ckey = ['es', '2223', '4', '1']
    pipeline.cgame = {'day': 7, 'loc': 'away', 'team_id': 1, 'team_rival_id': 2}
    pipeline.cteams = TEAMS

    pipeline.read_task()

    assert searched == ['catapult/es-2223/CDL/catapult-session-es-2223-4-1-07-cdl-a-gim.csv']


def stub_catapult_game(monkeypatch, pipeline, game):
    """Sustituye las consultas de `setup_task` de Catapult: competición, equipos, partido (`game`) y jugadores."""
    from mtpy.models import football as models

    stub_lookups(monkeypatch, pipeline)
    monkeypatch.setattr(models.TeamsGames, 'get_row', lambda self, query=None: game)
    monkeypatch.setattr(models.Players, 'get_results', lambda self, query=None: pd.DataFrame(
        columns=['id', 'name', 'code', 'catapult_alias']
    ))


def write_session_file(root, relative, pipeline):
    """Escribe en `relative` una sesión de Catapult de una fila: split `all`, 90 minutos y fechas de Excel."""
    columns = list(pipeline.source.meta)
    values = {'date': '45000.5', 'split_start_time': '45000.5', 'split_end_time': '45000.5', 'split': 'all', 'time': '5400'}
    header = ['Max Deceleration (m/s/s)' if column == 'max_deceleration' else column for column in columns]
    write_file(root, relative, '{}\n{}\n'.format(','.join(header), ','.join(values.get(column, '1') for column in columns)))


def test_catapult_rebulk_deletes_the_rows_of_the_game_and_loads_its_session_file(football_app, tmp_path, monkeypatch):
    """Con el fichero del partido en su sitio, `rebulk` borra las filas del partido y carga las de la sesión."""
    pipeline = build_pipeline('CatapultSessions')
    stub_catapult_game(monkeypatch, pipeline, CATAPULT_GAME)
    write_session_file(tmp_path, 'catapult/es-2223/CDL/catapult-session-es-2223-4-1-14-cdl-a-gim.csv', pipeline)

    pipeline.run('rebulk', chunk='es-2223-4-1-14-cdl-a-gim', position=(1, 1))

    delete, load = football_app.db.statements
    table = pipeline.target.table
    assert delete == 'DELETE FROM {} WHERE competition_id = 3 AND day = 14 AND game_id = 99 AND team_id = 1'.format(table)
    assert load.startswith('INSERT INTO {}'.format(table)) and pipeline.result is None


def test_catapult_rebulk_deletes_nothing_when_the_session_file_is_missing(football_app, monkeypatch):
    """Si no existe el fichero que corresponde al partido, `rebulk` termina como fallido sin borrar sus filas."""
    pipeline = build_pipeline('CatapultSessions')
    stub_catapult_game(monkeypatch, pipeline, CATAPULT_GAME)

    pipeline.run('rebulk', chunk='es-2223-4-1-14-cdl-h-gim', position=(1, 1))

    assert football_app.db.statements == []
    assert pipeline.result['status'] == 'failed'
    assert 'catapult/es-2223/CDL/catapult-session-es-2223-4-1-14-cdl-a-gim.csv' in pipeline.result['reason']


@pytest.mark.parametrize('action', ['rebulk', 'remove'])
def test_catapult_ends_the_chunk_as_failed_when_its_game_is_not_in_the_database(football_app, monkeypatch, action):
    """Si `teams_games` no tiene el partido del chunk, la ejecución termina como fallida y dice qué partido falta."""
    pipeline = build_pipeline('CatapultSessions')
    stub_catapult_game(monkeypatch, pipeline, {})

    pipeline.run(action, chunk='es-2324-5-3-35-cdl-a-gim', position=(1, 1))

    assert football_app.db.statements == []
    assert pipeline.result['status'] == 'failed'
    assert 'CDL' in pipeline.result['reason'] and '35' in pipeline.result['reason']


@pytest.mark.parametrize('name, attributes', [
    ('InstatPlayersFp', {'countries': 'static/instat-countries.json', 'positions': 'static/instat-positions.json'}),
    ('InstatPlayersGk', {'countries': 'static/instat-countries.json'}),
    ('InstatGamesPlayersFp', {'positions': 'static/instat-positions.json'}),
])
def test_setup_reads_the_instat_dictionaries_from_the_static_folder(football_app, tmp_path, monkeypatch, name, attributes):
    """`setup_task` carga los diccionarios de países y posiciones de `static/`, sin prefijo `football/`."""
    from mtpy.models import football as models

    pipeline = build_pipeline(name)
    stub_lookups(monkeypatch, pipeline)
    monkeypatch.setattr(models.InstatGames, 'get_row', lambda self, query=None: GAME)
    for path in attributes.values():
        write_file(tmp_path, path, json.dumps({'source': path}))
    chunk = 'es-2223-2-1-07-cdl-gim' if name == 'InstatGamesPlayersFp' else 'es-2223-2-1'

    pipeline.setup_task(chunk=chunk)

    assert {attribute: getattr(pipeline, attribute) for attribute in attributes} == {
        attribute: {'source': path} for attribute, path in attributes.items()
    }


@pytest.mark.parametrize('name, state, where', [
    ('InstatGames', {'comp': {'id': 3}, 'day': 7}, 'competition_id = 3 AND day = 7'),
    ('InstatGamesTeams', {'comp': {'id': 3}, 'day': 7}, 'competition_id = 3 AND day = 7'),
    ('InstatGamesTeams', {'comp': {'id': 3}, 'day': None}, 'competition_id = 3'),
    ('InstatTeams', {'comp': {'id': 3}}, 'competition_id = 3'),
    ('InstatPlayersFp', {'comp': {'id': 3}}, 'competition_id = 3'),
    ('InstatPlayersGk', {'comp': {'id': 3}}, 'competition_id = 3'),
    ('InstatGamesPlayersFp', {'cgame': GAME}, 'competition_id = 3 AND day = 7 AND game_id = 99'),
    ('InstatGamesPlayersGk', {'cgame': GAME}, 'competition_id = 3 AND day = 7 AND game_id = 99'),
    (
        'CatapultSessions', {'cgame': {'competition_id': 3, 'day': 7, 'id': 99, 'team_id': 5}},
        'competition_id = 3 AND day = 7 AND game_id = 99 AND team_id = 5'
    ),
    ('VeoGamesActions', {'cgame': {'competition_id': 3, 'day': 12, 'id': 99, 'team_id': 1}}, VEO_WHERE),
    ('VeoGamesEvents', {'cgame': {'competition_id': 3, 'day': 12, 'id': 99, 'team_id': 1}}, VEO_WHERE),
])
def test_remove_task_deletes_only_the_rows_of_its_chunk(football_app, name, state, where):
    """`remove_task` envía al adaptador un único `DELETE` sobre la tabla destino, acotado al chunk."""
    pipeline = build_pipeline(name)
    for attribute, value in state.items():
        setattr(pipeline, attribute, value)

    pipeline.remove_task()

    assert football_app.db.statements == ['DELETE FROM {} WHERE {}'.format(pipeline.target.table, where)]


def test_game_events_remove_model_deletes_the_rows_of_the_game(football_app):
    """`InstatGameEvents.remove_model` borra de la tabla del modelo las filas del partido cargado."""
    from mtpy.lib import instat

    game = instat.InstatGameEvents()
    game.filters = ['competition_id = 3', 'day = 7', 'game_id = 99']

    game.remove_model('actions')

    table = game.get_model_instance('actions').table
    assert football_app.db.statements == [
        'DELETE FROM {} WHERE competition_id = 3 AND day = 7 AND game_id = 99'.format(table)
    ]


def stub_veo_game(monkeypatch, game):
    """Sustituye las consultas de competición, equipos y partido de los pipelines de Veo."""
    from mtpy.models import football as models

    module = sys.modules['mtpy.pipelines.VeoGamesActions']
    monkeypatch.setattr(module, 'get_competition', lambda ckey: {'id': 3})
    monkeypatch.setattr(module, 'get_competitions_teams', lambda competition_id: VEO_TEAMS)
    monkeypatch.setattr(models.TeamsGames, 'get_row', lambda self, query=None: game)


def write_veo_file(root, rows):
    """Escribe `rows` como el CSV de Veo del partido de prueba, con BOM, donde lo busca el pipeline."""
    path = os.path.join(str(root), VEO_FILE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    rows.to_csv(path, index=False, encoding='utf-8-sig')


def test_veo_chunks_are_listed_from_the_veo_folder(football_app, tmp_path):
    """`get_chunks` lista los ficheros guardados en `veo/<torneo>-<temporada>/<EQUIPO>/`."""
    write_file(tmp_path, VEO_FILE)
    write_file(tmp_path, 'veo/es-2627/CDL/veo-video-es-2627-5-3-12-cdl-a-bez.mp4')
    assert build_pipeline('VeoGamesActions').get_chunks() == [VEO_CHUNK]
    assert build_pipeline('VeoGamesEvents').get_chunks() == [VEO_CHUNK]


def test_veo_actions_rebulk_deletes_the_game_and_loads_the_file(football_app, tmp_path, monkeypatch):
    """Con el fichero en su sitio, `rebulk` borra las acciones del partido y carga las del CSV."""
    pipeline = build_pipeline('VeoGamesActions')
    stub_veo_game(monkeypatch, VEO_GAME)
    odd = {'eventType': 'FootballOffside', 'periodTimeMs': 70000, 'attr_outcome': 'post'}
    write_veo_file(tmp_path, match_rows(odd).assign(attr_new=1))

    pipeline.run('rebulk', chunk=VEO_CHUNK, position=(1, 1))

    delete, load = football_app.db.statements
    assert delete == 'DELETE FROM football.veo_games_actions WHERE {}'.format(VEO_WHERE)
    assert load.startswith('INSERT INTO football.veo_games_actions') and pipeline.result is None
    assert pipeline.line == [
        '{}: 8 acciones de Veo'.format(VEO_CHUNK),
        'Aviso: columnas nuevas en el fichero: attr_new',
        'Aviso: tipos de evento no reconocidos: offside',
        'Aviso: desenlaces de tiro no reconocidos: post',
        'Aviso: goles en el fichero 0-0, marcador en teams_games 3-1',
    ]


@pytest.mark.parametrize('chunk, game, rows, words', [
    (VEO_CHUNK, VEO_GAME, None, [VEO_FILE]),
    (VEO_CHUNK, {}, 'match', ['CDL', '12']),
    ('es-2627-5-3-12-xxx-a-bez', VEO_GAME, 'match', ['XXX']),
    ('es-2627-5-3-12', VEO_GAME, 'match', ['chunk']),
    (VEO_CHUNK, VEO_GAME, 'no_column', ['videoTimeMs']),
    (VEO_CHUNK, VEO_GAME, 'no_direction', ['sentido del ataque']),
])
def test_veo_actions_end_as_failed_before_deleting_anything(football_app, tmp_path, monkeypatch, chunk, game, rows, words):
    """Sin fichero, sin partido, sin el equipo en la competición, con un chunk mal escrito o con un CSV que no se puede fiar, no se borra nada."""
    pipeline = build_pipeline('VeoGamesActions')
    stub_veo_game(monkeypatch, game)
    frames = {'match': match_rows(), 'no_column': match_rows().drop(columns=['videoTimeMs']), 'no_direction': veo_rows({}, {})}
    if rows is not None:
        write_veo_file(tmp_path, frames[rows])

    pipeline.run('rebulk', chunk=chunk, position=(1, 1))

    assert football_app.db.statements == [] and pipeline.result['status'] == 'failed'
    assert all(word in pipeline.result['reason'] for word in words)


@pytest.mark.parametrize('content', ['', 'id,matchId\n1,m1\n2,m1,x,y\n'])
def test_veo_actions_end_as_failed_when_the_file_cannot_be_read(football_app, tmp_path, monkeypatch, content):
    """Un CSV vacío o mal formado termina como fallido, nombrando el fichero y sin borrar nada."""
    pipeline = build_pipeline('VeoGamesActions')
    stub_veo_game(monkeypatch, VEO_GAME)
    write_file(tmp_path, VEO_FILE, content)

    pipeline.run('rebulk', chunk=VEO_CHUNK, position=(1, 1))

    assert football_app.db.statements == [] and pipeline.result['status'] == 'failed'
    assert VEO_FILE in pipeline.result['reason']


def test_veo_actions_failed_chunk_prints_its_reason(football_app, monkeypatch):
    """Un chunk fallido deja en el resumen una línea con el chunk y el motivo."""
    pipeline = build_pipeline('VeoGamesActions')
    stub_veo_game(monkeypatch, VEO_GAME)

    pipeline.run('rebulk', chunk=VEO_CHUNK, position=(1, 1))

    assert pipeline.result['status'] == 'failed'
    assert pipeline.line == '{}: fallido ({})'.format(VEO_CHUNK, pipeline.result['reason'])
    assert VEO_FILE in pipeline.line


def stub_veo_actions(monkeypatch, actions):
    """Sustituye la lectura de las acciones del partido en la base de datos por `actions`."""
    from mtpy.models import football as models

    queries = []
    monkeypatch.setattr(models.VeoGamesActions, 'get_results', lambda self, query=None, formatted=False: queries.append(query) or actions)
    return queries


def test_veo_events_rebulk_translates_the_actions_of_the_game(football_app, monkeypatch):
    """`rebulk` lee las acciones del partido, borra sus eventos y carga los traducidos."""
    from mtpy.lib import veo

    pipeline = build_pipeline('VeoGamesEvents')
    stub_veo_game(monkeypatch, VEO_GAME)
    queries = stub_veo_actions(monkeypatch, veo.build_actions(veo.parse_source(match_rows())[0], VEO_GAME, {1: 'CD Laredo', 2: 'CD Bezana'}))

    pipeline.run('rebulk', chunk=VEO_CHUNK, position=(1, 1))

    delete, load = football_app.db.statements
    assert queries == [{'filters': ['competition_id = 3', 'day = 12', 'game_id = 99']}]
    assert delete == 'DELETE FROM football.veo_games_events WHERE {}'.format(VEO_WHERE)
    assert load.startswith('INSERT INTO football.veo_games_events') and pipeline.result is None
    assert pipeline.line[0] == '{}: 2 eventos de Veo (pass 1, shot 1)'.format(VEO_CHUNK)
    assert pipeline.line[1] == 'Sin éxito conocido: shot 1'


@pytest.mark.parametrize('actions, word', [('none', 'acciones'), ('untranslatable', 'ningún evento')])
def test_veo_events_end_as_failed_before_deleting_anything(football_app, monkeypatch, actions, word):
    """Sin acciones cargadas, o si de ellas no sale ningún evento, no se borra nada."""
    from mtpy.lib import veo

    pipeline = build_pipeline('VeoGamesEvents')
    stub_veo_game(monkeypatch, VEO_GAME)
    full = veo.build_actions(veo.parse_source(match_rows())[0], VEO_GAME, {1: 'CD Laredo', 2: 'CD Bezana'})
    stub_veo_actions(monkeypatch, full.iloc[:0] if actions == 'none' else full[full.action == 'goal_kick'])

    pipeline.run('rebulk', chunk=VEO_CHUNK, position=(1, 1))

    assert football_app.db.statements == [] and pipeline.result['status'] == 'failed'
    assert word in pipeline.result['reason']


def test_veo_events_failed_chunk_prints_its_reason(football_app, monkeypatch):
    """Un chunk de eventos fallido deja en el resumen una línea con el chunk y el motivo."""
    pipeline = build_pipeline('VeoGamesEvents')
    stub_veo_game(monkeypatch, VEO_GAME)
    stub_veo_actions(monkeypatch, pd.DataFrame())

    pipeline.run('rebulk', chunk=VEO_CHUNK, position=(1, 1))

    reason = 'El partido no tiene acciones cargadas: ejecuta antes veo_games_actions para {}'.format(VEO_CHUNK)
    assert pipeline.result == {'status': 'failed', 'reason': reason}
    assert pipeline.line == '{}: fallido ({})'.format(VEO_CHUNK, reason)


def test_a_veo_chunk_that_did_not_fail_gets_no_failure_line(football_app):
    """La línea de fallo solo aparece si el chunk falla: con otro resultado el hook no da ninguna."""
    pipeline = build_pipeline('VeoGamesActions')
    pipeline.result = {'status': 'done'}
    assert pipeline.summary(VEO_CHUNK) is None
