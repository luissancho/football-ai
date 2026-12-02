"""Client for the public SportsPress REST API of the club website, and readers of a match sheet."""
import html
from typing import Any, Optional

import pandas as pd
import requests

BASE_URL = 'https://www.cdlaredo.com/wp-json/sportspress/v2/'
TIMEOUT_S = 30
USER_AGENT = 'Mozilla/5.0 (compatible; football-ai)'

WP_PLAYER_COLUMNS = ['split', 'wp_team_id', 'team_name', 'wp_id', 'num', 'name', 'started', 'played', 'minutes',
                     'goals', 'cards_yellow', 'cards_red']


class WordPressError(RuntimeError):
    """The club website could not be read, or its match sheet cannot be used."""


def fetch(resource: str, **params: Any) -> Any:
    """
    Get one resource of the API and return its JSON.

    Parameters
    ----------
    resource : str
        Path under `BASE_URL`, such as `events`.
    **params : Any
        Query string parameters.

    Returns
    -------
    Any
        The decoded JSON.
    """
    try:
        response = requests.get(BASE_URL + resource, params=params, headers={'User-Agent': USER_AGENT},
                                timeout=TIMEOUT_S)
    except requests.RequestException as error:
        raise WordPressError(f'No se puede leer {resource} de la web del club: {error}') from error
    if response.status_code != 200:
        raise WordPressError(f'La web del club respondió {response.status_code} a {resource}')
    try:
        return response.json()
    except ValueError as error:
        raise WordPressError(f'No se puede leer {resource} de la web del club: {error}') from error


def find_events(date: pd.Timestamp) -> list[dict]:
    """
    List the events scheduled on one day.

    Parameters
    ----------
    date : pd.Timestamp
        The day to look for.

    Returns
    -------
    list[dict]
        The events of that day, from 00:00 to 00:00 of the next one.
    """
    day = pd.Timestamp(date).normalize()
    return fetch('events', after=day.strftime('%Y-%m-%dT%H:%M:%S'),
                 before=(day + pd.Timedelta(days=1)).strftime('%Y-%m-%dT%H:%M:%S'), per_page=50)


def event_title(event: dict) -> Optional[str]:
    """
    Give the title of an event of the `events` list as plain text.

    Parameters
    ----------
    event : dict
        One event, as returned by `find_events`; its `title` is `{'rendered': <html text>}` or a text.

    Returns
    -------
    Optional[str]
        The title with its HTML entities decoded, or None if the event has none.
    """
    title = event.get('title')
    if isinstance(title, dict):
        title = title.get('rendered')
    title = html.unescape(str(title or '')).strip()

    return title or None


def read_timeline(event_id: int) -> dict:
    """
    Read the match sheet of an event.

    Parameters
    ----------
    event_id : int
        Wordpress id of the event.

    Returns
    -------
    dict
        The timeline.
    """
    return fetch(f'event/{event_id}/timeline')


def timeline_teams(timeline: dict) -> list[dict]:
    """
    List the teams of a match sheet in the order of the web (home first).

    Parameters
    ----------
    timeline : dict
        A match sheet.

    Returns
    -------
    list[dict]
        One `{'split', 'wp_team_id', 'name', 'code', 'goals'}` per team. `goals` is None when the team's `result`
        is empty, as it is before the result is published, so that a sheet without a result never reads as 0-0.
    """
    return [
        {
            'split': split,
            'wp_team_id': int(team_id),
            'name': team['name'],
            'code': team['code'],
            'goals': _to_int(team.get('result')) if str(team.get('result') or '').strip() else None,
        }
        for split, (team_id, team) in enumerate(timeline['teams'].items())
    ]


def _to_int(value: Any) -> int:
    """
    Read an integer from the start of a text, 0 if there is none.

    Parameters
    ----------
    value : Any
        Text such as `2 (12', 80')`, or empty.

    Returns
    -------
    int
        The leading integer, or 0.
    """
    words = str(value or '').split()
    return int(words[0]) if words and words[0].isdigit() else 0


def parse_players(timeline: dict) -> pd.DataFrame:
    """
    Turn the `performance` of a match sheet into one row per player.

    Parameters
    ----------
    timeline : dict
        A match sheet.

    Returns
    -------
    pd.DataFrame
        Columns `WP_PLAYER_COLUMNS`, sorted by `split` and `num`.
    """
    rows = []
    for team in timeline_teams(timeline):
        numbers = set()
        for wp_id, entry in timeline['performance'].get(str(team['wp_team_id']), {}).items():
            if wp_id == '0':
                continue
            number = str(entry.get('number') or '').strip()
            if not number.isdigit():
                raise WordPressError(f"El jugador {entry.get('name')} del {team['name']} no tiene dorsal en la web")
            if number in numbers:
                raise WordPressError(f"El dorsal {number} está repetido en el {team['name']} en la web")
            numbers.add(number)
            minutes = _to_int(entry.get('min'))
            rows.append({
                'split': team['split'],
                'wp_team_id': team['wp_team_id'],
                'team_name': team['name'],
                'wp_id': int(wp_id),
                'num': int(number),
                'name': entry.get('name'),
                'started': int(entry.get('status') == 'lineup'),
                'played': int(minutes > 0),
                'minutes': minutes,
                'goals': _to_int(entry.get('goals')),
                'cards_yellow': _to_int(entry.get('yellowcards')),
                'cards_red': _to_int(entry.get('redcards')),
            })
    players = pd.DataFrame(rows, columns=WP_PLAYER_COLUMNS)
    return players.sort_values(['split', 'num']).reset_index(drop=True)
