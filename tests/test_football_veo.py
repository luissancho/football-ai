import pandas as pd
import pytest

from mtpy.lib import veo
from mtpy.models import football as models
from mtpy.models.sources import football as sources
from tests.veo_samples import GAME, TEAM_NAMES, make_actions, match_rows, veo_rows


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


@pytest.mark.parametrize('column', ['matchId', 'team', 'periodId', 'videoTimeMs'])
def test_parse_source_rejects_rows_without_match_team_period_or_video_time(column):
    """Una fila sin `matchId`, `team`, `periodId` o `videoTimeMs` hace fallar el fichero nombrando la columna y cuántas filas."""
    raw = veo_rows({}, {}, {})
    raw.loc[1, column] = float('nan')
    with pytest.raises(veo.VeoError, match=f'Hay 1 fila sin {column}$'):
        veo.parse_source(raw)
    raw.loc[2, column] = float('nan')
    with pytest.raises(veo.VeoError, match=f'Hay 2 filas sin {column}$'):
        veo.parse_source(raw)


def test_x_and_z_keep_the_decimals_of_the_csv(fresh_app):
    """La tabla declara `x` y `z` con cinco decimales y el formateo del pipeline no redondea los cuatro del CSV."""
    from mtpy.core.dal.PostgreSQL import PostgreSQL
    from tests.conftest import RecordingAdapter

    fresh_app.set('db', RecordingAdapter())
    target, source_model = models.VeoGamesActions(), sources.VeoGamesActions()
    assert target.meta['x']['length'] == target.meta['z']['length'] == [8, 5]
    fresh_app.db.data_types = PostgreSQL.data_types
    ddl = fresh_app.db.build_create_query(target.table, target.meta, key=target.key)
    assert '"x" DECIMAL(8, 5) NULL' in ddl and '"z" DECIMAL(8, 5) NULL' in ddl

    raw = match_rows()
    raw.loc[1, ['x', 'z']] = [0.6123, 0.2571]    # el pase
    source = source_model.format_data(veo.parse_source(raw)[0], int_type='nullable', bin_type='nullable')
    actions = target.format_data(veo.build_actions(source, GAME, TEAM_NAMES), int_type='nullable', bin_type='nullable',
                                 obj_type='json', sort=True)
    passed = actions[actions.action == 'pass'].iloc[0]
    assert (passed.x, passed.z) == (0.6123, 0.2571)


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


def test_build_actions_translates_teams_time_and_coordinates():
    """Cada fila del CSV es una acción con su equipo, su tiempo de juego y de vídeo y su posición en 105x68."""
    actions = veo.build_actions(veo.parse_source(match_rows())[0], GAME, TEAM_NAMES)
    assert list(actions.columns) == veo.ACTION_COLUMNS
    assert actions.action_id.tolist() == [1, 2, 3, 4, 5, 6, 7] and actions.event_id.tolist() == [1, 2, 3, 4, 5, 6, 6]
    assert actions.action.tolist() == ['goal_kick', 'pass', 'possession', 'goal_kick', 'goal_kick', 'penalty_kick', 'shot']
    assert actions.team_id.tolist() == [1, 1, 1, 2, 1, 1, 1] and actions.team.iloc[3] == 'CD Bezana'
    assert set(actions.competition_id) == {3} and set(actions.day) == {12} and set(actions.game_id) == {99}
    assert actions.veo_id.tolist() == ['r0', 'r1', 'r2', 'r3', 'r4', 'r5', 'r6'] and actions.player.isna().all()
    passed = actions.iloc[1]
    assert (passed.split, passed.second, passed.minute, passed.tsec) == (0, 61, 1, 1046.5)
    assert (passed.x, passed.z, passed.outcome, passed.dnum) == (0.6, 0.25, 1, 15)
    assert (passed.cx, passed.cy, passed.dx, passed.dy) == pytest.approx((63.0, 17.0, 42.0, 34.0), abs=0.01)
    assert (passed.dtsec, passed.tsec_start, passed.tsec_end) == (1048.0, 1046.5, 1048.0)
    assert actions.iloc[3].cx == pytest.approx(2.1)    # el rival ataca hacia x = 0 en la primera parte
    shot = actions.iloc[6]
    assert (shot.split, shot.second, shot.tsec_end) == (1, 2709, shot.tsec)
    assert (shot.cx, shot.cy) == pytest.approx((94.5, 51.0), abs=0.01)
    assert actions.position.tolist() == ['gk', 'fp', 'fp', 'gk', 'gk', 'fp', 'fp']


