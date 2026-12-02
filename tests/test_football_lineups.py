"""Tests de los modelos de alineaciones, del partido de un equipo y del plan de `players` y `games_players`.

Sin base de datos ni red: las consultas se sustituyen y la web del club son las fichas sintéticas de `wp_samples`.
"""
import types

import pandas as pd
import pytest

from mtpy import jobs
from mtpy.core.io import FileSystem
from mtpy.lib import lineups, reference, utils, wordpress
from mtpy.models import football as models
from tests import wp_samples

GAME = {'competition_id': 3, 'day': 12, 'game_id': 99, 'team_id': 1, 'team': 'CD Laredo', 'code': 'CDL',
        'rival_id': 2, 'rival': 'CD Bezana', 'rival_code': 'BEZ', 'score_team': 2, 'score_rival': 1}

PLAYERS = pd.DataFrame([
    {'id': 5, 'name': 'Pablo Ibáñez', 'instat_alias': ['Chispa'], 'wp_id': 40209},
    {'id': 6, 'name': 'Raúl Ortega', 'catapult_alias': ['Rulo']},
    {'id': 7, 'name': 'Hugo'},
], columns=list(models.Players.meta)).astype({'wp_id': 'Int64'})

EMPTY_PAIRS = pd.DataFrame({'wp_id': pd.Series(dtype='int64'), 'player_id': pd.Series(dtype='Int64')})


def plan(**overrides) -> dict:
    """Plan de alineaciones del partido de prueba, con `pairs` y `stored` vacíos salvo los que se pasen."""
    arguments = {
        'game': GAME,
        'web': wordpress.parse_players(wp_samples.GAME_TIMELINE),
        'teams': wordpress.timeline_teams(wp_samples.GAME_TIMELINE),
        'players': PLAYERS,
        'pairs': EMPTY_PAIRS,
        'stored': pd.DataFrame(),
    }
    arguments.update(overrides)
    return lineups.build_lineup_plan(**arguments)


def test_players_keep_the_wordpress_id_as_their_last_column(fresh_app):
    """`players` lleva `wp_id` entero, opcional y al final, como lo deja el `ALTER TABLE` de la puesta en marcha."""
    from mtpy.core.dal.PostgreSQL import PostgreSQL
    from tests.conftest import RecordingAdapter

    fresh_app.set('db', RecordingAdapter())
    model = models.Players()
    assert model.columns[-1] == 'wp_id'
    fresh_app.db.data_types = PostgreSQL.data_types
    assert '"wp_id" INTEGER NULL' in fresh_app.db.build_create_query(model.table, model.meta, key=model.key)


def test_veo_models_copy_the_shape_of_instat_models(fresh_app):
    """`veo_models` tiene las columnas, la clave y el orden de `instat_models` en su propia tabla."""
    veo, instat = models.VeoModels(), models.InstatModels()
    assert veo.table == 'football.veo_models'
    assert (veo.columns, veo.key, veo.sort) == (instat.columns, instat.key, instat.sort)


def test_parse_game_key_reads_competition_day_and_team():
    """La clave de partido da la competición, la jornada y el equipo."""
    assert lineups.parse_game_key('es-2627-5-3-12-cdl') == (['es', 2627, 5, 3], 12, 'cdl')
    with pytest.raises(lineups.LineupError, match='no tiene la forma'):
        lineups.parse_game_key('es-2627-5-3-cdl')


def test_the_event_is_the_one_whose_two_names_match_exactly():
    """De los partidos del día se elige el de los dos equipos exactos; el femenino del mismo día no cuenta."""
    women = wp_samples.timeline(home=('SD Villaescusa Femenino', 'VIL', 3, []), away=('CD Laredo Femenino', 'CDF', 4, []))
    assert lineups.choose_event({27302: women, 26903: wp_samples.GAME_TIMELINE}, 'CD Laredo', 'CD Bezana') == 26903
    with pytest.raises(lineups.LineupError, match='No hay un único partido de la web entre CD Laredo y CD Bezana'):
        lineups.choose_event({27302: women}, 'CD Laredo', 'CD Bezana')
    with pytest.raises(lineups.LineupError, match='26903'):
        lineups.choose_event({26903: wp_samples.GAME_TIMELINE, 26904: wp_samples.GAME_TIMELINE}, 'CD Laredo', 'CD Bezana')


