"""Tests of `mtpy.lib.veo_game`: loading one Veo game and joining its events with the players."""
import pandas as pd
import pytest

from mtpy.lib import veo, veo_game
from mtpy.models import football as models
from tests.veo_samples import GAME, make_actions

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
    actions = make_actions({'num': 8}, {'num': 77, 'team_id': 2})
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
    actions = make_actions({'num': 8})
    stub_database(monkeypatch, pd.DataFrame(columns=PLAYER_COLUMNS), actions, veo.build_events(actions),
                  pd.DataFrame(), {})

    loaded = veo_game.load_game('es-2627-5-3', 12, 'LAR')

    no_players = 'El partido no tiene jugadores en games_players: ejecuta wp_games_players; se sigue solo con dorsales'
    no_labels = 'veo_models está vacía: las etiquetas son los nombres internos'
    assert loaded.warnings == [no_players, no_labels]
    assert no_players in capsys.readouterr().out
    assert loaded.events['player'].isna().all() and loaded.events['num'].notna().all()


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


def test_losses_recoveries_and_shots_pick_their_events_by_team():
    """Pérdidas, recuperaciones y tiros son los eventos de ese equipo con ese desenlace o tipo."""
    events = make_frame([
        {'event_type': 'pass', 'outcome': 'loss', 'team_id': 1},
        {'event_type': 'duel', 'outcome': 'recovery', 'team_id': 1},
        {'event_type': 'shot', 'outcome': 'goal', 'team_id': 1},
        {'event_type': 'shot', 'outcome': 'wide', 'team_id': 2},
        {'event_type': 'pass', 'outcome': 'loss', 'team_id': 2},
    ])
    assert veo_game.losses(events, 1).index.tolist() == [0]
    assert veo_game.recoveries(events, 1).index.tolist() == [1]
    assert veo_game.shots(events, 1).index.tolist() == [2]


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