def test_build_actions_keeps_rows_without_position_player_or_known_type():
    """Una fila sin coordenadas ni dorsal, o de un tipo nuevo, se carga con esos campos vacíos."""
    rows = match_rows({'eventType': 'FootballOffside', 'x': float('nan'), 'z': float('nan'),
                       'playerJersey': float('nan'), 'periodTimeMs': 70000})
    actions = veo.build_actions(veo.parse_source(rows)[0], GAME, TEAM_NAMES)
    odd = actions[actions.action == 'offside'].iloc[0]
    assert odd.action_id == 4 and pd.isna(odd.cx) and pd.isna(odd.cy) and pd.isna(odd.num)


def test_action_ids_follow_the_video_time_and_then_the_file_order():
    """Las acciones se numeran por tiempo de vídeo, venga el fichero ordenado o no, y a igualdad por su orden en el fichero."""
    shuffled = veo.build_actions(veo.parse_source(match_rows().iloc[::-1])[0], GAME, TEAM_NAMES)
    assert shuffled.veo_id.tolist() == ['r0', 'r1', 'r2', 'r3', 'r4', 'r5', 'r6']
    tied = match_rows({'eventType': 'possession', 'periodId': 2, 'periodTimeMs': 9050})
    assert veo.build_actions(veo.parse_source(tied)[0], GAME, TEAM_NAMES).veo_id.tolist()[-2:] == ['r6', 'r7']


def test_rows_join_a_group_while_they_are_close_to_its_first_row():
    """Un grupo se cierra a los 200 ms de su primera fila, no de la anterior."""
    assert veo.group_events(pd.Series([0, 150, 250, 300, 1000])).tolist() == [1, 1, 2, 2, 3]


def test_build_actions_gives_the_same_frame_with_nullable_integer_input():
    """Con las columnas enteras ya convertidas a `Int64` por el modelo fuente, el resultado es el mismo."""
    source = veo.parse_source(match_rows())[0]
    nullable = source.copy()
    for column in ['outcome', 'period_id', 'period_time_ms', 'video_time_ms', 'player_jersey', 'receiver_jersey',
                   'receiver_time_ms', 'assist']:
        nullable[column] = nullable[column].astype('Int64')
    pd.testing.assert_frame_equal(veo.build_actions(nullable, GAME, TEAM_NAMES),
                                  veo.build_actions(source, GAME, TEAM_NAMES))


def event(events, action_id):
    """Evento que sale de la acción `action_id`."""
    return events.set_index('action_id').loc[action_id]


def test_a_completed_pass_is_a_pass_event_that_ends_at_its_receiver():
    """Un pase completado lleva su receptor como destino y la recepción no es otro evento."""
    events = veo.build_events(make_actions(
        {'action': 'pass', 'outcome': 1, 'tsec': 10, 'cx': 50, 'cy': 30, 'dnum': 15, 'dx': 60, 'dy': 34, 'dtsec': 12},
        {'action': 'possession', 'num': 15, 'tsec': 12, 'cx': 60, 'cy': 34},
        {'action': 'pass', 'outcome': 1, 'num': 15, 'tsec': 14, 'dnum': 8, 'dx': 50, 'dy': 34, 'dtsec': 16},
    ))
    assert list(events.columns) == veo.EVENT_COLUMNS and events.action_id.tolist() == [1, 3]
    passed = event(events, 1)
    assert (passed.event_type, passed.event, passed.success, passed.outcome) == ('pass', 'pass', 1, 'completed')
    assert (passed.tuple_id, passed.sub_id, passed.dnum, passed.dx, passed.dy) == (1, 1, 15, 60, 34)
    assert (passed.dst, passed.dadv, passed.action, passed.team) == (10.8, 10, 'pass', 'CD Laredo')


