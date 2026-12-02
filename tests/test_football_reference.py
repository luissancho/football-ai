import os
import shutil
import types

import pandas as pd
import pytest

from mtpy import jobs
from mtpy.core.io import FileSystem
from mtpy.lib import reference
from mtpy.models import football as models

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SHEET = pd.DataFrame({'name': ['CD Laredo ', 'CD Bezana'], 'code': ['CDL', ' BEZ'], 'bs_ref': ['Laredo', 'Bezana']})
CALENDAR = 'day,date,loc,rival,score_team,score_rival\n12,2026-11-21,away,BEZ,,\n'
TEAMS = pd.DataFrame({'id': [40, 252], 'name': ['CD Laredo', 'CD Bezana'], 'code': ['CDL', 'BEZ'],
                      'bs_ref': ['Laredo', 'Bezana'], 'instat_alias': [[], []]})


def empty(model):
    """Marco vacío con las columnas del modelo `model`."""
    return pd.DataFrame(columns=getattr(models, model)().columns)


def write_reference(root, tabs=None, calendar=CALENDAR, name='teams-games-es-2627-5-3-cdl.csv'):
    """Escribe en `root/reference/` la hoja de equipos de `es-2627` y, si se da, un calendario."""
    folder = os.path.join(str(root), 'reference')
    os.makedirs(folder, exist_ok=True)
    with pd.ExcelWriter(os.path.join(folder, 'competitions-teams-es-2627.xlsx')) as writer:
        for tab, frame in (tabs or {'5-3': SHEET}).items():
            frame.to_excel(writer, sheet_name=tab, index=False)
    if calendar is not None:
        with open(os.path.join(folder, name), 'w') as handle:
            handle.write(calendar)
    return FileSystem(str(root))


def read(fs):
    """Hoja y calendario de `es-2627` leídos de `fs`."""
    return reference.read_competitions_teams(fs, 'es-2627'), reference.read_teams_games(fs, 'es-2627')


def test_reference_files_are_read_with_their_competition_and_trimmed(fresh_app, tmp_path):
    """La hoja da una fila por equipo con su competición, y los espacios sobrantes no cuentan."""
    sheet, calendar = read(write_reference(tmp_path))
    assert sheet.to_dict('records')[0] == {'tournament': 'es', 'season': 2627, 'level': 5, 'group': 3,
                                           'name': 'CD Laredo', 'code': 'CDL', 'bs_ref': 'Laredo'}
    assert sheet.code.tolist() == ['CDL', 'BEZ']
    game = calendar.iloc[0]
    assert (game.team, game.day, game['loc'], game.rival) == ('CDL', 12, 'away', 'BEZ') and pd.isna(game.score_team)
    assert game.date == pd.Timestamp('2026-11-21')


@pytest.mark.parametrize('tabs, calendar, word', [
    ({'cinco': SHEET}, None, 'pestaña'),
    ({'5-3': SHEET.drop(columns=['code'])}, None, 'code'),
    ({'5-3': SHEET.assign(code=['CDL', 'CDL'])}, None, 'CDL'),
    ({'5-3': SHEET.assign(code=['CDL', 'be'])}, None, 'be'),
    (None, CALENDAR.replace('away', 'fuera'), 'fuera'),
    (None, CALENDAR.replace(',,', ',3,'), 'marcador'),
    (None, CALENDAR + CALENDAR.split('\n')[1] + '\n', 'jornada 12'),
    (None, CALENDAR.replace('2026-11-21', '21/11/2026'), '21/11/2026'),
    (None, CALENDAR.replace('2026-11-21', '05/11/2026'), '05/11/2026'),
    (None, CALENDAR.replace('2026-11-21', '2026-11-31'), '2026-11-31'),
    (None, CALENDAR.replace('2026-11-21', '2026-1-5'), '2026-1-5'),
    (None, CALENDAR.replace('BEZ', 'CDL'), 'propio equipo CDL'),
])
def test_reference_files_that_break_the_format_are_rejected(fresh_app, tmp_path, tabs, calendar, word):
    """Una pestaña mal nombrada, un código repetido o mal formado, un `loc` raro, medio marcador, una fecha que no es
    AAAA-MM-DD o un rival que es el propio equipo se rechazan."""
    with pytest.raises(reference.ReferenceFileError, match=word):
        read(write_reference(tmp_path, tabs=tabs, calendar=calendar))