def test_a_name_match_alone_never_writes_a_laredo_player():
    """Un jugador del Laredo cuyo nombre coincide con uno de `players` solo recibe una propuesta, no su `wp_id`."""
    result = plan()
    assert result['wp_ids'].empty
    assert '40206,6  # Rulo = Raúl Ortega' in result['proposals']
    assert '40220,7  # Hugo = Hugo' in result['proposals']
    assert set(result['new_players']['name']) == {'Mendi', 'Quintana'}      # solo los rivales
    rows = result['games_players'].set_index(['split', 'num'])
    assert pd.isna(rows.loc[(1, 6), 'player_id']) and rows.loc[(1, 6), 'player'] == 'Rulo'
    assert rows.loc[(1, 9), 'player_id'] == 5 and rows.loc[(1, 9), 'player'] == 'Pablo Ibáñez'   # por wp_id


def test_the_pairs_file_writes_the_wordpress_id_or_adds_the_player():
    """Una fila del fichero con `player_id` escribe el `wp_id`; con `player_id` vacío da de alta al jugador."""
    pairs = pd.DataFrame({'wp_id': [40206, 40224], 'player_id': pd.array([6, None], dtype='Int64')})
    result = plan(pairs=pairs)
    assert result['wp_ids'].values.tolist() == [[6, 40206]]
    added = result['new_players'].set_index('wp_id')
    assert added.loc[40224, 'name'] == wp_samples.GAME_TIMELINE_NAMES[40224] and added.loc[40224, 'id'] == 10
    assert result['new_players'].id.tolist() == [8, 9, 10]                   # Bezana 1, Bezana 10, Laredo 24


@pytest.mark.parametrize('pairs, word', [
    ({'wp_id': [40206], 'player_id': [99]}, 'no existe'),
    ({'wp_id': [40206], 'player_id': [5]}, 'ya tiene'),
    ({'wp_id': [40206, 40220], 'player_id': [6, 6]}, 'repetido'),
    ({'wp_id': [40209], 'player_id': [6]}, '40209'),
])
def test_pairs_that_contradict_the_database_stop_the_plan(pairs, word):
    """Un fichero que apunta a un jugador inexistente, ya emparejado o repetido, o que contradice un `wp_id`, para el plan."""
    with pytest.raises(lineups.LineupError, match=word):
        plan(pairs=pd.DataFrame(pairs).astype({'player_id': 'Int64'}))


@pytest.mark.parametrize('player_id', [6, None])
def test_a_pair_already_applied_writes_nothing_on_the_next_run(player_id):
    """Con la pareja o el alta del fichero ya escritas, repetir el plan con el mismo fichero no escribe nada."""
    pairs = pd.DataFrame({'wp_id': [40206, 40224], 'player_id': pd.array([player_id, None], dtype='Int64')})
    first = plan(pairs=pairs)
    players = PLAYERS.copy()
    for row in first['wp_ids'].itertuples():
        players.loc[players.id == row.id, 'wp_id'] = row.wp_id
    players = pd.DataFrame(players.to_dict('records') + first['new_players'].to_dict('records'),
                           columns=list(models.Players.meta)).astype({'wp_id': 'Int64'})
    again = plan(pairs=pairs, players=players, stored=first['games_players'])
    assert again['wp_ids'].empty and again['new_players'].empty
    assert again['games_players'].empty and again['extra'].empty and again['changes'] == []


def test_pairs_of_players_who_are_not_in_this_game_are_ignored():
    """Las filas del fichero de jugadores que no juegan este partido no se usan ni se comprueban."""
    assert plan(pairs=pd.DataFrame({'wp_id': [1], 'player_id': pd.array([99], dtype='Int64')}))['wp_ids'].empty


def test_rows_that_left_the_web_are_deleted_only_for_this_game():
    """Una fila guardada de ese partido que ya no está en la web sobra; las iguales no cambian y las distintas sí."""
    first = plan()['games_players']
    stored = pd.concat([first, first.iloc[[0]].assign(num=77)], ignore_index=True)
    stored.loc[stored.num == 9, 'minutes'] = 80
    result = plan(stored=stored)
    assert result['extra'].values.tolist() == [[0, 77]]
    assert result['games_players'].num.tolist() == [9]
    assert result['changes'] == ['CD Laredo dorsal 9: minutes 80 → 93']