@pytest.mark.parametrize('restart, name', [
    ('throw_in', 'throwin'), ('goal_kick', 'goal_kick'), ('free_kick', 'free_kick_pass'),
    ('corner_kick', 'corner_pass'), ('kick_off', 'pass'),
])
def test_a_restart_at_the_same_moment_names_the_pass(restart, name):
    """El saque que acompaña a un pase le da su subtipo; el saque de centro no tiene palabra propia."""
    events = veo.build_events(make_actions({'action': restart, 'tsec': 10}, {'action': 'pass', 'outcome': 1, 'tsec': 10.05}))
    assert events.event.tolist() == [name] and events.action.tolist() == ['pass']


@pytest.mark.parametrize('seconds, name', [(2, 'throwin'), (4, 'pass')])
def test_a_lone_restart_names_the_next_pass_of_its_team_within_three_seconds(seconds, name):
    """Un saque que viene solo califica el siguiente pase de su equipo si llega a tiempo."""
    events = veo.build_events(make_actions(
        {'action': 'throw_in', 'tsec': 10, 'num': None, 'cx': None, 'cy': None},
        {'action': 'pass', 'team_id': 2, 'outcome': 1, 'tsec': 11},
        {'action': 'pass', 'outcome': 1, 'tsec': 10 + seconds},
    ))
    assert event(events, 3).event == name and event(events, 2).event == 'pass'


@pytest.mark.parametrize('after, outcome', [
    ([{'action': 'out_of_play', 'tsec': 12, 'cx': None, 'cy': None}], 'out'),
    ([{'action': 'interception', 'team_id': 2, 'num': 4, 'tsec': 12}], 'interception'),
    ([{'action': 'possession', 'team_id': 2, 'num': 4, 'tsec': 12}], 'loss'),
    ([{'action': 'duel', 'team_id': 2, 'num': 4, 'tsec': 12}], None),
])
def test_a_failed_pass_says_how_it_was_lost(after, outcome):
    """Un pase fallido sale fuera, es interceptado o lo recoge un rival; si no se sabe, queda vacío."""
    received = after[0]['action'] in ('interception', 'possession')
    target = {'dnum': 4, 'dx': 60, 'dy': 34, 'dtsec': 12} if received else {}
    events = veo.build_events(make_actions({'action': 'pass', 'outcome': 0, 'tsec': 10, **target}, *after))
    passed = event(events, 1)
    assert passed.success == 0 and (passed.outcome == outcome or (outcome is None and pd.isna(passed.outcome)))


def test_a_completed_pass_can_be_an_assist_a_shot_or_a_foul():
    """El desenlace de un pase completado mira lo que hace o le pasa al receptor."""
    events = veo.build_events(make_actions(
        {'action': 'pass', 'num': 7, 'outcome': 1, 'tsec': 10, 'dnum': 9, 'dx': 90, 'dy': 34, 'dtsec': 12},
        {'action': 'possession', 'num': 9, 'tsec': 12},
        {'action': 'shot', 'num': 9, 'tsec': 13, 'outcome': 1, 'shot_outcome': 'goal'},
        {'action': 'goal', 'num': 9, 'tsec': 13.2, 'assist': 7, 'cx': None, 'cy': None},
        {'action': 'pass', 'num': 5, 'outcome': 1, 'tsec': 40, 'dnum': 9, 'dx': 80, 'dy': 34, 'dtsec': 42},
        {'action': 'shot', 'num': 9, 'tsec': 42},
        {'action': 'pass', 'num': 5, 'outcome': 1, 'tsec': 70, 'dnum': 9, 'dx': 80, 'dy': 34, 'dtsec': 72},
        {'action': 'foul_target', 'num': 9, 'tsec': 72},
        {'action': 'foul', 'team_id': 2, 'num': 4, 'tsec': 72.03},
    ))
    assert [event(events, n).outcome for n in (1, 5, 7)] == ['goal', 'shot', 'foul']