def test_a_missing_sheet_is_an_error_and_a_missing_calendar_is_not(fresh_app, tmp_path):
    """Sin hoja de equipos no hay nada que hacer; sin calendarios solo se dan de alta competición y equipos."""
    with pytest.raises(reference.ReferenceFileError, match='competitions-teams-es-2627.xlsx'):
        reference.read_competitions_teams(FileSystem(str(tmp_path)), 'es-2627')
    assert read(write_reference(tmp_path, calendar=None))[1].empty


def test_the_plan_adds_what_is_missing_and_numbers_it_after_what_exists(fresh_app, tmp_path):
    """Con los equipos ya en la base de datos, el plan crea la competición, sus dos enlaces y el partido."""
    sheet, calendar = read(write_reference(tmp_path, calendar=CALENDAR.replace(',,', ',3,1')))
    competitions = pd.DataFrame({'id': [7], 'tournament': ['es'], 'season': [2324], 'level': [5], 'group': [3], 'instat_alias': [None]})
    plan = reference.build_plan(sheet, calendar, competitions, TEAMS, empty('CompetitionsTeams'), empty('TeamsGames'))
    assert plan['competitions'][['id', 'tournament', 'season', 'level', 'group']].values.tolist() == [[8, 'es', 2627, 5, 3]]
    assert plan['teams'].empty and plan['warnings'] == []
    assert plan['competitions_teams'].values.tolist() == [[8, 40], [8, 252]]
    game = plan['teams_games'].iloc[0]
    assert (game.id, game.competition_id, game.team_id, game.day, game['loc'], game.team_rival_id) == (1, 8, 40, 12, 'away', 252)
    assert (game.result, game.score_team, game.score_rival) == ('won', 3, 1)
    assert reference.describe_plan(plan) == [
        'Competiciones nuevas: 1 (es-2627-5-3)', 'Equipos nuevos: 0',
        'Enlaces competición-equipo nuevos: 2', 'Partidos nuevos: 1', 'Partidos cambiados: 0',
    ]


def test_the_plan_is_empty_when_everything_is_already_there(fresh_app, tmp_path):
    """Una segunda pasada con los mismos ficheros no tiene nada que escribir."""
    sheet, calendar = read(write_reference(tmp_path))
    first = reference.build_plan(sheet, calendar, empty('Competitions'), TEAMS, empty('CompetitionsTeams'), empty('TeamsGames'))
    again = reference.build_plan(sheet, calendar, first['competitions'], TEAMS, first['competitions_teams'], first['teams_games'])
    assert all(again[table].empty for table in ('competitions', 'teams', 'competitions_teams', 'teams_games'))


def test_the_plan_never_changes_a_team_that_exists_and_names_the_new_ones(fresh_app, tmp_path):
    """Un equipo existente con otro código se avisa y se deja; un nombre que no está es un equipo nuevo."""
    tab = pd.DataFrame({'name': ['CD Laredo', 'Bezana CD'], 'code': ['LAR', 'BEZ'], 'bs_ref': ['Laredo', 'Bezana']})
    sheet, calendar = read(write_reference(tmp_path, tabs={'5-3': tab}, calendar=None))
    plan = reference.build_plan(sheet, calendar, empty('Competitions'), TEAMS, empty('CompetitionsTeams'), empty('TeamsGames'))
    assert plan['teams'][['id', 'name', 'code']].values.tolist() == [[253, 'Bezana CD', 'BEZ']]
    assert plan['warnings'] == ['CD Laredo tiene el código CDL en la base de datos y LAR en la hoja: no se modifica']
    assert reference.describe_plan(plan)[1] == 'Equipos nuevos: 1 (Bezana CD)'
    assert reference.describe_plan(plan)[-1] == 'Aviso: ' + plan['warnings'][0]


