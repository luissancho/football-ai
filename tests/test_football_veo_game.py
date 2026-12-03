"""Tests of `mtpy.lib.veo_game`: loading one Veo game and joining its events with the players."""
import pandas as pd
import pytest

from mtpy.lib import veo, veo_game
from mtpy.lib.veo_plays import PLAY_COLUMNS, build_plays
from mtpy.models import football as models
from tests.veo_samples import GAME, make_actions, make_game

PLAYER_COLUMNS = ['team_id', 'num', 'player_id', 'player', 'started', 'minutes']


def make_events(*rows: dict) -> pd.DataFrame:
    """Build events from simple passes, one per dictionary, spaced so that each one is its own event."""
    return veo.build_events(make_actions(*[{'tsec': 10 + 30 * i, **row} for i, row in enumerate(rows)]))


def make_players() -> pd.DataFrame:
    """Two players with the same shirt number in different teams."""
    return pd.DataFrame({'team_id': [1, 2], 'num': [8, 8], 'player_id': [5, 8], 'player': ['Chispa', 'Rival'],
                         'started': [1, 0], 'minutes': [89, 30]})


def stub_database(monkeypatch, players, actions, events, labels, calls):
    """Replace the database reads of `load_game`, recording each query in `calls` by table."""
    game = {'competition_id': 3, 'day': 12, 'game_id': 99, 'team_id': 1, 'team': 'CD Laredo', 'code': 'LAR',
            'rival_id': 2, 'rival': 'CD Bezana', 'rival_code': 'BEZ', 'loc': 'away'}
    monkeypatch.setattr(veo_game, 'get_team_game', lambda ckey, day, team: {**game, 'ckey': ckey, 'asked': team})

    def stub(model, frame):
        def get_results(self, query=None, formatted=False):
            calls[model.table] = query
            return frame
        monkeypatch.setattr(model, 'get_results', get_results)

    stub(models.GamesPlayers, players)
    stub(models.VeoGamesActions, actions)
    stub(models.VeoGamesEvents, events)
    stub(models.VeoModels, labels)


def test_attach_players_puts_name_and_minutes_by_team_and_number():
    """Cada evento recibe el nombre, si fue titular y los minutos del jugador de su equipo con ese dorsal."""
    events = make_events({'team_id': 1, 'num': 9}, {'team_id': 2, 'num': 9})
    players = pd.DataFrame({'team_id': [1, 2], 'num': [9, 9], 'player_id': [5, 8], 'player': ['Chispa', 'Rival'],
                            'started': [1, 0], 'minutes': [89, 30]})
    out = veo_game.attach_players(events, players)
    assert out[['team_id', 'player', 'started', 'minutes']].values.tolist() == [[1, 'Chispa', 1, 89], [2, 'Rival', 0, 30]]


def test_attach_players_leaves_unknown_numbers_empty_and_counts_them():
    """Un dorsal de Veo que no está en `games_players` queda sin jugador y aparece en el recuento."""
    events = make_events({'team_id': 1, 'num': 9}, {'team_id': 1, 'num': 99}, {'team_id': 1, 'num': 99})
    players = pd.DataFrame({'team_id': [1], 'num': [9], 'player_id': [5], 'player': ['Chispa'], 'started': [1], 'minutes': [89]})
    out = veo_game.attach_players(events, players)
    assert pd.isna(out.loc[out.num == 99, 'player']).all()
    assert veo_game.unknown_numbers(events, players).values.tolist() == [[1, 99, 2]]


def test_attach_players_replaces_columns_keeps_rows_and_treats_a_repeated_number_as_unknown():
    """Las columnas se sustituyen, las filas no se multiplican ni se reordenan, y un dorsal repetido en un equipo queda sin jugador y se cuenta."""
    events = make_events({'team_id': 1, 'num': 8}, {'team_id': 2, 'num': 8})
    events['player'] = 'viejo'
    players = pd.concat([make_players(), make_players().iloc[[0]].assign(player='Copia')], ignore_index=True)
    out = veo_game.attach_players(events, players)
    assert len(out) == len(events)
    assert out['event_id'].tolist() == events['event_id'].tolist()
    assert out.loc[out.team_id == 1, ['player', 'player_id', 'started', 'minutes']].isna().all().all()
    assert out.loc[out.team_id == 2, 'player'].tolist() == ['Rival']
    assert veo_game.unknown_numbers(events, players).values.tolist() == [[1, 8, 1]]


def test_attach_players_without_players_leaves_the_four_columns_empty():
    """Sin jugadores, las cuatro columnas existen y están vacías."""
    events = make_events({'team_id': 1, 'num': 8})
    out = veo_game.attach_players(events, pd.DataFrame(columns=PLAYER_COLUMNS))
    assert out[['player', 'player_id', 'started', 'minutes']].isna().all().all()


