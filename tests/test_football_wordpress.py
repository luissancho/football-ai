import copy

import pandas as pd
import pytest
import requests

from mtpy.lib import wordpress
from tests import wp_samples


def test_players_of_both_teams_come_out_with_their_side_and_numbers():
    """Cada jugador sale con su lado (0 local, 1 visitante), dorsal, titularidad, minutos y goles."""
    players = wordpress.parse_players(wp_samples.GAME_TIMELINE)
    assert players.columns.tolist() == wordpress.WP_PLAYER_COLUMNS
    assert players.groupby('split').size().to_dict() == {0: 2, 1: 5}
    sub = players[(players.split == 1) & (players.num == 20)].iloc[0]
    assert (sub.wp_id, sub.started, sub.played, sub.minutes, sub.team_name) == (40220, 0, 1, 27, 'CD Laredo')
    bench = players[(players.split == 1) & (players.num == 24)].iloc[0]
    assert (bench.started, bench.played, bench.minutes) == (0, 0, 0)
    assert players[players.goals > 0][['split', 'num', 'goals']].values.tolist() == [[0, 10, 1], [1, 6, 1], [1, 9, 1]]


def test_teams_come_in_the_order_of_the_web_with_their_goals():
    """El local va primero, con su código y sus goles."""
    teams = wordpress.timeline_teams(wp_samples.GAME_TIMELINE)
    assert [(t['split'], t['name'], t['code'], t['goals']) for t in teams] == [(0, 'CD Bezana', 'BEZ', 1), (1, 'CD Laredo', 'CDL', 2)]


def test_a_sheet_without_a_result_has_no_goals_rather_than_zero():
    """Un equipo cuyo `result` está vacío en la web no tiene goles (None), no un 0-0."""
    sheet = copy.deepcopy(wp_samples.GAME_TIMELINE)
    for team in sheet['teams'].values():
        team['result'] = ''
    assert [team['goals'] for team in wordpress.timeline_teams(sheet)] == [None, None]
    sheet['teams'][next(iter(sheet['teams']))]['result'] = '0'
    assert [team['goals'] for team in wordpress.timeline_teams(sheet)] == [0, None]


@pytest.mark.parametrize('text, goals', [('', 0), ("1 (48')", 1), ("2 (12', 80')", 2)])
def test_goals_are_read_from_the_text_of_the_web(text, goals):
    """El número de goles es el entero con que empieza el texto de la web."""
    timeline = wp_samples.timeline(home=('CD Bezana', 'BEZ', 1, [(10, wp_samples.player(10, 'A', goals=text))]),
                                   away=('CD Laredo', 'CDL', 2, [(20, wp_samples.player(9, 'B'))]))
    assert wordpress.parse_players(timeline).goals.tolist() == [goals, 0]


@pytest.mark.parametrize('number, word', [('', 'no tiene dorsal'), ('9', 'repetido')])
def test_a_player_without_number_or_with_a_repeated_one_is_an_error(number, word):
    """Sin dorsal o con un dorsal repetido en su equipo, la ficha no se puede cargar."""
    timeline = wp_samples.timeline(away=('CD Laredo', 'CDL', 2, [(20, wp_samples.player(9, 'B')),
                                                                  (21, wp_samples.player(number, 'C'))]))
    with pytest.raises(wordpress.WordPressError, match=word):
        wordpress.parse_players(timeline)


def test_fetch_turns_network_errors_and_bad_status_into_wordpress_errors(monkeypatch):
    """Una web caída, lenta o que responde con error da un `WordPressError` en español."""
    calls = []

    def fail(url, **kwargs):
        calls.append(kwargs)
        raise requests.Timeout('tarda demasiado')

    monkeypatch.setattr(wordpress.requests, 'get', fail)
    with pytest.raises(wordpress.WordPressError, match='No se puede leer event/1/timeline'):
        wordpress.read_timeline(1)
    assert calls[0]['timeout'] == wordpress.TIMEOUT_S

    monkeypatch.setattr(wordpress.requests, 'get', lambda url, **kwargs: type('R', (), {'status_code': 404})())
    with pytest.raises(wordpress.WordPressError, match='respondió 404'):
        wordpress.find_events(pd.Timestamp('2026-11-21'))


def test_events_of_a_day_are_asked_for_that_day_only(monkeypatch):
    """La búsqueda pide los partidos desde las 0 h de ese día hasta las 0 h del siguiente."""
    seen = {}

    class Response:
        status_code = 200

        def json(self):
            return []

    def get(url, params=None, **kwargs):
        seen.update(url=url, params=params)
        return Response()

    monkeypatch.setattr(wordpress.requests, 'get', get)
    assert wordpress.find_events(pd.Timestamp('2026-11-21')) == []
    assert seen['url'] == wordpress.BASE_URL + 'events'
    assert (seen['params']['after'], seen['params']['before']) == ('2026-11-21T00:00:00', '2026-11-22T00:00:00')
