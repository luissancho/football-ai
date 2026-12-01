import json
import os

import pandas as pd
import pytest

from mtpy.lib import veo, veo_game, wordpress
from tests.veo_samples import GAME, TEAM_NAMES

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
VEO_PATHS = [
    os.path.join(ROOT, 'files', 'veo', 'es-2627', 'CDL', 'veo-events-es-2627-5-3-12-cdl-a-bez.csv'),
    os.path.join(ROOT, 'files', 'events', 'veo-L12-bezana-laredo-2026-11-21.csv'),
]
EVENT_PATH = os.path.join(ROOT, 'files', 'wordpress', 'event-26903.json')
TIMELINE_PATH = os.path.join(ROOT, 'files', 'wordpress', 'event-26903-timeline.json')
# Veo team ids of tests/veo_samples.py (1 Laredo, 2 Bezana) by side of the website (0 home, 1 away).
VEO_TEAM_BY_SPLIT = {0: 2, 1: 1}


@pytest.fixture(scope='module')
def web() -> dict:
    """Evento y ficha de la web del Bezana-Laredo real, o el test se salta si falta alguno en `files/wordpress/`."""
    for path in (EVENT_PATH, TIMELINE_PATH):
        if not os.path.exists(path):
            pytest.skip('La respuesta de la web del partido no está en files/wordpress/')
    with open(EVENT_PATH, encoding='utf-8') as event_file, open(TIMELINE_PATH, encoding='utf-8') as timeline_file:
        return {'event': json.load(event_file), 'timeline': json.load(timeline_file)}


@pytest.fixture(scope='module')
def match() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Acciones y eventos de Veo del Bezana-Laredo real, o el test se salta si el CSV no está en `files/`."""
    path = next((p for p in VEO_PATHS if os.path.exists(p)), None)
    if path is None:
        pytest.skip('El CSV de Veo del partido no está en files/')
    source, _ = veo.parse_source(pd.read_csv(path, encoding='utf-8-sig'))
    actions = veo.build_actions(source, GAME, TEAM_NAMES)
    return actions, veo.build_events(actions)


def test_the_real_sheet_has_16_bezana_and_20_laredo_players_with_11_starters_each(web):
    """La ficha real da 16 jugadores del Bezana (local) y 20 del Laredo (visitante), con 11 titulares cada uno."""
    players = wordpress.parse_players(web['timeline'])
    sides = players.groupby('split').agg(team=('team_name', 'first'), size=('wp_id', 'size'),
                                         started=('started', 'sum'))
    assert sides.to_dict('index') == {
        0: {'team': 'CD Bezana', 'size': 16, 'started': 11},
        1: {'team': 'CD Laredo', 'size': 20, 'started': 11},
    }


def test_the_real_sheet_gives_1_3_by_team_and_by_scorers(web):
    """El marcador de la ficha es Bezana 1 - Laredo 3, y los goles de los jugadores suman lo mismo."""
    teams = wordpress.timeline_teams(web['timeline'])
    assert [(team['split'], team['name'], team['goals']) for team in teams] == [(0, 'CD Bezana', 1), (1, 'CD Laredo', 3)]
    players = wordpress.parse_players(web['timeline'])
    assert players.groupby('split').goals.sum().to_dict() == {0: 1, 1: 3}


def test_the_real_event_lists_the_teams_in_the_order_of_the_sheet(web):
    """El evento 26903 nombra a los dos equipos en el mismo orden que la ficha (local primero) y con su marcador."""
    teams = wordpress.timeline_teams(web['timeline'])
    event = web['event']
    assert event['id'] == 26903
    assert [int(team_id) for team_id in event['teams']] == [team['wp_team_id'] for team in teams]
    assert [int(goals) for goals in event['main_results']] == [team['goals'] for team in teams]


def test_every_veo_shirt_number_of_the_real_match_has_a_player_on_the_web(web, match):
    """Cada dorsal de las acciones y eventos de Veo del partido real tiene jugador en la ficha de la web."""
    players = wordpress.parse_players(web['timeline'])
    players['team_id'] = players['split'].map(VEO_TEAM_BY_SPLIT)
    actions, events = match
    assert veo_game.unknown_numbers(actions, players).empty
    assert veo_game.unknown_numbers(events, players).empty
    assert set(events['team_id'].dropna().astype(int)) == {1, 2}