def test_label_falls_back_to_the_internal_name():
    """La etiqueta pedida se devuelve y, si falta, sale el nombre interno."""
    labels = {'Actions': {'pass': 'Pase'}}
    assert veo_game.label(labels, 'Actions', 'pass') == 'Pase'
    assert veo_game.label(labels, 'Actions', 'shot') == 'shot'
    assert veo_game.label(labels, 'Outcomes', 'x') == 'x'


def test_load_game_brings_game_players_events_and_labels(fresh_app, monkeypatch):
    """La carga junta el partido, sus jugadores, sus eventos con nombre y las etiquetas en el idioma pedido."""
    actions = make_actions({'num': 8, 'outcome': 1}, {'num': 77, 'team_id': 2, 'outcome': 1})
    events = veo.build_events(actions)
    labels = pd.DataFrame({'model': ['Actions', 'Actions'], 'name': ['pass', 'shot'],
                           'lang_en': ['Pass', 'Shot'], 'lang_es': ['Pase', None]})
    calls = {}
    stub_database(monkeypatch, make_players(), actions, events, labels, calls)

    loaded = veo_game.load_game('es-2627-5-3', 12, 'lar')

    assert loaded.game['rival'] == 'CD Bezana'
    assert loaded.game['ckey'] == ['es', '2627', '5', '3'] and loaded.game['asked'] == 'lar'
    expected = ['competition_id = 3', 'day = 12', 'game_id = 99']
    assert calls['football.games_players'] == {'filters': expected}
    assert calls['football.veo_games_actions'] == {'filters': expected}
    assert calls['football.veo_games_events'] == {'filters': expected}
    assert 'Chispa' in loaded.events['player'].tolist() and 'Chispa' in loaded.actions['player'].tolist()
    assert loaded.labels['Actions'] == {'pass': 'Pase', 'shot': 'shot'}
    assert loaded.warnings == []


def test_load_game_without_events_says_what_to_run(fresh_app, monkeypatch):
    """Sin eventos de Veo cargados, el error dice qué pipelines ejecutar."""
    stub_database(monkeypatch, make_players(), make_actions({'num': 8}), pd.DataFrame(), pd.DataFrame(), {})
    with pytest.raises(veo_game.VeoGameError) as error:
        veo_game.load_game('es-2627-5-3', 12, 'LAR')
    assert str(error.value) == ('El partido no tiene eventos de Veo: ejecuta antes los pipelines veo_games_actions '
                                'y veo_games_events de ese partido')


def test_load_game_without_players_warns_and_goes_on_with_numbers(fresh_app, monkeypatch, capsys):
    """Sin `games_players` del partido, se avisa y los eventos quedan solo con dorsal."""
    actions = make_actions({'num': 8, 'outcome': 1})
    stub_database(monkeypatch, pd.DataFrame(columns=PLAYER_COLUMNS), actions, veo.build_events(actions),
                  pd.DataFrame(), {})

    loaded = veo_game.load_game('es-2627-5-3', 12, 'LAR')

    no_players = 'El partido no tiene jugadores en games_players: ejecuta wp_games_players; se sigue solo con dorsales'
    no_labels = 'veo_models está vacía: las etiquetas son los nombres internos'
    assert loaded.warnings == [no_players, no_labels]
    assert no_players in capsys.readouterr().out
    assert loaded.events['player'].isna().all() and loaded.events['num'].notna().all()


def test_load_game_brings_the_plays_and_the_play_of_each_event(fresh_app, monkeypatch):
    """La carga trae las jugadas del partido y cada evento con su jugada."""
    actions, events = make_game({'event_type': 'pass', 'success': 1},
                                {'team_id': 2, 'num': 5, 'event_type': 'pass', 'success': 1},
                                {'event_type': 'pass', 'success': 1})
    stub_database(monkeypatch, make_players(), actions, events, pd.DataFrame(), {})

    loaded = veo_game.load_game('es-2627-5-3', 12, 'LAR')

    assert list(loaded.plays.columns) == PLAY_COLUMNS
    assert loaded.plays['team_id'].tolist() == [1, 2, 1]
    assert loaded.events['play_id'].tolist() == [1, 2, 3]
    assert loaded.events['play_team_id'].tolist() == [1, 2, 1]
    assert not any('jugadas' in warning for warning in loaded.warnings)


