import os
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
])
def test_reference_files_that_break_the_format_are_rejected(fresh_app, tmp_path, tabs, calendar, word):
    """Una pestaña mal nombrada, un código repetido o mal formado, un `loc` raro o medio marcador se rechazan."""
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
        'Enlaces competición-equipo nuevos: 2', 'Partidos nuevos o cambiados: 1',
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
    assert job.lines[:4] == ['Competiciones nuevas: 1 (es-2627-5-3)', 'Equipos nuevos: 0',
                             'Enlaces competición-equipo nuevos: 2', 'Partidos nuevos o cambiados: 1']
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
    """Repetir el job con lo ya cargado no envía ninguna escritura."""
    sheet, calendar = read(reference_app.data)
    plan = reference.build_plan(sheet, calendar, *[reference_app.tables[name] for name in
                                                   ('Competitions', 'Teams', 'CompetitionsTeams', 'TeamsGames')])
    reference_app.tables.update(Competitions=plan['competitions'], CompetitionsTeams=plan['competitions_teams'],
                                TeamsGames=plan['teams_games'])
    job = jobs.Reference()
    job.dispatch(key='es-2627', apply=True)
    assert reference_app.db.statements == [] and job.lines[-1] == 'No hay nada que escribir'


def test_reference_needs_a_key(reference_app):
    """Sin la clave `<torneo>-<temporada>` el job falla diciendo qué falta."""
    with pytest.raises(ValueError, match='key'):
        jobs.Reference().dispatch()


def test_the_draft_files_of_es_2627_are_valid(fresh_app):
    """El borrador versionado en `data/reference/` se lee sin errores y trae el partido del ejemplo."""
    sheet, calendar = read(FileSystem(os.path.join(ROOT, 'data')))
    assert sheet[['level', 'group', 'name', 'code']].values.tolist() == [[5, 3, 'CD Laredo', 'CDL'], [5, 3, 'CD Bezana', 'BEZ']]
    game = calendar.iloc[0]
    assert (game.team, game.day, game['loc'], game.rival, game.date) == ('CDL', 12, 'away', 'BEZ', pd.Timestamp('2026-11-21'))
    assert pd.isna(game.score_team) and len(calendar) == 1