def test_a_calendar_must_name_teams_of_its_sheet(fresh_app, tmp_path):
    """Un rival o un equipo que no está en la pestaña de su competición es un error del fichero."""
    sheet, calendar = read(write_reference(tmp_path, calendar=CALENDAR.replace('BEZ', 'GIM')))
    with pytest.raises(reference.ReferenceFileError, match='GIM'):
        reference.build_plan(sheet, calendar, empty('Competitions'), TEAMS, empty('CompetitionsTeams'), empty('TeamsGames'))


def stored_game(**changes):
    """Partido guardado de CDL contra BEZ en la jornada 12, con fecha y marcador 3-1."""
    row = {'id': 9, 'competition_id': 8, 'team_id': 40, 'day': 12, 'date': pd.Timestamp('2026-11-21'),
           'loc': 'away', 'team_rival_id': 252, 'result': 'won', 'score_team': 3, 'score_rival': 1}
    return pd.DataFrame([{**row, **changes}])


STORED_COMPETITION = pd.DataFrame({'id': [8], 'tournament': ['es'], 'season': [2627], 'level': [5], 'group': [3],
                                   'instat_alias': [None]})


def test_a_blank_calendar_cell_never_clears_a_stored_value(fresh_app, tmp_path):
    """Un calendario con fecha y marcador vacíos no cambia un partido que ya los tiene."""
    sheet, calendar = read(write_reference(tmp_path, calendar=CALENDAR.replace('2026-11-21', '')))
    plan = reference.build_plan(sheet, calendar, STORED_COMPETITION, TEAMS, empty('CompetitionsTeams'), stored_game())
    assert plan['teams_games'].empty


def test_a_changed_game_keeps_the_stored_values_the_calendar_leaves_blank(fresh_app, tmp_path):
    """Un marcador distinto con fecha vacía entra con su id, el resultado nuevo y la fecha guardada."""
    sheet, calendar = read(write_reference(tmp_path, calendar=CALENDAR.replace('2026-11-21', '').replace('BEZ,,', 'BEZ,0,2')))
    plan = reference.build_plan(sheet, calendar, STORED_COMPETITION, TEAMS, empty('CompetitionsTeams'), stored_game())
    game = plan['teams_games'].iloc[0]
    assert (game.id, game.score_team, game.score_rival, game.result) == (9, 0, 2, 'lost')
    assert game.date == pd.Timestamp('2026-11-21')


def test_an_incomplete_stored_competition_matches_nothing_and_still_counts_for_ids(fresh_app, tmp_path):
    """Una competición guardada sin nivel no rompe el plan y la nueva se numera después."""
    sheet, calendar = read(write_reference(tmp_path, calendar=None))
    broken = pd.DataFrame({'id': [11], 'tournament': ['es'], 'season': [2627], 'level': [None], 'group': [3],
                           'instat_alias': [None]})
    plan = reference.build_plan(sheet, calendar, broken, TEAMS, empty('CompetitionsTeams'), empty('TeamsGames'))
    assert plan['competitions'].id.tolist() == [12]


@pytest.fixture
def reference_app(football_app, tmp_path, monkeypatch):
    """Hoja y calendario de prueba en `data/`, las cuatro tablas simuladas (`tables`) y las secuencias ajustadas (`resets`)."""
    tables = {'Competitions': empty('Competitions'), 'Teams': TEAMS,
              'CompetitionsTeams': empty('CompetitionsTeams'), 'TeamsGames': empty('TeamsGames')}
    resets = []
    football_app.set('data', write_reference(tmp_path))
    for name in tables:
        monkeypatch.setattr(getattr(models, name), 'get_results',
                            lambda self, query=None, formatted=False: tables[type(self).__name__])
    monkeypatch.setattr(models.Model, 'reset_autokey', lambda self: resets.append(self.table))
    return types.SimpleNamespace(db=football_app.db, data=football_app.data, tables=tables, resets=resets)


