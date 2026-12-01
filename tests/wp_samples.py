"""Synthetic match sheets with the shape of the club website's SportsPress API (`event/<id>/timeline`)."""
from typing import Any


def player(number: Any, name: str, status: str = 'lineup', minutes: Any = 93, goals: str = '',
           yellow: str = '', red: str = '', sub: str = '0', owngoals: str = '') -> dict:
    """
    Build one entry of `performance`, with every value as text like the API.

    Parameters
    ----------
    number : Any
        Shirt number ('' for none).
    name : str
        Player name.
    status : str
        'lineup' or 'sub'.
    minutes : Any
        Minutes played ('' for none).
    goals : str
        Goals text, such as "2 (12', 80')".
    yellow : str
        Yellow cards text.
    red : str
        Red cards text.
    sub : str
        Wordpress id of the player replaced, '0' for none.
    owngoals : str
        Own goals text.

    Returns
    -------
    dict
        The performance entry.
    """
    return {
        'number': str(number),
        'goals': goals,
        'assists': '',
        'yellowcards': yellow,
        'redcards': red,
        'owngoals': owngoals,
        'min': str(minutes),
        'status': status,
        'sub': sub,
        'name': name,
    }


def _goals_of(entry: dict) -> int:
    """
    Read the number of goals of a performance entry.

    Parameters
    ----------
    entry : dict
        A performance entry.

    Returns
    -------
    int
        The integer at the start of the goals text, 0 if empty.
    """
    text = entry['goals'].strip()
    return int(text.split()[0]) if text else 0


def timeline(home: tuple = ('CD Bezana', 'BEZ', 21781, []), away: tuple = ('CD Laredo', 'CDL', 17007, []),
             date: str = '2026-11-21 17:00:00') -> dict:
    """
    Build a match sheet with the shape of `event/<id>/timeline`.

    Parameters
    ----------
    home : tuple
        `(name, code, id, [(wp_id, entry), ...])` of the home side.
    away : tuple
        Same for the away side.
    date : str
        Kick-off date and time.

    Returns
    -------
    dict
        The timeline, with `result` as the sum of the goals of each side.
    """
    teams = {}
    performance = {}
    for name, code, team_id, players in (home, away):
        teams[str(team_id)] = {
            'id': str(team_id),
            'logo': '',
            'name': name,
            'code': code,
            'result': str(sum(_goals_of(entry) for _, entry in players)),
        }
        performance[str(team_id)] = {
            '0': {'goals': '', 'assists': '', 'yellowcards': '', 'redcards': '', 'owngoals': '', 'min': '',
                  'name': 'Total'},
            **{str(wp_id): entry for wp_id, entry in players},
        }
    return {
        'teams': teams,
        'date': date,
        'league': 'Tercera RFEF',
        'season': '2026-27',
        'day': 'Jornada 12',
        'minutes': '93',
        'performance': performance,
        'events': [],
    }


GAME_TIMELINE = timeline(
    home=('CD Bezana', 'BEZ', 21781, [
        (20071, player(1, 'Rumenov')),
        (23665, player(10, 'Fresno', goals="1 (15')")),
    ]),
    away=('CD Laredo', 'CDL', 17007, [
        (23823, player(13, 'Arturo')),
        (19185, player(9, 'Primo', goals="1 (47')")),
        (17342, player(6, 'Sanmi', minutes=66, goals="1 (48')")),
        (21985, player(20, 'David', status='sub', minutes=27, sub='17342')),
        (26881, player(24, 'Gael', status='sub', minutes='')),
    ]),
)

GAME_TIMELINE_NAMES = {
    20071: 'Rumenov',
    23665: 'Fresno',
    23823: 'Arturo',
    19185: 'Primo',
    17342: 'Sanmi',
    21985: 'David',
    26881: 'Gael',
}
