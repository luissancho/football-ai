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
    return pd.DataFrame({'team_id': [1, 2], 'num': [8, 8], 'player_id': [5, 8], 'player': ['Primo', 'Rival'],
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
    players = pd.DataFrame({'team_id': [1, 2], 'num': [9, 9], 'player_id': [5, 8], 'player': ['Primo', 'Rival'],
                            'started': [1, 0], 'minutes': [89, 30]})
    out = veo_game.attach_players(events, players)
    assert out[['team_id', 'player', 'started', 'minutes']].values.tolist() == [[1, 'Primo', 1, 89], [2, 'Rival', 0, 30]]


def test_attach_players_leaves_unknown_numbers_empty_and_counts_them():
    """Un dorsal de Veo que no está en `games_players` queda sin jugador y aparece en el recuento."""
    events = make_events({'team_id': 1, 'num': 9}, {'team_id': 1, 'num': 99}, {'team_id': 1, 'num': 99})
    players = pd.DataFrame({'team_id': [1], 'num': [9], 'player_id': [5], 'player': ['Primo'], 'started': [1], 'minutes': [89]})
    out = veo_game.attach_players(events, players)
    assert pd.isna(out.loc[out.num == 99, 'player']).all()
    assert veo_game.unknown_numbers(events, players).values.tolist() == [[1, 99, 2]]


def test_attach_players_replaces_columns_keeps_rows_and_ignores_duplicate_numbers():
    """Las columnas de jugador se sustituyen, las filas no se multiplican ni se reordenan y un dorsal repetido no duplica eventos."""
    events = make_events({'team_id': 1, 'num': 8}, {'team_id': 2, 'num': 8})
    events['player'] = 'viejo'
    players = pd.concat([make_players(), make_players().iloc[[0]].assign(player='Copia')], ignore_index=True)
    out = veo_game.attach_players(events, players)
    assert len(out) == len(events)
    assert out['event_id'].tolist() == events['event_id'].tolist()
    assert out['player'].tolist() == ['Primo', 'Rival']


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
    assert 'Primo' in loaded.events['player'].tolist() and 'Primo' in loaded.actions['player'].tolist()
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