def test_reference_shows_the_plan_and_writes_nothing_without_apply(reference_app):
    """Sin `apply` el job enseña el plan y no envía ninguna escritura."""
    job = jobs.Reference()
    job.dispatch(key='es-2627')
    assert reference_app.db.statements == [] and reference_app.resets == []
    assert job.lines[:5] == ['Competiciones nuevas: 1 (es-2627-5-3)', 'Equipos nuevos: 0',
                             'Enlaces competición-equipo nuevos: 2', 'Partidos nuevos: 1', 'Partidos cambiados: 0']
    assert job.lines[-1] == 'No se ha escrito nada. Para aplicar el plan, repite con "apply": true'


def test_reference_applies_the_plan_in_order(reference_app):
    """Con `apply` escribe competición, enlaces y partido, por ese orden, y ajusta las secuencias."""
    job = jobs.Reference()
    job.dispatch(key='es-2627', apply=True)
    competitions, links, games = reference_app.db.statements
    assert competitions.startswith('INSERT INTO football.competitions ') and 'ON CONFLICT' in competitions
    assert links == ('INSERT INTO football.competitions_teams ("competition_id", "team_id") '
                     'VALUES (1, 40), (1, 252) ON CONFLICT DO NOTHING')
    assert games.startswith('INSERT INTO football.teams_games ') and 'ON CONFLICT' in games
    assert reference_app.resets == ['football.competitions', 'football.teams', 'football.teams_games']
    assert job.lines[-1] == 'Plan aplicado'


def test_reference_has_nothing_to_write_the_second_time(reference_app):
    """Una segunda pasada no escribe nada; con `apply`, y solo con él, ajusta igualmente las secuencias."""
    sheet, calendar = read(reference_app.data)
    plan = reference.build_plan(sheet, calendar, *[reference_app.tables[name] for name in
                                                   ('Competitions', 'Teams', 'CompetitionsTeams', 'TeamsGames')])
    reference_app.tables.update(Competitions=plan['competitions'], CompetitionsTeams=plan['competitions_teams'],
                                TeamsGames=plan['teams_games'])
    dry = jobs.Reference()
    dry.dispatch(key='es-2627')
    assert reference_app.resets == [] and dry.lines[-1] == 'No hay nada que escribir'
    job = jobs.Reference()
    job.dispatch(key='es-2627', apply=True)
    assert reference_app.db.statements == [] and job.lines[-1] == 'No hay nada que escribir'
    assert reference_app.resets == ['football.competitions', 'football.teams', 'football.teams_games']


def test_reference_needs_a_key(reference_app):
    """Sin la clave `<torneo>-<temporada>` el job falla diciendo qué falta."""
    with pytest.raises(ValueError, match='key'):
        jobs.Reference().dispatch()


def test_the_draft_files_of_es_2627_are_valid(fresh_app):
    """Los ficheros versionados de `es-2627` en `data/reference/` se leen sin errores y traen el partido del ejemplo con su 3-1."""
    sheet, calendar = read(FileSystem(os.path.join(ROOT, 'data')))
    assert sheet[['level', 'group', 'name', 'code']].values.tolist() == [[5, 3, 'CD Laredo', 'CDL'], [5, 3, 'CD Bezana', 'BEZ']]
    game = calendar.iloc[0]
    assert (game.team, game.day, game['loc'], game.rival, game.date) == ('CDL', 12, 'away', 'BEZ', pd.Timestamp('2026-11-21'))
    assert (game.score_team, game.score_rival) == (3, 1) and len(calendar) == 1