def test_the_description_lists_proposals_and_warns_about_the_score():
    """El plan dice qué se emparejó, qué se propone y avisa si el marcador de la web no es el guardado."""
    result = plan(game=dict(GAME, score_team=3))
    lines = lineups.describe_lineup_plan(result, 26903, dict(GAME, score_team=3))
    assert lines[:7] == ['Partido de la web: 26903 (CD Bezana 1-2 CD Laredo)', 'Jugadores ya emparejados: 1',
                         'Parejas del fichero que se escribirán: 0', 'Jugadores nuevos: 2',
                         'Alta: 40101 Mendi (CD Bezana, rival)', 'Alta: 40110 Quintana (CD Bezana, rival)',
                         'Jugadores del CD Laredo sin pareja: 4']
    assert 'Para players-wp.csv: 40206,6  # Rulo = Raúl Ortega' in lines
    assert lines[-1] == 'Aviso: La web da 2-1 y teams_games 3-1'


def test_the_description_names_each_pair_and_each_addition_of_the_file():
    """Cada pareja del fichero sale con los dos nombres, y cada alta con su equipo y si viene del fichero o es rival."""
    pairs = pd.DataFrame({'wp_id': [40206, 40224], 'player_id': pd.array([6, None], dtype='Int64')})
    lines = lineups.describe_lineup_plan(plan(pairs=pairs), 26903, GAME)
    assert lines[2:9] == ['Parejas del fichero que se escribirán: 1', 'Pareja: 40206 Rulo → 6 Raúl Ortega',
                          'Jugadores nuevos: 3', 'Alta: 40101 Mendi (CD Bezana, rival)',
                          'Alta: 40110 Quintana (CD Bezana, rival)', 'Alta: 40224 Nilo (CD Laredo, del fichero)',
                          'Jugadores del CD Laredo sin pareja: 2']


def test_a_rival_who_may_already_be_in_players_is_still_added_with_a_warning():
    """Un rival cuyo nombre coincide con un jugador sin `wp_id` se da de alta igual, y el plan avisa con la línea que lo evita."""
    players = pd.DataFrame(PLAYERS.to_dict('records') + [{'id': 8, 'name': 'Quintana'},
                                                         {'id': 9, 'name': 'Mendi', 'wp_id': 39999}],
                           columns=list(models.Players.meta)).astype({'wp_id': 'Int64'})
    result = plan(players=players)
    assert set(result['new_players']['name']) == {'Mendi', 'Quintana'}
    assert result['warnings'] == ['posible duplicado: Quintana (CD Bezana) coincide con 8 Quintana; para evitarlo, '
                                  'añade 40110,8 a players-wp.csv']


def test_an_addition_whose_name_belongs_to_a_player_with_another_wordpress_id_says_so():
    """La línea de alta de un jugador del Laredo avisa si su nombre es el de un jugador que ya tiene otro `wp_id`."""
    players = pd.DataFrame(PLAYERS.to_dict('records') + [{'id': 8, 'name': 'Bruno', 'wp_id': 39999}],
                           columns=list(models.Players.meta)).astype({'wp_id': 'Int64'})
    assert '40213,  # Bruno: alta (coincide con 8 Bruno, que ya tiene wp_id 39999)' in plan(players=players)['proposals']


def test_proposals_give_one_line_per_candidate_an_addition_without_any_and_ignore_accents_and_case():
    """Con varios candidatos sale una línea por cada uno; sin ninguno, la de alta; y el nombre se compara sin tildes ni mayúsculas."""
    assert '40213,  # Bruno: alta' in plan()['proposals']
    players = pd.DataFrame(PLAYERS.to_dict('records') + [{'id': 8, 'name': 'Hugo Sainz', 'fullname': 'HÚGO'},
                                                         {'id': 9, 'name': 'Bruno Gil', 'catapult_alias': ['BRÚNO']}],
                           columns=list(models.Players.meta)).astype({'wp_id': 'Int64'})
    proposals = plan(players=players)['proposals']
    assert [line for line in proposals if line.startswith('40220,')] == ['40220,7  # Hugo = Hugo',
                                                                         '40220,8  # Hugo = Hugo Sainz']
    assert [line for line in proposals if line.startswith('40213,')] == ['40213,9  # Bruno = Bruno Gil']
    assert lineups.normalize_name('  Raúl   ORTEGA ') == 'raul ortega'