def test_a_pass_without_receiver_ends_where_the_ball_is_next_seen():
    """Sin receptor, el destino es la siguiente fila con coordenadas, en el marco del pasador."""
    events = veo.build_events(make_actions(
        {'action': 'pass', 'outcome': 0, 'tsec': 10, 'cx': 50, 'cy': 10},
        {'action': 'out_of_play', 'tsec': 12, 'cx': None, 'cy': None},
        {'action': 'throw_in', 'team_id': 2, 'tsec': 20, 'cx': 20, 'cy': 68.5},
    ))
    passed = event(events, 1)
    assert (passed.dx, passed.dy, passed.dadv) == (85, -0.5, 35) and pd.isna(passed.dnum)


def test_a_pass_without_receiver_does_not_end_at_a_row_of_its_own_moment():
    """El destino de un pase sin receptor no sale de una fila de su mismo momento, sino de la siguiente jugada."""
    events = veo.build_events(make_actions(
        {'action': 'pass', 'outcome': 0, 'tsec': 10, 'cx': 50, 'cy': 10},
        {'action': 'duel', 'team_id': 2, 'num': 4, 'tsec': 10.05, 'cx': 54, 'cy': 58},
        {'action': 'possession', 'team_id': 2, 'num': 5, 'tsec': 13, 'cx': 30, 'cy': 40},
    ))
    passed = event(events, 1)
    assert (passed.dx, passed.dy) == (75, 28)


def test_an_assist_is_looked_for_only_in_the_half_of_the_goal():
    """El pase de gol se busca en la misma parte que el gol: un pase del mismo dorsal en la otra parte no es asistencia."""
    events = veo.build_events(make_actions(
        {'action': 'pass', 'num': 7, 'outcome': 1, 'tsec': 10, 'dnum': 9, 'dx': 60, 'dy': 34, 'dtsec': 12},
        {'action': 'shot', 'num': 9, 'tsec': 3000, 'split': 1, 'outcome': 1, 'shot_outcome': 'goal'},
        {'action': 'goal', 'num': 9, 'tsec': 3000.5, 'split': 1, 'assist': 7, 'cx': None, 'cy': None},
    ))
    assert event(events, 1).outcome == 'completed'


def test_a_pass_that_is_also_an_interception_is_one_event():
    """El mismo jugador intercepta y pasa en el mismo momento: un `interception_pass` con el éxito del pase."""
    events = veo.build_events(make_actions(
        {'action': 'interception', 'tsec': 10}, {'action': 'pass', 'outcome': 1, 'tsec': 10, 'dnum': 9, 'dx': 60, 'dy': 34, 'dtsec': 12},
    ))
    assert len(events) == 1
    assert events.iloc[0][['event_type', 'event', 'success', 'outcome', 'action']].tolist() == [
        'interception', 'interception_pass', 1, 'recovery', 'pass']


def test_no_actions_give_no_events():
    """Sin acciones el resultado es un marco vacío con las columnas de la tabla."""
    assert list(veo.build_events(make_actions()).columns) == veo.EVENT_COLUMNS


OUT = {'action': 'out_of_play', 'tsec': 11, 'cx': None, 'cy': None}


@pytest.mark.parametrize('after, expected', [
    ([{'action': 'duel', 'team_id': 2, 'tsec': 11}, {'action': 'possession', 'team_id': 2, 'tsec': 14}], (2, None)),
    ([{'action': 'possession', 'team_id': 2, 'tsec': 16}], (None, None)),
    ([OUT, {'action': 'possession', 'team_id': 2, 'tsec': 12}], (None, 'out_of_play')),
    ([{'action': 'throw_in', 'team_id': 2, 'tsec': 11}, {'action': 'pass', 'team_id': 2, 'tsec': 12}], (None, 'throw_in')),
    ([{'action': 'possession', 'team_id': 2, 'tsec': 12, 'split': 1}], (None, None)),
])
def test_ball_after_is_the_team_of_the_next_ball_row_in_time_and_before_a_stoppage(after, expected):
    """Tiene el balón el equipo de la siguiente fila con balón en 5 s de la misma parte, si antes no se para el juego."""
    rows = veo._prepare_rows(make_actions({'action': 'interception', 'tsec': 10}, *after))
    team, cut = veo._ball_after(rows, 1)
    assert (None if pd.isna(team) else team, cut) == expected