def test_a_changed_game_is_listed_with_its_stored_and_new_values(fresh_app, tmp_path):
    """Un partido guardado sin marcador que el calendario completa cuenta como cambiado y se describe columna a columna."""
    sheet, calendar = read(write_reference(tmp_path, calendar=CALENDAR.replace(',,', ',3,1')))
    stored = stored_game(score_team=None, score_rival=None, result=None)
    plan = reference.build_plan(sheet, calendar, STORED_COMPETITION, TEAMS, empty('CompetitionsTeams'), stored)
    change = 'es-2627-5-3 CDL jornada 12: score_team vacío → 3, score_rival vacío → 1, result vacío → won'
    assert plan['changes'] == [change] and plan['teams_games'].id.tolist() == [9]
    assert reference.describe_plan(plan)[3:] == ['Partidos nuevos: 0', 'Partidos cambiados: 1', 'Cambio: ' + change]


def test_a_change_of_date_place_and_rival_is_described_in_column_order(fresh_app, tmp_path):
    """Fecha, campo y rival cambiados salen en ese orden, la fecha como AAAA-MM-DD y los números sin decimales."""
    sheet, calendar = read(write_reference(tmp_path, calendar=CALENDAR.replace(',,', ',3,1')))
    stored = stored_game(date=pd.Timestamp('2026-11-22'), loc='home', team_rival_id=40.0)
    plan = reference.build_plan(sheet, calendar, STORED_COMPETITION, TEAMS, empty('CompetitionsTeams'), stored)
    assert plan['changes'] == ['es-2627-5-3 CDL jornada 12: date 2026-11-22 → 2026-11-21, loc home → away, '
                               'team_rival_id 40 → 252']


def test_a_team_name_repeated_in_the_database_stops_the_plan(fresh_app, tmp_path):
    """Si un nombre de la hoja coincide con dos equipos guardados, el plan se para y nombra los dos id."""
    sheet, calendar = read(write_reference(tmp_path))
    teams = pd.concat([TEAMS, TEAMS.iloc[[1]].assign(id=300)], ignore_index=True)
    with pytest.raises(ValueError, match=r'^El equipo CD Bezana está repetido en la base de datos \(id 252, 300\): '
                                         'corrige la tabla antes de seguir$'):
        reference.build_plan(sheet, calendar, empty('Competitions'), teams, empty('CompetitionsTeams'), empty('TeamsGames'))


@pytest.mark.parametrize('apply', ['false', 'true', 1, 0, None])
def test_reference_apply_must_be_a_boolean(reference_app, monkeypatch, apply):
    """Un `apply` que no es true ni false es un error antes de leer nada: no se lee ni se escribe ninguna tabla."""
    read_tables = []
    monkeypatch.setattr(models.Model, 'get_results', lambda self, query=None, formatted=False: read_tables.append(self.table))
    with pytest.raises(ValueError, match='El parámetro "apply" debe ser true o false'):
        jobs.Reference().dispatch(key='es-2627', apply=apply)
    assert read_tables == [] and reference_app.db.statements == [] and reference_app.resets == []


def test_reference_writes_the_same_upserts_with_a_stage_area(reference_app):
    """Con zona de stage activa el job envía las mismas sentencias `INSERT … ON CONFLICT`, sin `COPY`, `DELETE` ni tabla clon."""
    jobs.Reference().dispatch(key='es-2627', apply=True)
    direct = list(reference_app.db.statements)
    reference_app.db.statements.clear()
    reference_app.db.stage_dir = 'stage'
    assert models.TeamsGames().stage

    jobs.Reference().dispatch(key='es-2627', apply=True)

    assert reference_app.db.statements == direct and len(direct) == 3
    assert not any(word in statement for statement in direct for word in ('COPY', 'DELETE', '__stage', 'CREATE'))
    games = direct[2]
    assert games.startswith('INSERT INTO football.teams_games ("id", ') and 'ON CONFLICT ("id") DO UPDATE SET' in games