def test_load_game_without_actions_warns_and_goes_on_without_plays(fresh_app, monkeypatch, capsys):
    """Sin acciones se avisa de que falta ejecutar veo_games_actions, sin nombres de columnas, y se sigue sin jugadas."""
    _, events = make_game({'event_type': 'pass', 'success': 1}, {'team_id': 2, 'event_type': 'pass', 'success': 1})
    stub_database(monkeypatch, make_players(), pd.DataFrame(), events, pd.DataFrame(), {})

    loaded = veo_game.load_game('es-2627-5-3', 12, 'LAR')

    assert loaded.plays.empty and list(loaded.plays.columns) == PLAY_COLUMNS
    assert loaded.warnings[-1] == (
        'El partido no tiene acciones de Veo: ejecuta veo_games_actions de ese partido; se sigue sin jugadas'
    )
    assert not any('jugadas:' in warning or 'columnas' in warning for warning in loaded.warnings)
    assert loaded.warnings[-1] in capsys.readouterr().out
    assert loaded.events['event_id'].tolist() == events['event_id'].tolist()
    assert loaded.events[['play_id', 'play_team_id', 'play_type', 'play_outcome']].isna().all().all()


def test_load_game_warns_and_goes_on_without_plays_when_build_plays_fails(fresh_app, monkeypatch, capsys):
    """Con acciones a las que les falta una columna, la carga avisa de que no ha podido calcular las jugadas y sigue sin ellas."""
    actions, events = make_game({'event_type': 'pass', 'success': 1}, {'team_id': 2, 'event_type': 'pass', 'success': 1})
    stub_database(monkeypatch, make_players(), actions.drop(columns=['action_id']), events, pd.DataFrame(), {})

    loaded = veo_game.load_game('es-2627-5-3', 12, 'LAR')

    assert loaded.plays.empty and list(loaded.plays.columns) == PLAY_COLUMNS
    warned = [warning for warning in loaded.warnings if warning.startswith('No se han podido calcular las jugadas')]
    assert len(warned) == 1 and 'action_id' in warned[0] and warned[0] in capsys.readouterr().out
    assert loaded.events[['play_id', 'play_team_id', 'play_type', 'play_outcome']].isna().all().all()


def test_load_game_warns_when_the_game_has_no_plays(fresh_app, monkeypatch):
    """Un partido sin ningún evento de posesión ni saque no tiene jugadas, y la carga lo avisa."""
    actions, events = make_game({'event_type': 'pass', 'success': 0}, {'team_id': 2, 'event_type': 'pass', 'success': 0})
    stub_database(monkeypatch, make_players(), actions, events, pd.DataFrame(), {})

    loaded = veo_game.load_game('es-2627-5-3', 12, 'LAR')

    assert loaded.plays.empty and list(loaded.plays.columns) == PLAY_COLUMNS
    assert any('no tiene jugadas' in warning for warning in loaded.warnings)


def make_frame(rows: list[dict]) -> pd.DataFrame:
    """Build events with the columns the chart functions read, from simple dictionaries."""
    columns = ['event_type', 'event', 'success', 'outcome', 'team_id', 'position', 'num', 'cx', 'cy', 'dnum', 'dx',
               'dy', 'tsec', 'split', 'player', 'started']
    return pd.DataFrame(rows).reindex(columns=columns)


def test_summary_counts_events_by_team_with_success_rate():
    """El resumen cuenta los eventos de cada equipo por tipo y da el porcentaje de éxito sobre los de éxito conocido."""
    events = make_frame([
        {'event_type': 'pass', 'event': 'pass', 'success': 1, 'team_id': 1},
        {'event_type': 'pass', 'event': 'pass', 'success': 0, 'team_id': 1},
        {'event_type': 'shot', 'event': 'shot', 'team_id': 1},
        {'event_type': 'pass', 'event': 'pass', 'success': 1, 'team_id': 2},
        {'event_type': 'shot', 'event': 'shot', 'team_id': 2},
    ])
    game = {'team_id': 1, 'team': 'CD Laredo', 'rival_id': 2, 'rival': 'CD Bezana'}
    labels = {'EventTypes': {'pass': 'Pases', 'shot': 'Tiros'}, 'Events': {'pass': 'Pase', 'shot': 'Tiro'}}
    out = veo_game.summary(events, game, labels)
    assert list(out.columns) == ['CD Laredo', 'CD Laredo %', 'CD Bezana', 'CD Bezana %']
    assert out.index.names == ['event_type', 'event']
    assert out.loc[('Pases', 'Pase')].tolist() == [2, 50.0, 1, 100.0]
    assert out.loc[('Tiros', 'Tiro'), ['CD Laredo', 'CD Bezana']].tolist() == [1, 1]
    assert pd.isna(out.loc[('Tiros', 'Tiro'), 'CD Laredo %'])