def test_build_events_gives_the_same_frame_with_the_actions_as_read_from_the_table():
    """Con las columnas enteras en coma flotante y otro índice, los eventos son los mismos."""
    actions = make_actions(
        {'action': 'throw_in', 'tsec': 10, 'num': None, 'cx': None, 'cy': None},
        {'action': 'pass', 'outcome': 1, 'tsec': 11, 'dnum': 9, 'dx': 60, 'dy': 30, 'dtsec': 12},
        {'action': 'possession', 'num': 9, 'tsec': 12},
        {'action': 'pass', 'num': 9, 'outcome': 0, 'tsec': 14},
        OUT | {'tsec': 15}, {'action': 'throw_in', 'team_id': 2, 'tsec': 30, 'cx': 40, 'cy': 68},
    )
    read = actions.astype({column: 'float64' for column in actions.columns if str(actions[column].dtype) == 'Int64'})
    read = read.iloc[::-1].set_index(pd.Index(range(100, 100 + len(read))))
    expected = veo.build_events(actions)
    assert expected.event.tolist() == ['throwin', 'pass'] and expected.outcome.tolist() == ['completed', 'out']
    pd.testing.assert_frame_equal(veo.build_events(read), expected)


RIVAL_KEEPER = {'team_id': 2, 'num': 1, 'position': 'gk'}


@pytest.mark.parametrize('tagged, after, success, outcome, dnum', [
    ({}, [], None, None, None),
    ({'outcome': 1, 'shot_outcome': 'goal'}, [{'action': 'goal', 'tsec': 10.8, 'cx': None, 'cy': None}], 1, 'goal', None),
    ({}, [{'action': 'save', 'tsec': 11.5, **RIVAL_KEEPER}], 1, 'saved', 1),
    ({}, [{'action': 'save', 'tsec': 12.5, **RIVAL_KEEPER}], None, None, None),
    ({}, [{'action': 'out_of_play', 'tsec': 11, 'cx': None, 'cy': None}, {'action': 'goal_kick', 'tsec': 30, **RIVAL_KEEPER}], 0, 'wide', None),
    ({}, [{'action': 'out_of_play', 'tsec': 11, 'cx': None, 'cy': None}, {'action': 'corner_kick', 'tsec': 30}], None, None, None),
    ({}, [{'action': 'save', 'tsec': 10.5, **RIVAL_KEEPER}, {'action': 'out_of_play', 'tsec': 11, 'cx': None, 'cy': None},
          {'action': 'goal_kick', 'tsec': 30, **RIVAL_KEEPER}], 1, 'saved', 1),
])
def test_a_shot_says_how_it_ended_only_when_veo_tells(tagged, after, success, outcome, dnum):
    """Gol, parada o fuera salen de las filas de Veo; lo demás queda vacío. La parada manda sobre el saque de puerta."""
    events = veo.build_events(make_actions({'action': 'shot', 'tsec': 10, 'cx': 90, 'cy': 30, **tagged}, *after))
    shot = event(events, 1)
    assert (shot.event_type, shot.event, shot.dx, shot.dy, shot.dst) == ('shot', 'shot', 105, 34, 15.5)
    for value, expected in ((shot.success, success), (shot.outcome, outcome), (shot.dnum, dnum)):
        assert value == expected or (expected is None and pd.isna(value))
    assert (events.event_type == 'shot').sum() == 1


@pytest.mark.parametrize('before, name', [
    ({'action': 'free_kick', 'tsec': 10}, 'free_kick_shot'),
    ({'action': 'free_kick', 'tsec': 8, 'num': None, 'cx': None, 'cy': None}, 'free_kick_shot'),
    ({'action': 'free_kick', 'tsec': 5, 'num': None, 'cx': None, 'cy': None}, 'shot'),
    ({'action': 'penalty_kick', 'tsec': 10}, 'penalty_shot'),
])
def test_a_restart_names_the_shot(before, name):
    """Un tiro junto a una falta o un penalti, o tras una falta suelta en tres segundos, lleva su subtipo."""
    events = veo.build_events(make_actions(before, {'action': 'shot', 'tsec': 10.02}))
    assert events.event.tolist() == [name]