def test_the_side_of_the_website_must_be_the_one_of_teams_games():
    """Si la web pone al equipo en el otro lado que `teams_games`, el plan se para; si coinciden, sigue."""
    at_home = wp_samples.timeline(home=('CD Laredo', 'CDL', 51002, [(40209, wp_samples.player(9, 'Chispa'))]),
                                  away=('CD Bezana', 'BEZ', 51001, [(40101, wp_samples.player(1, 'Mendi'))]))
    home = {'web': wordpress.parse_players(at_home), 'teams': wordpress.timeline_teams(at_home)}
    assert plan(game=dict(GAME, loc='away'))['result'] == (2, 1)
    assert plan(game=dict(GAME, loc='home'), **home)['result'] == (0, 0)
    with pytest.raises(lineups.LineupError, match='La web pone al CD Laredo de visitante y teams_games de local'):
        plan(game=dict(GAME, loc='home'))
    with pytest.raises(lineups.LineupError, match='La web pone al CD Laredo de local y teams_games de visitante'):
        plan(game=dict(GAME, loc='away'), **home)


def test_a_sheet_without_a_result_is_reported_and_not_compared():
    """Una ficha sin resultado no se lee como 0-0: el plan avisa y la descripción dice «sin resultado»."""
    teams = [dict(team, goals=None) for team in wordpress.timeline_teams(wp_samples.GAME_TIMELINE)]
    result = plan(teams=teams)
    assert result['warnings'] == ['La web aún no tiene resultado de este partido']
    assert lineups.describe_lineup_plan(result, 26903, GAME)[0] == \
        'Partido de la web: 26903 (CD Bezana - CD Laredo, sin resultado)'


def test_the_ambiguous_event_error_names_each_candidate_with_its_title_and_time():
    """Los candidatos del error llevan el título del evento, si lo hay, y la fecha y hora de la ficha."""
    with pytest.raises(lineups.LineupError) as error:
        lineups.choose_event({26903: wp_samples.GAME_TIMELINE, 26904: wp_samples.GAME_TIMELINE}, 'CD Laredo',
                             'CD Bezana', titles={26903: 'CD Bezana – CD Laredo'})
    assert str(error.value) == ('No hay un único partido de la web entre CD Laredo y CD Bezana. Candidatos: '
                                '26903: CD Bezana - CD Laredo (CD Bezana – CD Laredo, 2026-11-21 17:00:00); '
                                '26904: CD Bezana - CD Laredo (2026-11-21 17:00:00)')


def test_optional_int_reads_a_stored_integer_or_none():
    """El entero opcional compartido da None para un valor que falta y un entero para 3 o 3.0."""
    assert [reference.optional_int(value) for value in (None, float('nan'), pd.NA, 3.0, 3)] == [None, None, None, 3, 3]


def test_get_team_game_finds_the_game_with_both_names(football_app, monkeypatch):
    """El partido de un equipo en una jornada sale con su `id`, sus nombres y los del rival."""
    from mtpy.lib import utils

    teams = pd.DataFrame({'team_id': [1, 2], 'code': ['CDL', 'BEZ'], 'name': ['CD Laredo', 'CD Bezana']})
    stored = {'id': 99, 'competition_id': 3, 'team_id': 1, 'day': 12, 'date': pd.Timestamp('2026-11-21'),
              'loc': 'away', 'team_rival_id': 2, 'result': 'won', 'score_team': 3, 'score_rival': 1}
    monkeypatch.setattr(utils, 'get_competition', lambda ckey: {'id': 3})
    monkeypatch.setattr(utils, 'get_competitions_teams', lambda competition_id: teams)
    monkeypatch.setattr(models.TeamsGames, 'get_row', lambda self, query=None: stored)

    game = utils.get_team_game(['es', 2627, 5, 3], 12, 'cdl')
    assert (game['game_id'], game['team'], game['code'], game['rival'], game['rival_code']) == \
        (99, 'CD Laredo', 'CDL', 'CD Bezana', 'BEZ')
    assert (game['competition_id'], game['day'], game['team_id'], game['rival_id']) == (3, 12, 1, 2)
    assert (game['score_team'], game['score_rival'], game['result'], game['loc']) == (3, 1, 'won', 'away')

    monkeypatch.setattr(models.TeamsGames, 'get_row', lambda self, query=None: dict(stored, team_rival_id=8))
    with pytest.raises(ValueError, match='rival'):
        utils.get_team_game(['es', 2627, 5, 3], 12, 'cdl')

    monkeypatch.setattr(models.TeamsGames, 'get_row', lambda self, query=None: None)
    with pytest.raises(ValueError, match='No hay partido de CDL en la jornada 12 de es-2627-5-3 en teams_games'):
        utils.get_team_game(['es', 2627, 5, 3], 12, 'cdl')