def test_mean_positions_averages_by_number_without_goalkeepers():
    """La posición media por dorsal promedia sus eventos, deja fuera al portero y admite filtrar por parte."""
    events = make_frame([
        {'team_id': 1, 'position': 'fp', 'num': 8, 'cx': 40, 'cy': 20, 'split': 1, 'player': 'Chispa', 'started': 1},
        {'team_id': 1, 'position': 'fp', 'num': 8, 'cx': 60, 'cy': 40, 'split': 2, 'player': 'Chispa', 'started': 1},
        {'team_id': 1, 'position': 'gk', 'num': 1, 'cx': 5, 'cy': 34, 'split': 1},
        {'team_id': 2, 'position': 'fp', 'num': 9, 'cx': 70, 'cy': 30, 'split': 1},
    ])
    out = veo_game.mean_positions(events, 1)
    assert out.index.tolist() == [8]
    assert out.loc[8, ['cx', 'cy', 'events', 'player', 'started']].tolist() == [50, 30, 2, 'Chispa', 1]
    assert veo_game.mean_positions(events, 1, split=2).loc[8, ['cx', 'cy', 'events']].tolist() == [60, 40, 1]


def test_passes_split_completed_received_failed_and_destinations():
    """Los pases se reparten en origen y destino de los completados y de los fallidos, solo de ese equipo."""
    events = make_frame([
        {'event_type': 'pass', 'success': 1, 'team_id': 1, 'cx': 40, 'cy': 30, 'dx': 60, 'dy': 30},
        {'event_type': 'pass', 'success': 0, 'team_id': 1, 'cx': 50, 'cy': 34, 'dx': 70, 'dy': 20},
        {'event_type': 'pass', 'success': 1, 'team_id': 2, 'cx': 10, 'cy': 10, 'dx': 20, 'dy': 10},
        {'event_type': 'shot', 'success': 1, 'team_id': 1, 'cx': 90, 'cy': 34},
    ])
    out = veo_game.passes(events, 1)
    assert list(out) == ['completed', 'received', 'failed', 'destinations']
    assert out['completed'].values.tolist() == [[40, 30]]
    assert out['received'].values.tolist() == [[60, 30]]
    assert out['failed'].values.tolist() == [[50, 34]]
    assert out['destinations'].values.tolist() == [[70, 20]]
    assert list(out['received'].columns) == ['cx', 'cy']


def test_pass_network_counts_pairs_and_filters_by_min_count():
    """La red de pases cuenta los pares pasador-receptor completados y con min_count deja solo los frecuentes."""
    events = make_frame([
        {'event_type': 'pass', 'success': 1, 'team_id': 1, 'num': 8, 'dnum': 9, 'cx': 40, 'cy': 30, 'started': 1},
        {'event_type': 'pass', 'success': 1, 'team_id': 1, 'num': 8, 'dnum': 9, 'cx': 50, 'cy': 30, 'started': 1},
        {'event_type': 'pass', 'success': 1, 'team_id': 1, 'num': 9, 'dnum': 8, 'cx': 60, 'cy': 40, 'started': 0},
        {'event_type': 'pass', 'success': 0, 'team_id': 1, 'num': 9, 'dnum': 8, 'cx': 60, 'cy': 40, 'started': 0},
    ])
    nodes, edges = veo_game.pass_network(events, 1, min_count=2)
    assert edges.values.tolist() == [[8, 9, 2]]
    assert list(edges.columns) == ['num', 'dnum', 'count']
    assert nodes.index.tolist() == [8, 9]
    assert nodes.loc[8, ['cx', 'cy', 'passes', 'started']].tolist() == [45, 30, 3, 1]
    assert nodes.loc[9, ['cx', 'cy', 'passes', 'started']].tolist() == [60, 40, 3, 0]


def test_shots_pick_the_shots_of_the_team():
    """Los tiros de un equipo son sus eventos de tipo tiro con desenlace (gol, parada o fuera); uno sin desenlace no es un tiro."""
    events = make_frame([
        {'event_type': 'pass', 'outcome': 'loss', 'team_id': 1},
        {'event_type': 'shot', 'outcome': 'goal', 'team_id': 1},
        {'event_type': 'shot', 'outcome': 'wide', 'team_id': 2},
        {'event_type': 'shot', 'outcome': None, 'team_id': 1},
        {'event_type': 'shot', 'outcome': 'saved', 'team_id': 1},
    ])
    assert veo_game.shots(events, 1).index.tolist() == [1, 4]
    assert veo_game.shots(events, 2).index.tolist() == [2]


def pass_by(team_id: int, success: int = 1, **row) -> dict:
    """One row of `make_game`: a pass of `team_id` with that `success`, plus the given keys."""
    return {'team_id': team_id, 'event_type': 'pass', 'success': success, **row}