def test_a_goal_without_a_shot_is_still_a_goal():
    """Un gol sin tiro en los tres segundos anteriores es un evento de tiro con gol y sin posición."""
    events = veo.build_events(make_actions(
        {'action': 'shot', 'tsec': 10}, {'action': 'goal', 'tsec': 20, 'num': None, 'cx': None, 'cy': None},
    ))
    goal = event(events, 2)
    assert (goal.event_type, goal.event, goal.success, goal.outcome, goal.action) == ('shot', 'shot', 1, 'goal', 'goal')
    assert pd.isna(goal.cx) and pd.isna(goal.num) and pd.isna(goal.dst) and pd.isna(event(events, 1).outcome)


def test_only_the_last_foul_before_a_penalty_kick_is_the_penalty():
    """La falta lleva el dorsal de quien la recibe; con el juego seguido, solo la última antes del lanzamiento es penalti."""
    events = veo.build_events(make_actions(
        {'action': 'foul', 'team_id': 2, 'num': 6, 'tsec': 10},
        {'action': 'pass', 'outcome': 1, 'tsec': 13, 'dnum': 9, 'dx': 90, 'dy': 30, 'dtsec': 15},
        {'action': 'foul_target', 'num': 9, 'tsec': 15},
        {'action': 'foul', 'team_id': 2, 'num': 4, 'tsec': 15.03},
        {'action': 'penalty_kick', 'num': 10, 'tsec': 60}, {'action': 'shot', 'num': 10, 'tsec': 60},
        {'action': 'foul', 'num': 5, 'tsec': 90},
        {'action': 'free_kick', 'team_id': 2, 'tsec': 100},
    ))
    fouls = events[events.event_type == 'foul'].set_index('action_id')
    assert fouls.event.to_dict() == {1: 'foul', 4: 'penalty', 7: 'foul'}
    assert fouls.outcome.to_dict() == {1: 'foul', 4: 'penalty', 7: 'foul'} and set(fouls.success) == {0}
    assert fouls.dnum.loc[4] == 9 and pd.isna(fouls.dnum.loc[1])
    assert not (events.action == 'foul_target').any()


def test_a_shot_with_its_restart_tagged_after_it_can_still_go_wide():
    """El saque marcado en el mismo instante que el tiro, aunque venga detrás, no impide que el tiro salga fuera."""
    events = veo.build_events(make_actions(
        {'action': 'shot', 'tsec': 10, 'cx': 90, 'cy': 30}, {'action': 'free_kick', 'tsec': 10.05},
        {'action': 'out_of_play', 'tsec': 11, 'cx': None, 'cy': None}, {'action': 'goal_kick', 'tsec': 30, **RIVAL_KEEPER},
    ))
    shot = event(events, 1)
    assert (shot.event, shot.success, shot.outcome) == ('free_kick_shot', 0, 'wide')


def test_a_shot_followed_by_a_goal_of_its_team_is_the_goal():
    """Un tiro sin desenlace seguido en tres segundos de un gol de su equipo es el gol, y no sale otro evento."""
    events = veo.build_events(make_actions(
        {'action': 'shot', 'tsec': 10}, {'action': 'goal', 'tsec': 12, 'num': None, 'cx': None, 'cy': None},
    ))
    shot = event(events, 1)
    assert (shot.success, shot.outcome) == (1, 'goal') and (events.event_type == 'shot').sum() == 1


def test_only_the_last_shot_before_a_goal_is_the_goal():
    """Con un rechace, solo el último tiro del equipo antes del gol es el gol."""
    events = veo.build_events(make_actions(
        {'action': 'shot', 'tsec': 10}, {'action': 'shot', 'tsec': 11},
        {'action': 'goal', 'tsec': 12, 'num': None, 'cx': None, 'cy': None},
    ))
    assert pd.isna(event(events, 1).outcome) and (event(events, 2).success, event(events, 2).outcome) == (1, 'goal')
    assert (events.event_type == 'shot').sum() == 2