def test_the_pairs_file_is_read_with_pasted_comments_and_checked(tmp_path):
    """`players-wp.csv` admite las líneas propuestas pegadas tal cual; un `wp_id` vacío o repetido es un error."""
    fs = FileSystem(str(tmp_path))
    assert lineups.read_pairs(fs).empty
    (tmp_path / 'reference').mkdir()
    path = tmp_path / lineups.PAIRS_FILE
    path.write_text('wp_id,player_id\n40206,6  # Rulo = Raúl Ortega\n40224,  # Nilo: alta\n')
    pairs = lineups.read_pairs(fs)
    assert pairs.wp_id.tolist() == [40206, 40224] and str(pairs.player_id.dtype) == 'Int64'
    assert pairs.player_id.iloc[0] == 6 and pd.isna(pairs.player_id.iloc[1])
    for content, word in (('wp_id,player_id\n40206,6\n40206,7\n', 'repetido'), ('wp_id,player_id\n,6\n', 'wp_id'),
                          ('wp_id,player_id\nabc,6\n', 'abc'), ('wp_id\n40206\n', 'player_id')):
        path.write_text(content)
        with pytest.raises(reference.ReferenceFileError, match=word):
            lineups.read_pairs(fs)


def test_the_pairs_file_errors_give_the_real_line_of_the_file(tmp_path):
    """Con líneas en blanco o solo de comentario, el error dice la línea verdadera del fichero."""
    fs = FileSystem(str(tmp_path))
    (tmp_path / 'reference').mkdir()
    (tmp_path / lineups.PAIRS_FILE).write_text('wp_id,player_id\n# parejas de la jornada 12\n\n40206,6\n,7\n')
    with pytest.raises(reference.ReferenceFileError, match='La fila 5 de reference/players-wp.csv no tiene wp_id'):
        lineups.read_pairs(fs)


WOMEN_TIMELINE = wp_samples.timeline(home=('SD Villaescusa Femenino', 'VIL', 3, []),
                                     away=('CD Laredo Femenino', 'CDF', 4, []))


@pytest.fixture
def lineup_app(football_app, tmp_path, monkeypatch) -> types.SimpleNamespace:
    """Parejas en `data/`, partido, web y tablas simulados, con las llamadas (`calls`) y las secuencias (`resets`)."""
    calls = []
    resets = []
    tables = {'Players': PLAYERS, 'GamesPlayers': pd.DataFrame()}
    timelines = {27302: WOMEN_TIMELINE, 26903: wp_samples.GAME_TIMELINE}
    football_app.set('data', FileSystem(str(tmp_path)))

    def write_pairs(text: str) -> None:
        """Escribe `text` como `reference/players-wp.csv` de `data/`."""
        (tmp_path / 'reference').mkdir(exist_ok=True)
        (tmp_path / lineups.PAIRS_FILE).write_text(text)

    def get_team_game(ckey: list, day: int, team: str) -> dict:
        """El partido de prueba, con fecha."""
        calls.append(('get_team_game', ckey, day, team))
        return dict(GAME, date=pd.Timestamp('2026-11-21'))

    def find_events(date: pd.Timestamp) -> list[dict]:
        """Los dos partidos del club del día."""
        calls.append(('find_events', date))
        return [{'id': 27302}, {'id': 26903}]

    def read_timeline(event_id: int) -> dict:
        """La ficha de un partido del día."""
        calls.append(('read_timeline', event_id))
        return timelines[event_id]

    def games_players(self, query: dict = None, formatted: bool = False) -> pd.DataFrame:
        """Las filas guardadas, que el job solo pide para el partido 99."""
        assert query == {'filters': ['game_id = 99']}
        return tables['GamesPlayers']

    monkeypatch.setattr(utils, 'get_team_game', get_team_game)
    monkeypatch.setattr(wordpress, 'find_events', find_events)
    monkeypatch.setattr(wordpress, 'read_timeline', read_timeline)
    monkeypatch.setattr(models.Players, 'get_results',
                        lambda self, query=None, formatted=False: tables['Players'])
    monkeypatch.setattr(models.GamesPlayers, 'get_results', games_players)
    monkeypatch.setattr(models.Model, 'reset_autokey', lambda self: resets.append(self.table))
    return types.SimpleNamespace(db=football_app.db, data=football_app.data, calls=calls, resets=resets,
                                 tables=tables, write_pairs=write_pairs)