def plays_of(*rows: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The plays and the events with their play of a synthetic game built by `make_game`."""
    plays, events = build_plays(*make_game(*rows))
    return events, plays


def test_every_loss_of_a_team_is_a_recovery_of_the_other():
    """Cada pérdida de un equipo es una recuperación del otro, y la jugada que empieza tras una parada no es recuperación."""
    events, plays = plays_of(pass_by(1), pass_by(2), pass_by(1), pass_by(2), pass_by(1),
                             {'team_id': 1, 'action': 'out_of_play'}, pass_by(2))
    assert plays['end'].tolist() == ['rival', 'rival', 'rival', 'rival', 'out_of_play', 'period_end']

    for team_id, rival_id in [(1, 2), (2, 1)]:
        assert len(veo_game.losses(events, plays, team_id)) == len(veo_game.recoveries(events, plays, rival_id)) == 2
    assert veo_game.losses(events, plays, 1)['play_id'].tolist() == [1, 3]
    assert veo_game.recoveries(events, plays, 2)['play_id'].tolist() == [2, 4]
    assert 6 not in veo_game.recoveries(events, plays, 2)['play_id'].tolist()


def test_losses_and_recoveries_include_intercepted_passes_and_won_loose_balls():
    """Un pase interceptado es pérdida y un balón suelto ganado que abre jugada es recuperación, aunque su outcome no lo diga."""
    events, plays = plays_of(
        pass_by(1),
        pass_by(1, 0, outcome='interception'),
        {'team_id': 2, 'event_type': 'interception', 'success': 1},
        pass_by(2, 0),
        {'team_id': 1, 'event_type': 'pickup', 'success': 1, 'outcome': 'posession'},
        pass_by(1, 0),
        {'team_id': 2, 'event_type': 'pickup', 'success': 1, 'outcome': 'posession'},
    )
    losses = veo_game.losses(events, plays, 1)
    recoveries = veo_game.recoveries(events, plays, 2)
    assert losses.index.tolist() == [1, 5] and losses['outcome'].tolist()[0] == 'interception'
    assert recoveries.index.tolist() == [2, 6] and recoveries['outcome'].tolist()[1] == 'posession'


def lone_restart_game() -> tuple[pd.DataFrame, pd.DataFrame]:
    """A game in which a lone throw-in of team 1 at minute 1 is won at once by team 2, with no event of team 1."""
    return plays_of(
        pass_by(2, num=5, tsec=60),
        {'team_id': 1, 'action': 'throw_in', 'tsec': 70, 'cx': 40},
        {'team_id': 2, 'num': 7, 'event_type': 'interception', 'success': 1, 'cx': 60, 'tsec': 75},
        {'team_id': 2, 'num': 9, 'event_type': 'shot', 'outcome': 'wide', 'cx': 90, 'tsec': 80},
    )


def test_a_lone_restart_won_at_once_by_the_rival_is_a_loss():
    """Un saque suelto que el rival gana enseguida es una pérdida, aunque su jugada no tenga eventos del equipo."""
    events, plays = lone_restart_game()
    assert plays.loc[plays['play_id'] == 2, ['team_id', 'restart', 'end', 'events']].values.tolist() == [
        [1, 'throw_in', 'rival', 0]]

    losses = veo_game.losses(events, plays, 1)
    assert len(losses) == len(veo_game.recoveries(events, plays, 2)) == 1
    row = losses.iloc[0]
    assert [row['play_id'], row['team_id'], row['team'], row['split'], row['minute'], row['tsec'], row['event']] == [
        2, 1, 'CD Laredo', 0, 1, 70, 'throw_in']
    assert losses[['num', 'position', 'cx', 'cy', 'event_type', 'action_id']].isna().all().all()
    assert not losses.index.isin(events.index).any()


def test_the_context_of_a_loss_without_events_is_its_empty_play_and_the_next_one():
    """El contexto de una pérdida sin eventos del equipo es su jugada vacía y la siguiente, sin nada señalado, y solo sale sin filtro."""
    events, plays = lone_restart_game()
    assert veo_game.loss_contexts(events, plays, 1) == {}

    contexts = veo_game.loss_contexts(events, plays, 1, own_half=False)
    assert list(contexts) == ["1' | #? | throw_in -> wide"]
    context = contexts["1' | #? | throw_in -> wide"]
    assert context['play_id'] == 2
    assert context['events']['play_id'].tolist() == [3, 3]
    assert context['highlight'] == [False, False]


def loss_game() -> tuple[pd.DataFrame, pd.DataFrame]:
    """A game in which team 1 loses the ball with a pass of #10 at minute 10 and team 2 shoots wide after it."""
    return plays_of(
        pass_by(1, num=8, cx=30, tsec=600),
        pass_by(1, 0, num=10, cx=40, cy=20, tsec=605, outcome='interception'),
        {'team_id': 2, 'num': 5, 'event_type': 'interception', 'success': 1, 'cx': 60, 'cy': 30, 'tsec': 610},
        {'team_id': 2, 'num': 9, 'event_type': 'shot', 'outcome': 'wide', 'cx': 90, 'cy': 34, 'tsec': 615},
        {'team_id': 1, 'num': 1, 'event_type': 'pickup', 'success': 1, 'tsec': 620},
    )


def test_a_loss_context_shows_its_play_and_the_next_one():
    """El contexto de una pérdida es su jugada y la siguiente, con la pérdida señalada y el rival volteado."""
    events, plays = loss_game()
    contexts = veo_game.loss_contexts(events, plays, 1)

    assert list(contexts) == ["10' | #10 | pass -> wide"]
    context = contexts["10' | #10 | pass -> wide"]
    assert context['play_id'] == 1
    assert context['events']['play_id'].tolist() == [1, 1, 2, 2]
    assert context['highlight'] == [False, True, False, False]
    assert context['events']['cx'].tolist() == [30, 40, 105 - 60, 105 - 90]
    assert context['events']['cy'].tolist() == [34, 20, 68 - 30, 68 - 34]


def test_a_recovery_context_shows_the_previous_play_and_its_own():
    """El contexto de una recuperación es la jugada anterior y la suya, con la recuperación señalada y el rival volteado."""
    events, plays = loss_game()
    contexts = veo_game.recovery_contexts(events, plays, 2)

    assert list(contexts) == ["10' | #5 | interception (wide)"]
    context = contexts["10' | #5 | interception (wide)"]
    assert context['play_id'] == 2
    assert context['events']['play_id'].tolist() == [1, 1, 2, 2]
    assert context['highlight'] == [False, False, True, False]
    assert context['events']['cx'].tolist() == [105 - 30, 105 - 40, 60, 90]


def test_a_loss_without_a_next_play_comes_alone():
    """Una pérdida sin jugada siguiente en su parte sale sola, con un guion como desenlace y el dorsal vacío como ?."""
    events, plays = plays_of(pass_by(1, num=None, tsec=60), pass_by(2, tsec=65), pass_by(1, split=1, tsec=3000))
    # build_plays always opens the play that ends the previous one with `rival`: the case is built by leaving it out.
    plays = plays[plays['play_id'] != 2]
    events = events[events['play_id'] != 2]

    contexts = veo_game.loss_contexts(events, plays, 1)

    assert list(contexts) == ["1' | #? | pass -> -"]
    assert contexts["1' | #? | pass -> -"]['events']['play_id'].tolist() == [1]
    assert contexts["1' | #? | pass -> -"]['highlight'] == [True]


def test_contexts_filter_by_half_with_the_event_origin():
    """Los contextos se filtran por el origen del evento: campo propio por debajo de 52,5 y campo rival desde 52,5."""
    events, plays = plays_of(
        pass_by(1, num=4, cx=52.4),
        {'team_id': 2, 'num': 7, 'event_type': 'interception', 'success': 1, 'cx': 52.4},
        pass_by(2, 0, num=7),
        pass_by(1, num=6, cx=52.5),
        {'team_id': 2, 'num': 9, 'event_type': 'interception', 'success': 1, 'cx': 52.5},
    )
    assert [context['play_id'] for context in veo_game.loss_contexts(events, plays, 1).values()] == [1]
    assert [context['play_id'] for context in veo_game.loss_contexts(events, plays, 1, own_half=False).values()] == [1, 3]
    assert [context['play_id'] for context in veo_game.recovery_contexts(events, plays, 2).values()] == [4]
    assert [context['play_id'] for context in veo_game.recovery_contexts(events, plays, 2, rival_half=False).values()] == [2, 4]


LABELS = {
    'Events': {'pass': 'Pase', 'interception': 'Intercepción', 'throwin': 'Saque de banda (evento)'},
    'Outcomes': {'wide': 'Fuera'},
    'Actions': {'throw_in': 'Saque de banda'},
}


def test_context_and_attack_titles_use_the_labels_when_given():
    """Con etiquetas, los títulos de contextos y ataques traducen evento y desenlace, y el saque de una pérdida sin eventos sale con la etiqueta de su acción."""
    events, plays = loss_game()
    assert list(veo_game.loss_contexts(events, plays, 1, labels=LABELS)) == ["10' | #10 | Pase -> Fuera"]
    assert list(veo_game.recovery_contexts(events, plays, 2, labels=LABELS)) == ["10' | #5 | Intercepción (Fuera)"]

    events, plays = lone_restart_game()
    assert list(veo_game.loss_contexts(events, plays, 1, own_half=False, labels=LABELS)) == [
        "1' | #? | Saque de banda -> Fuera"]

    events, plays = plays_of(
        pass_by(1, num=8, tsec=10), {'team_id': 1, 'num': 9, 'event_type': 'shot', 'outcome': 'wide', 'tsec': 12},
        {'team_id': 1, 'num': 10, 'event_type': 'shot', 'tsec': 14},
    )
    assert list(veo_game.shot_attacks(events, plays, 1, labels=LABELS)) == ["0' | #9 | Fuera"]


def test_context_titles_keep_the_internal_names_without_a_label():
    """Un nombre sin etiqueta, o sin etiquetas, sale tal cual en el título."""
    events, plays = loss_game()
    assert list(veo_game.loss_contexts(events, plays, 1, labels={'Outcomes': {}})) == ["10' | #10 | pass -> wide"]
    assert list(veo_game.loss_contexts(events, plays, 1, labels=None)) == ["10' | #10 | pass -> wide"]


def test_flip_mirrors_both_ends_of_each_event():
    """Dar la vuelta al campo refleja el origen y el destino, y deja vacío el destino que falta."""
    frame = pd.DataFrame({'cx': [5.0, 10.0], 'cy': [4.0, 8.0], 'dx': [20.0, None], 'dy': [30.0, None], 'num': [8, 9]})
    out = veo_game.flip(frame)
    assert out.loc[0, ['cx', 'cy', 'dx', 'dy']].tolist() == [100, 64, 85, 38]
    assert out[['dx', 'dy']].isna().loc[1].all()
    assert out['num'].tolist() == [8, 9]
    assert frame.loc[0, 'cx'] == 5


def test_clip_keeps_the_events_inside_the_interval_edges_included():
    """El clip incluye los eventos justo en los bordes del intervalo y deja fuera los demás."""
    events = pd.DataFrame({'tsec': [94.9, 95.0, 100.0, 105.0, 105.1]})
    assert veo_game.clip(events, 100).tsec.tolist() == [95.0, 100.0, 105.0]
    assert veo_game.clip(events, 100, before=0, after=0.05).tsec.tolist() == [100.0]


def test_video_path_follows_the_name_of_the_events_file():
    """La ruta del vídeo es la del CSV de eventos con veo-video- y .mp4, con la jornada a dos cifras."""
    game = {'tournament': 'es', 'season': '2627', 'level': 5, 'group': 3, 'day': 5, 'code': 'CDL',
            'loc': 'away', 'rival_code': 'BEZ'}
    assert veo_game.video_path(game) == 'veo/es-2627/CDL/veo-video-es-2627-5-3-05-cdl-a-bez.mp4'
    assert veo_game.video_path({**game, 'day': 12, 'loc': 'home'}) == 'veo/es-2627/CDL/veo-video-es-2627-5-3-12-cdl-h-bez.mp4'


@pytest.mark.parametrize('loc', [None, '', float('nan')])
def test_video_path_without_loc_says_why(loc):
    """Sin localía en `teams_games` no se puede saber el nombre del vídeo, y el error lo dice."""
    game = {'tournament': 'es', 'season': '2627', 'level': 5, 'group': 3, 'day': 5, 'code': 'CDL', 'loc': loc,
            'rival_code': 'BEZ'}
    with pytest.raises(veo_game.VeoGameError) as error:
        veo_game.video_path(game)
    assert str(error.value) == 'El partido no tiene localía en teams_games: no se puede saber el nombre del vídeo'


def hand_plays(*rows: dict) -> pd.DataFrame:
    """Plays built by hand: each row gives `team_id`, `split`, `second_start`, `second_end` and, if wanted, other columns."""
    data = []
    for position, row in enumerate(rows, start=1):
        play = {column: None for column in PLAY_COLUMNS}
        play.update({'play_id': position, 'split': 0, 'play_type': 'positional'})
        play.update(row)
        if play['duration'] is None:
            play['duration'] = play['second_end'] - play['second_start']
        data.append(play)
    return pd.DataFrame(data, columns=PLAY_COLUMNS)


def test_possession_shares_the_time_of_the_plays_only():
    """La posesión reparte solo el tiempo de jugada (no el del balón parado) entre los equipos, en el partido o en una parte."""
    plays = hand_plays(
        {'team_id': 1, 'second_start': 0, 'second_end': 30},
        {'team_id': 2, 'second_start': 80, 'second_end': 90},
        {'team_id': 2, 'split': 1, 'second_start': 2700, 'second_end': 2720},
    )
    assert veo_game.possession(plays).to_dict() == {1: 0.5, 2: 0.5}
    assert veo_game.possession(plays, split=0).to_dict() == {1: 0.75, 2: 0.25}
    assert veo_game.possession(plays, split=1).to_dict() == {2: 1.0}
    assert veo_game.possession(plays.iloc[0:0]).empty


def test_the_possession_strip_clips_plays_to_each_window_and_marks_shots():
    """La franja recorta cada jugada a su tramo, un gol del dorsal 9 del rival da -9 en `goal` y '9' en el texto, y un tiro sin desenlace no sale."""
    plays = hand_plays(
        {'team_id': 1, 'second_start': 90, 'second_end': 150},
        {'team_id': 2, 'second_start': 150, 'second_end': 170},
    )
    events = pd.DataFrame([
        {'team_id': 1, 'split': 0, 'minute': 0, 'event_type': 'pass', 'num': 8, 'outcome': None},
        {'team_id': 2, 'split': 0, 'minute': 3, 'event_type': 'shot', 'num': 9, 'outcome': 'goal'},
        {'team_id': 1, 'split': 0, 'minute': 3, 'event_type': 'shot', 'num': 7, 'outcome': ''},
    ])
    values, annot = veo_game.possession_strip(plays, events, split=0, team_id=1, rival_id=2)

    assert values.index.tolist() == [0, 1, 2, 3]
    assert values.columns.tolist() == [1, 2, 'goal', 'saved', 'wide']
    team_col, rival_col = 1, 2
    # Window 0-1 (seconds 0-120): team 1 has 30 s; window 2-3 (120-240): team 1 30 s, team 2 20 s.
    assert values[team_col].tolist() == pytest.approx([1.0, 1.0, 0.6, 0.6])
    assert values[rival_col].tolist() == [0.0, 0.0, 0.0, 0.0]
    assert values.loc[3, 'goal'] == -9 and (values.loc[3, ['saved', 'wide']] == 0).all()
    assert annot.loc[3, 'goal'] == '9' and annot.loc[0, 'goal'] == '' and not annot.isin(['7']).any().any()
    assert annot[team_col].eq('').all()


def test_a_shot_attack_ends_at_its_shot():
    """Un ataque con tiro llega hasta el tiro: con dos tiros hay dos entradas y la primera se corta en el primero."""
    events, plays = plays_of(
        pass_by(1, num=8, tsec=10), {'team_id': 1, 'num': 9, 'event_type': 'shot', 'outcome': 'wide', 'tsec': 12},
        pass_by(1, num=8, tsec=14),
    )
    attacks = veo_game.shot_attacks(events, plays, 1)
    assert list(attacks) == ["0' | #9 | wide"]
    only = attacks["0' | #9 | wide"]
    assert only['events']['event_type'].tolist() == ['pass', 'shot']
    assert only['highlight'] == [False, True]

    events, plays = plays_of(
        pass_by(1, num=8, tsec=10), {'team_id': 1, 'num': 9, 'event_type': 'shot', 'outcome': 'saved', 'tsec': 12},
        {'team_id': 1, 'num': 10, 'event_type': 'shot', 'outcome': 'goal', 'tsec': 14},
    )
    attacks = veo_game.shot_attacks(events, plays, 1)
    assert list(attacks) == ["0' | #9 | saved", "0' | #10 | goal"]
    first, second = attacks.values()
    assert len(first['events']) == 2 and first['highlight'] == [False, True]
    assert len(second['events']) == 3 and second['highlight'] == [False, False, True]


def test_play_clip_adds_the_margin_and_never_goes_below_zero():
    """El clip de una jugada suma el margen por los dos lados y no baja de cero."""
    plays = hand_plays({'team_id': 1, 'second_start': 1, 'second_end': 9, 'tsec_start': 1.0, 'tsec_end': 9.0},
                       {'team_id': 1, 'second_start': 20, 'second_end': 30, 'tsec_start': 20.0, 'tsec_end': 30.0})
    assert veo_game.play_clip(plays, 1) == (0.0, 11.0)
    assert veo_game.play_clip(plays, 2, margin=5) == (15.0, 35.0)


def test_the_review_list_has_every_counter_and_a_fixed_sample():
    """La lista de revisión tiene todos los contraataques y una muestra fija de las demás, o todas si hay pocas."""
    rows = [{'team_id': 1, 'second_start': 10 * i, 'second_end': 10 * i + 5,
             'play_type': 'counter' if i in (3, 11) else 'positional', 'team': 'A', 'events': i} for i in range(30)]
    plays = hand_plays(*rows)
    first = veo_game.review_list(plays, n=5)
    again = veo_game.review_list(plays, n=5)
    assert first['play_id'].tolist() == again['play_id'].tolist()
    assert len(first) == 7 and {4, 12} <= set(first['play_id'])
    assert first['play_id'].is_monotonic_increasing
    assert first.columns.tolist() == ['play_id', 'team', 'play_type', 'restart', 'end', 'tsec_start', 'tsec_end',
                                      'events']
    assert len(veo_game.review_list(plays, n=100)) == 30