def test_reference_adds_a_missing_team_in_order(reference_app):
    """Con un equipo de la hoja que no está guardado, `apply` escribe competición, equipo, enlaces y partido, por ese orden."""
    reference_app.tables['Teams'] = TEAMS.iloc[:1]
    jobs.Reference().dispatch(key='es-2627', apply=True)
    competitions, teams, links, games = reference_app.db.statements
    assert competitions.startswith('INSERT INTO football.competitions ')
    assert teams.startswith('INSERT INTO football.teams ("id", ') and 'ON CONFLICT ("id") DO UPDATE SET' in teams
    assert "VALUES ('41', 'CD Bezana', 'BEZ'," in teams
    assert links.startswith('INSERT INTO football.competitions_teams ') and '(1, 40), (1, 41)' in links
    assert games.startswith('INSERT INTO football.teams_games ') and "'41'" in games


VEO_FILE = os.path.join(ROOT, 'data', 'reference', 'veo-models.csv')
VEO_ROW = {'model': 'Outcomes', 'pos': '1', 'source': '', 'name': 'completed', 'section': '', 'aggr': 'sum',
           'sign': 'pos', 'level': '1', 'lang_en': 'Completed', 'lang_es': 'Completado'}


def write_veo_models(root, rows=None):
    """Escribe `reference/veo-models.csv` en `root` con `rows` (una lista de dicts) y devuelve su `FileSystem`."""
    folder = os.path.join(str(root), 'reference')
    os.makedirs(folder, exist_ok=True)
    frame = pd.DataFrame(rows if rows is not None else [VEO_ROW])
    frame.to_csv(os.path.join(folder, 'veo-models.csv'), index=False)
    return FileSystem(str(root))


def test_veo_models_file_names_the_whole_vocabulary(fresh_app):
    """El fichero versionado se lee sin error y nombra las acciones de Veo y las listas del vocabulario."""
    from mtpy.lib import veo
    rows = reference.read_veo_models(FileSystem(os.path.join(ROOT, 'data')))
    names = {model: group['name'].tolist() for model, group in rows.groupby('model', sort=False)}
    assert names['Actions'] == veo.KNOWN_ACTIONS
    assert names['EventTypes'] == ['pass', 'shot', 'foul', 'duel', 'interception', 'pickup']
    assert names['Events'] == ['pass', 'throwin', 'goal_kick', 'free_kick_pass', 'corner_pass', 'shot',
                               'free_kick_shot', 'penalty_shot', 'foul', 'penalty', 'duel', 'tackle', 'dribble',
                               'interception', 'interception_pass', 'pickup']
    assert names['Outcomes'] == ['completed', 'loss', 'interception', 'out', 'foul', 'shot', 'goal', 'recovery',
                                 'posession', 'saved', 'wide', 'penalty']
    assert names['PlayTypes'] == ['positional', 'counter', 'corner', 'free_kick', 'throwin', 'penalty']
    assert list(rows.columns) == reference.VEO_MODELS_COLUMNS
    veo_types = {'pass', 'possession', 'duel', 'FootballOutOfPlay', 'FootballThrowIn', 'interception', 'tackle',
                 'tackle_target', 'dribble_target', 'FootballFoul', 'dribble', 'FootballGoalKick', 'foul_target',
                 'FootballFreeKick', 'FootballShot', 'loose', 'save', 'FootballKickOff', 'FootballCornerKick',
                 'FootballGoal', 'FootballPenaltyKick'}
    assert set(rows.loc[rows['model'] == 'Actions', 'source']) == veo_types
    # PlayTypes queda fuera: su «penalty» es el penalti de una jugada a favor, no una falta cometida (signo pos).
    negative = rows['model'].ne('PlayTypes') & rows['name'].isin(['foul', 'penalty', 'loss', 'out', 'wide'])
    assert rows.loc[negative, 'sign'].eq('neg').all()