def test_a_goal_row_belongs_to_the_shot_tagged_as_goal():
    """Con un tiro marcado como gol y otro sin marcar antes de la fila `goal`, el gol es solo el marcado."""
    events = veo.build_events(make_actions(
        {'action': 'shot', 'tsec': 10, 'outcome': 1, 'shot_outcome': 'goal'}, {'action': 'shot', 'tsec': 11},
        {'action': 'goal', 'tsec': 12, 'num': None, 'cx': None, 'cy': None},
    ))
    goals = events[events.outcome == 'goal']
    assert goals.action_id.tolist() == [1] and pd.isna(event(events, 2).outcome)


RIVAL = {'team_id': 2, 'num': 4}
OWN_NEXT = {'action': 'pass', 'outcome': 1, 'tsec': 12, 'dnum': 9, 'dx': 60, 'dy': 34, 'dtsec': 14}
RIVAL_NEXT = {**OWN_NEXT, 'team_id': 2}
OUT_NEXT = {'action': 'out_of_play', 'tsec': 12, 'cx': None, 'cy': None}


def pair(events, *action_ids):
    """Eventos de esas acciones, como lista de (event, success, outcome, tuple_id, dnum)."""
    rows = events.set_index('action_id').loc[list(action_ids)]
    return [tuple(None if pd.isna(v) else v for v in row) for row in rows[['event', 'success', 'outcome', 'tuple_id', 'dnum']].values]


@pytest.mark.parametrize('first, second, after, expected', [
    ('duel', 'duel', OWN_NEXT, [('duel', 1, None, 1, 4), ('duel', 0, None, 1, 8)]),
    ('duel', 'duel', RIVAL_NEXT, [('duel', 0, None, 2, 4), ('duel', 1, None, 2, 8)]),
    ('duel', 'duel', OUT_NEXT, [('duel', None, 'out', 1, 4), ('duel', None, 'out', 1, 8)]),
    ('dribble', 'dribble_target', OWN_NEXT, [('dribble', 1, None, 1, 4), ('tackle', 0, None, 1, 8)]),
    ('tackle_target', 'tackle', RIVAL_NEXT, [('dribble', 0, 'loss', 2, 4), ('tackle', 1, 'recovery', 2, 8)]),
])
def test_a_dispute_is_a_tuple_won_by_whoever_has_the_ball_next(first, second, after, expected):
    """Las dos filas de una disputa comparten tupla; gana el equipo que tiene el balón después, si se sabe."""
    events = veo.build_events(make_actions(
        {'action': first, 'tsec': 10}, {'action': second, 'tsec': 10.03, **RIVAL}, after,
    ))
    assert pair(events, 1, 2) == expected and (events.event_type == 'duel').sum() == 2


@pytest.mark.parametrize('extra', [
    [{'action': 'dribble_target', 'tsec': 10, **RIVAL}],
    [{'action': 'duel', 'tsec': 10}, {'action': 'duel', 'tsec': 10, **RIVAL}],
    [{'action': 'dribble', 'tsec': 10}, {'action': 'dribble_target', 'tsec': 10, **RIVAL}],
])
def test_several_rows_about_the_same_two_players_are_one_dispute(extra):
    """Veo describe a veces la misma disputa con varias filas: sale una sola tupla, con el subtipo más específico."""
    events = veo.build_events(make_actions(
        *extra, {'action': 'tackle_target', 'tsec': 10.05}, {'action': 'tackle', 'tsec': 10.08, **RIVAL}, RIVAL_NEXT,
    ))
    duels = events[events.event_type == 'duel']
    assert sorted(zip(duels.team_id, duels.event, duels.success)) == [(1, 'dribble', 0), (2, 'tackle', 1)]
    assert duels.tuple_id.nunique() == 1


def test_the_same_shirt_number_on_both_sides_is_still_two_players():
    """Dorsal 11 contra dorsal 11: se empareja por equipo y dorsal, no por dorsal."""
    events = veo.build_events(make_actions(
        {'action': 'dribble_target', 'team_id': 2, 'num': 11, 'tsec': 10}, {'action': 'tackle_target', 'num': 11, 'tsec': 10},
        {'action': 'tackle', 'team_id': 2, 'num': 11, 'tsec': 10.03}, RIVAL_NEXT,
    ))
    duels = events[events.event_type == 'duel']
    assert sorted(zip(duels.team_id, duels.num, duels.event, duels.dnum)) == [(1, 11, 'dribble', 11), (2, 11, 'tackle', 11)]