def test_the_job_is_a_reference_job_in_the_registry():
    """El registro perezoso de `jobs` da las clases de los dos jobs, y `WpGamesPlayers` hereda de `Reference`."""
    assert isinstance(jobs.WpGamesPlayers, type) and isinstance(jobs.Reference, type)
    assert issubclass(jobs.WpGamesPlayers, jobs.Reference)


def test_the_job_shows_the_plan_and_writes_nothing_without_apply(lineup_app):
    """Sin `apply` el job lee la web, enseña el plan y no envía ninguna sentencia."""
    job = jobs.WpGamesPlayers()
    job.dispatch(game='es-2627-5-3-12-cdl')
    assert lineup_app.db.statements == [] and lineup_app.resets == []
    assert job.lines[0] == 'Partido de la web: 26903 (CD Bezana 1-2 CD Laredo)'
    assert job.lines[-1] == 'No se ha escrito nada. Para aplicar el plan, repite con "apply": true'


def test_the_job_writes_players_then_games_players_and_resets_the_sequence(lineup_app):
    """Con `apply` y una pareja en el fichero: `UPDATE` de `wp_id`, jugadores nuevos, filas del partido y secuencia."""
    lineup_app.write_pairs('wp_id,player_id\n40206,6\n')
    job = jobs.WpGamesPlayers()
    job.dispatch(game='es-2627-5-3-12-cdl', apply=True)
    update, new_players, rows = lineup_app.db.statements
    assert update == 'UPDATE football.players SET "wp_id" = 40206 WHERE "id" = 6'
    assert new_players.startswith('INSERT INTO football.players ("id", "name", ') and 'ON CONFLICT' not in new_players
    assert rows.startswith('INSERT INTO football.games_players ') and 'ON CONFLICT ("competition_id", "day", "game_id", "split", "num")' in rows
    assert lineup_app.resets == ['football.players'] and job.lines[-1] == 'Plan aplicado'


def test_the_sequence_is_reset_after_players_and_before_games_players(lineup_app, monkeypatch):
    """Con pareja, rivales, filas cambiadas y una que sobra: UPDATE, alta, secuencia, filas del partido y DELETE."""
    log = lineup_app.db.statements
    monkeypatch.setattr(models.Model, 'reset_autokey', lambda self: log.append(f'RESET {self.table}'))
    first = plan()['games_players']
    stored = pd.concat([first, first.iloc[[0]].assign(num=77)], ignore_index=True)
    stored.loc[stored.num == 9, 'minutes'] = 80
    lineup_app.tables['GamesPlayers'] = stored
    lineup_app.write_pairs('wp_id,player_id\n40206,6\n')
    jobs.WpGamesPlayers().dispatch(game='es-2627-5-3-12-cdl', apply=True)
    kinds = [' '.join(statement.split()[:3]) for statement in log]
    assert kinds == ['UPDATE football.players SET', 'INSERT INTO football.players', 'RESET football.players',
                     'INSERT INTO football.games_players', 'DELETE FROM football.games_players']
    assert 'ON CONFLICT' in log[3] and 'ON CONFLICT' not in log[1]