def test_deduced_play_types_say_so_in_both_languages(fresh_app):
    """Los tipos de jugada deducidos llevan «deducido» en ambos idiomas, y ninguna otra jugada lo lleva."""
    rows = reference.read_veo_models(FileSystem(os.path.join(ROOT, 'data')))
    plays = rows[rows['model'] == 'PlayTypes'].set_index('name')
    assert plays.loc['positional', 'lang_es'].endswith('(deducido)')
    assert plays.loc['counter', 'lang_es'].endswith('(deducido)')
    assert plays.loc['positional', 'lang_en'].endswith('(deduced)')
    assert plays.loc['counter', 'lang_en'].endswith('(deduced)')
    others = plays.drop(['positional', 'counter'])
    assert not others['lang_es'].str.contains('deducido').any()
    assert not others['lang_en'].str.contains('deduced').any()


def test_veo_models_labels_follow_the_review_of_the_draft(fresh_app):
    """Las etiquetas revisadas distinguen fuera de balón fuera, balón suelto de recuperación, y nombran penaltis y faltas."""
    rows = reference.read_veo_models(FileSystem(os.path.join(ROOT, 'data'))).set_index(['model', 'name'])

    def labels(model: str, name: str) -> tuple:
        """Las dos etiquetas (español, inglés) de un nombre de un modelo."""
        return tuple(rows.loc[(model, name), ['lang_es', 'lang_en']])

    assert labels('Outcomes', 'wide') == ('Fuera', 'Off target')
    assert labels('Outcomes', 'out') == labels('Actions', 'out_of_play') == ('Balón fuera', 'Out of play')
    assert labels('EventTypes', 'pickup') == labels('Events', 'pickup') == ('Balón suelto ganado', 'Loose ball won')
    assert labels('Outcomes', 'recovery') == ('Recuperación', 'Recovery')
    assert labels('Outcomes', 'penalty') == ('Penalti cometido', 'Penalty conceded')
    assert labels('Events', 'free_kick_shot') == ('Tiro de falta', 'Free-kick shot')
    assert labels('Actions', 'free_kick') == ('Tiro libre', 'Free kick')


def test_an_empty_veo_models_file_is_an_error_that_names_it(fresh_app, tmp_path):
    """Un `veo-models.csv` de 0 bytes es un error del fichero que lo nombra, no un `EmptyDataError` de pandas."""
    (tmp_path / 'reference').mkdir()
    (tmp_path / 'reference' / 'veo-models.csv').write_bytes(b'')
    with pytest.raises(reference.ReferenceFileError, match='reference/veo-models.csv está vacío'):
        reference.read_veo_models(FileSystem(str(tmp_path)))


def test_a_missing_veo_models_file_reads_as_none(fresh_app, tmp_path):
    """Sin `veo-models.csv` la lectura da `None` y no es un error."""
    assert reference.read_veo_models(FileSystem(str(tmp_path))) is None


@pytest.mark.parametrize('rows, word', [
    ([{k: v for k, v in VEO_ROW.items() if k != 'lang_es'}], 'lang_es'),
    ([VEO_ROW, {**VEO_ROW, 'name': 'loss'}], 'fila 3'),
    ([{**VEO_ROW, 'name': ''}], 'fila 2'),
    ([{**VEO_ROW, 'pos': 'uno'}], 'uno'),
])
def test_veo_models_that_break_the_format_are_rejected(fresh_app, tmp_path, rows, word):
    """Una columna ausente, un `model` + `pos` repetido, un `name` vacío o un `pos` que no es entero se rechazan nombrando la fila."""
    fs = write_veo_models(tmp_path, rows)
    with pytest.raises(reference.ReferenceFileError, match=word):
        reference.read_veo_models(fs)