@pytest.mark.parametrize('rows, expected', [
    ([{'action': 'tackle_target', 'tsec': 10}], [(1, 'dribble')]),
    ([{'action': 'dribble_target', 'tsec': 10}], [(1, 'tackle')]),
    ([{'action': 'duel', 'tsec': 10}], [(1, 'duel')]),
    ([{'action': 'duel', 'tsec': 10}, {'action': 'duel', 'tsec': 10.03, **RIVAL}, {'action': 'duel', 'tsec': 10.1, 'team_id': 2, 'num': 11}],
     [(1, 'duel'), (2, 'duel'), (3, 'duel')]),
])
def test_rows_without_a_partner_are_events_on_their_own(rows, expected):
    """Una fila sin pareja da el evento de su lado, sin rival; con tres jugadores sobra uno."""
    events = veo.build_events(make_actions(*rows, OWN_NEXT))
    duels = events[events.event_type == 'duel']
    assert list(zip(duels.action_id, duels.event)) == expected
    assert (duels.tuple_id == duels.action_id).sum() == (2 if len(rows) == 3 else 1)


@pytest.mark.parametrize('rows, after, expected', [
    (['interception', 'possession'], OWN_NEXT, ('interception', 'interception', 1, 'recovery')),
    (['interception', 'possession'], RIVAL_NEXT, ('interception', 'interception', 0, 'loss')),
    (['interception'], OUT_NEXT, ('interception', 'interception', None, 'out')),
    (['possession', 'loose'], OWN_NEXT, ('pickup', 'pickup', 1, 'posession')),
    (['possession', 'save', 'loose'], RIVAL_NEXT, ('pickup', 'pickup', 0, 'loss')),
    (['possession'], OWN_NEXT, ('pickup', 'pickup', 1, 'posession')),
    (['save'], OWN_NEXT, ('pickup', 'pickup', 1, 'posession')),
    (['save', 'possession', 'interception'], OWN_NEXT, ('interception', 'interception', 1, 'recovery')),
])
def test_a_player_who_wins_the_ball_gives_one_event(rows, after, expected):
    """Varias filas del mismo jugador en el mismo momento son un solo balón ganado, y manda la intercepción."""
    events = veo.build_events(make_actions(*[{'action': action, 'tsec': 10} for action in rows], after))
    won = events[events.event_type.isin(['interception', 'pickup'])]
    assert len(won) == 1
    row = won.iloc[0]
    assert (row.event_type, row.event, None if pd.isna(row.success) else row.success, row.outcome) == expected


def test_a_save_after_a_shot_and_a_reception_are_not_ball_won_events():
    """La parada que sigue a un tiro y la recepción de un pase completado ya están contadas en otro evento."""
    events = veo.build_events(make_actions(
        {'action': 'pass', 'outcome': 1, 'tsec': 10, 'dnum': 9, 'dx': 60, 'dy': 34, 'dtsec': 12},
        {'action': 'possession', 'num': 9, 'tsec': 12},
        {'action': 'shot', 'num': 9, 'tsec': 13}, {'action': 'save', 'tsec': 14, **RIVAL},
    ))
    assert events.event_type.tolist() == ['pass', 'shot']


def test_who_has_the_ball_next_does_not_cross_the_half_time():
    """La última disputa de una parte no se decide con la primera jugada de la siguiente."""
    events = veo.build_events(make_actions({'action': 'duel', 'tsec': 10}, {**OWN_NEXT, 'split': 1}))
    assert pd.isna(event(events, 1).success)


def test_a_player_whose_interception_is_a_pass_gets_no_pickup_at_the_same_moment():
    """Quien intercepta y pasa a la vez ya tiene su `interception_pass`: su `possession` de ese momento no da un `pickup`."""
    events = veo.build_events(make_actions(
        {'action': 'interception', 'tsec': 10}, {'action': 'pass', 'outcome': 1, 'tsec': 10.02, 'dnum': 9, 'dx': 60,
                                                 'dy': 34, 'dtsec': 12},
        {'action': 'possession', 'tsec': 10.05},
    ))
    assert events.event.tolist() == ['interception_pass']