def test_an_ambiguous_day_names_the_candidates_with_their_title(lineup_app, monkeypatch):
    """Sin partido que cuadre el día, el error del job da cada candidato con el título del evento y su hora."""
    monkeypatch.setattr(wordpress, 'find_events', lambda date: [
        {'id': 27302, 'title': {'rendered': 'SD Villaescusa Femenino &#8211; CD Laredo Femenino'}}])
    with pytest.raises(lineups.LineupError, match='27302: SD Villaescusa Femenino - CD Laredo Femenino '
                                                  r'\(SD Villaescusa Femenino – CD Laredo Femenino, 2026-11-21 17:00:00\)'):
        jobs.WpGamesPlayers().dispatch(game='es-2627-5-3-12-cdl')
    assert lineup_app.db.statements == []


def test_rows_that_left_the_web_are_deleted_by_name(lineup_app):
    """Las filas que sobran se borran con una sentencia que nombra el partido y cada dorsal."""
    first = plan()['games_players']
    lineup_app.tables['GamesPlayers'] = pd.concat([first, first.iloc[[0]].assign(num=77)], ignore_index=True)
    job = jobs.WpGamesPlayers()
    job.dispatch(game='es-2627-5-3-12-cdl', apply=True)
    assert 'Filas de games_players que sobran: 1' in job.lines
    assert lineup_app.db.statements[-1] == \
        'DELETE FROM football.games_players WHERE "game_id" = 99 AND ("split", "num") IN ((0, 77))'
    assert not any(statement.startswith('INSERT INTO football.games_players')
                   for statement in lineup_app.db.statements)
    assert lineup_app.resets == ['football.players'] and job.lines[-1] == 'Plan aplicado'


def test_a_second_run_has_nothing_to_write(lineup_app):
    """Con todo ya escrito, el job no envía ninguna escritura y lo dice."""
    lineup_app.write_pairs('wp_id,player_id\n40206,6\n40224,  # Nilo: alta\n')
    jobs.WpGamesPlayers().dispatch(game='es-2627-5-3-12-cdl', apply=True)
    assert len(lineup_app.db.statements) == 3                       # UPDATE, jugadores nuevos, filas del partido
    first = plan(pairs=lineups.read_pairs(lineup_app.data))       # el plan que acaba de aplicar
    assert len(first['new_players']) == 3                           # Mendi, Quintana y el alta de Nilo
    players = PLAYERS.copy()
    for row in first['wp_ids'].itertuples():
        players.loc[players.id == row.id, 'wp_id'] = row.wp_id
    lineup_app.tables['Players'] = pd.DataFrame(players.to_dict('records') + first['new_players'].to_dict('records'),
                                                columns=list(models.Players.meta)).astype({'wp_id': 'Int64'})
    lineup_app.tables['GamesPlayers'] = first['games_players']
    lineup_app.db.statements.clear()
    lineup_app.resets.clear()

    dry = jobs.WpGamesPlayers()
    dry.dispatch(game='es-2627-5-3-12-cdl')
    assert lineup_app.resets == [] and dry.lines[-1] == 'No hay nada que escribir'
    job = jobs.WpGamesPlayers()
    job.dispatch(game='es-2627-5-3-12-cdl', apply=True)
    assert lineup_app.db.statements == [] and job.lines[-1] == 'No hay nada que escribir'
    assert lineup_app.resets == ['football.players']


def test_an_explicit_event_skips_the_search_by_date(lineup_app):
    """Con `event` se lee ese partido y no se buscan los del día."""
    job = jobs.WpGamesPlayers()
    job.dispatch(game='es-2627-5-3-12-cdl', event=26903)
    assert [call[0] for call in lineup_app.calls] == ['get_team_game', 'read_timeline']
    assert lineup_app.calls[-1] == ('read_timeline', 26903)
    assert job.lines[0] == 'Partido de la web: 26903 (CD Bezana 1-2 CD Laredo)'


@pytest.mark.parametrize('params, word', [({}, 'game'), ({'game': 'es-2627-5-3-12-cdl', 'apply': 'true'}, 'apply'),
                                          ({'game': 'es-2627-5-3-12-cdl', 'event': 'x'}, 'event')])
def test_bad_parameters_stop_the_job_before_reading(lineup_app, params, word):
    """Un parámetro que falta o no tiene el tipo esperado para el job antes de leer la web o la base de datos."""
    with pytest.raises(ValueError, match=word):
        jobs.WpGamesPlayers().dispatch(**params)
    assert lineup_app.calls == []