def test_veo_models_plan_has_new_and_changed_rows_only(fresh_app, tmp_path):
    """Un guardado igual salvo una etiqueta da una fila, y repetirlo con lo escrito da cero."""
    rows = [VEO_ROW, {**VEO_ROW, 'pos': '2', 'name': 'loss', 'sign': 'neg', 'section': ''}]
    wanted = reference.read_veo_models(write_veo_models(tmp_path, rows))
    stored = wanted.copy()
    stored.loc[1, 'lang_es'] = 'Perdida'
    stored['pos'] = stored['pos'].astype(float)
    plan = reference.plan_veo_models(wanted, stored)
    assert plan['name'].tolist() == ['loss'] and plan['lang_es'].tolist() == ['Completado']
    assert reference.plan_veo_models(wanted, wanted).empty
    assert len(reference.plan_veo_models(wanted, wanted.iloc[:0])) == 2


@pytest.fixture
def veo_models_app(reference_app, monkeypatch):
    """`reference_app` con `veo-models.csv` en `data/` y la tabla `VeoModels` simulada en `reference_app.tables`."""
    reference_app.tables['VeoModels'] = empty('VeoModels')
    shutil.copy(VEO_FILE, reference_app.data.get_path('reference/veo-models.csv'))
    monkeypatch.setattr(models.VeoModels, 'get_results',
                        lambda self, query=None, formatted=False: reference_app.tables['VeoModels'])
    return reference_app


def test_reference_writes_veo_models_after_the_season(veo_models_app):
    """Con el fichero en `data/`, `apply` envía competiciones, enlaces, partidos y por último las etiquetas, y el plan las cuenta."""
    dry = jobs.Reference()
    dry.dispatch(key='es-2627')
    assert dry.lines[5] == 'Etiquetas de Veo nuevas o cambiadas: 61' and veo_models_app.db.statements == []
    job = jobs.Reference()
    job.dispatch(key='es-2627', apply=True)
    competitions, links, games, labels = veo_models_app.db.statements
    assert games.startswith('INSERT INTO football.teams_games ')
    assert labels.startswith('INSERT INTO football.veo_models (') and 'ON CONFLICT ("model", "pos") DO UPDATE SET' in labels
    assert veo_models_app.resets == ['football.competitions', 'football.teams', 'football.teams_games']


def test_reference_counts_veo_models_as_something_to_write(veo_models_app):
    """Con la temporada al día y etiquetas por escribir, el job no dice que no hay nada que escribir."""
    sheet, calendar = read(veo_models_app.data)
    plan = reference.build_plan(sheet, calendar, *[veo_models_app.tables[name] for name in
                                                   ('Competitions', 'Teams', 'CompetitionsTeams', 'TeamsGames')])
    veo_models_app.tables.update(Competitions=plan['competitions'], CompetitionsTeams=plan['competitions_teams'],
                                 TeamsGames=plan['teams_games'])
    job = jobs.Reference()
    job.dispatch(key='es-2627', apply=True)
    assert len(veo_models_app.db.statements) == 1 and veo_models_app.db.statements[0].startswith(
        'INSERT INTO football.veo_models')
    veo_models_app.tables['VeoModels'] = reference.read_veo_models(veo_models_app.data)
    veo_models_app.db.statements.clear()
    again = jobs.Reference()
    again.dispatch(key='es-2627', apply=True)
    assert veo_models_app.db.statements == [] and again.lines[-1] == 'No hay nada que escribir'


def test_reference_without_veo_models_file_does_not_read_the_table(reference_app, monkeypatch):
    """Sin `veo-models.csv` el job no lee `veo_models`, no añade la línea de etiquetas y funciona como antes."""
    def fail(self, query=None, formatted=False):
        raise AssertionError('veo_models no debe leerse')

    monkeypatch.setattr(models.VeoModels, 'get_results', fail)
    job = jobs.Reference()
    job.dispatch(key='es-2627', apply=True)
    assert not any('Etiquetas' in line for line in job.lines) and len(reference_app.db.statements) == 3
