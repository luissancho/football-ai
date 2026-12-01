"""Reference data: read the versioned teams sheet and calendars and work out what is missing in the database.

Nothing here opens a database connection: the current content of the tables is handed in as DataFrames.
"""
import os
import re
from typing import Any, Optional

import pandas as pd

from mtpy.core.io import FileSystem
from mtpy.models import football as models

SHEET_COLUMNS = ['tournament', 'season', 'level', 'group', 'name', 'code', 'bs_ref']
CALENDAR_COLUMNS = ['tournament', 'season', 'level', 'group', 'team', 'day', 'date', 'loc', 'rival',
                    'score_team', 'score_rival']
CALENDAR_FILE_COLUMNS = ['day', 'date', 'loc', 'rival', 'score_team', 'score_rival']
TAB_PATTERN = re.compile(r'^([0-9])-([0-9])$')
CODE_PATTERN = re.compile(r'^[A-Z]{3}$')


class ReferenceFileError(ValueError):
    """A reference file does not follow the expected format."""


def split_key(key: str) -> tuple[str, int]:
    """
    Split a reference key into tournament and season.

    Parameters
    ----------
    key : str
        Key such as ``es-2627``.

    Returns
    -------
    tuple[str, int]
        The tournament and the season.
    """
    match = re.match(r'^([a-z]+)-([0-9]{4})$', key)
    if match is None:
        raise ReferenceFileError(f'La clave "{key}" no tiene el formato <torneo>-<temporada>')

    return match.group(1), int(match.group(2))


def read_competitions_teams(fs: FileSystem, key: str) -> pd.DataFrame:
    """
    Read the teams-per-competition spreadsheet of a tournament and season.

    Parameters
    ----------
    fs : FileSystem
        File system holding the ``reference/`` folder.
    key : str
        Key such as ``es-2627``.

    Returns
    -------
    pd.DataFrame
        One row per team and tab, with ``tournament``, ``season``, ``level``, ``group``, ``name``, ``code``
        and ``bs_ref``.
    """
    tournament, season = split_key(key)
    name = f'reference/competitions-teams-{key}.xlsx'
    if not fs.exists(name):
        raise ReferenceFileError(f'Falta la hoja de equipos {name}')

    rows: list[dict[str, Any]] = []
    excel = pd.ExcelFile(fs.get_path(name))
    for tab in excel.sheet_names:
        match = TAB_PATTERN.match(str(tab))
        if match is None:
            raise ReferenceFileError(f'La pestaña "{tab}" de {name} debe llamarse <nivel>-<grupo>, por ejemplo 5-3')
        frame = excel.parse(tab, dtype=str).dropna(how='all')
        missing = [column for column in ('name', 'code') if column not in frame.columns]
        if missing:
            raise ReferenceFileError(f'A la pestaña "{tab}" de {name} le falta la columna {", ".join(missing)}')

        seen_names: set[str] = set()
        seen_codes: set[str] = set()
        for record in frame.to_dict('records'):
            team = clean(record.get('name'))
            code = clean(record.get('code'))
            if not team:
                raise ReferenceFileError(f'La pestaña "{tab}" de {name} tiene una fila sin name')
            if not CODE_PATTERN.match(code):
                raise ReferenceFileError(
                    f'El código "{code}" de {team} en la pestaña "{tab}" de {name} no son tres letras mayúsculas')
            if team in seen_names:
                raise ReferenceFileError(f'El equipo {team} está repetido en la pestaña "{tab}" de {name}')
            if code in seen_codes:
                raise ReferenceFileError(f'El código {code} está repetido en la pestaña "{tab}" de {name}')
            seen_names.add(team)
            seen_codes.add(code)
            rows.append({
                'tournament': tournament, 'season': season, 'level': int(match.group(1)),
                'group': int(match.group(2)), 'name': team, 'code': code,
                'bs_ref': clean(record.get('bs_ref')) or None
            })

    return pd.DataFrame(rows, columns=SHEET_COLUMNS)


def read_teams_games(fs: FileSystem, key: str) -> pd.DataFrame:
    """
    Read every team calendar of a tournament and season.

    Parameters
    ----------
    fs : FileSystem
        File system holding the ``reference/`` folder.
    key : str
        Key such as ``es-2627``.

    Returns
    -------
    pd.DataFrame
        One row per game, with ``tournament``, ``season``, ``level``, ``group``, ``team``, ``day``, ``date``,
        ``loc``, ``rival``, ``score_team`` and ``score_rival``. Empty if there are no calendar files.
    """
    tournament, season = split_key(key)
    pattern = re.compile(rf'^teams-games-{re.escape(key)}-([0-9])-([0-9])-([A-Za-z]{{3}})\.csv$')
    frames: list[pd.DataFrame] = []
    for path in fs.glob(f'reference/teams-games-{key}-*.csv'):
        file_name = os.path.basename(path)
        match = pattern.match(file_name)
        if match is None:
            raise ReferenceFileError(
                f'El calendario {file_name} no se llama teams-games-{key}-<nivel>-<grupo>-<equipo>.csv')
        frame = pd.read_csv(fs.get_path(path), dtype=str, keep_default_na=False)
        missing = [column for column in CALENDAR_FILE_COLUMNS if column not in frame.columns]
        if missing:
            raise ReferenceFileError(f'Al calendario {file_name} le falta la columna {", ".join(missing)}')
        frames.append(parse_calendar(frame, file_name, tournament, season, int(match.group(1)),
                                     int(match.group(2)), match.group(3).upper()))

    if not frames:
        return pd.DataFrame(columns=CALENDAR_COLUMNS)

    return pd.concat(frames, ignore_index=True)


def parse_calendar(frame: pd.DataFrame, file_name: str, tournament: str, season: int, level: int,
                   group: int, team: str) -> pd.DataFrame:
    """
    Validate and type the rows of one calendar file.

    Parameters
    ----------
    frame : pd.DataFrame
        The file content, every column as text.
    file_name : str
        Name of the file, for the error messages.
    tournament : str
        Tournament of the file.
    season : int
        Season of the file.
    level : int
        Level of the file.
    group : int
        Group of the file.
    team : str
        Upper case code of the team the calendar belongs to.

    Returns
    -------
    pd.DataFrame
        The rows with the columns of ``CALENDAR_COLUMNS``.
    """
    rows: list[dict[str, Any]] = []
    days: set[int] = set()
    for record in frame.to_dict('records'):
        if not any(clean(value) for value in record.values()):
            continue
        text = clean(record['day'])
        if not re.match(r'^[0-9]+$', text):
            raise ReferenceFileError(f'La jornada "{text}" de {file_name} no es un número entero')
        day = int(text)
        if day in days:
            raise ReferenceFileError(f'La jornada {day} está repetida en {file_name}')
        days.add(day)

        loc = clean(record['loc'])
        if loc not in ('home', 'away'):
            raise ReferenceFileError(f'El valor "{loc}" de loc en la jornada {day} de {file_name} no es home ni away')

        date_text = clean(record['date'])
        try:
            date = pd.Timestamp(date_text) if date_text else pd.NaT
        except ValueError:
            raise ReferenceFileError(f'La fecha "{date_text}" de la jornada {day} de {file_name} no es válida')

        scores = [clean(record['score_team']), clean(record['score_rival'])]
        if bool(scores[0]) != bool(scores[1]):
            raise ReferenceFileError(f'La jornada {day} de {file_name} tiene solo la mitad del marcador')
        if scores[0] and not all(re.match(r'^[0-9]+$', score) for score in scores):
            raise ReferenceFileError(f'El marcador de la jornada {day} de {file_name} no son dos números enteros')

        rows.append({
            'tournament': tournament, 'season': season, 'level': level, 'group': group, 'team': team,
            'day': day, 'date': date, 'loc': loc, 'rival': clean(record['rival']),
            'score_team': int(scores[0]) if scores[0] else None,
            'score_rival': int(scores[1]) if scores[1] else None
        })

    result = pd.DataFrame(rows, columns=CALENDAR_COLUMNS)
    result['score_team'] = result['score_team'].astype('Int64')
    result['score_rival'] = result['score_rival'].astype('Int64')

    return result


def clean(value: Any) -> str:
    """
    Turn a cell into trimmed text.

    Parameters
    ----------
    value : Any
        The cell value, possibly missing.

    Returns
    -------
    str
        The trimmed text, empty if the value is missing.
    """
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return ''

    return str(value).strip()


def missing_value(value: Any) -> Optional[Any]:
    """
    Normalise a missing value (None, NaN, NaT) to None so that two missing values compare equal.

    Parameters
    ----------
    value : Any
        The value to normalise.

    Returns
    -------
    Optional[Any]
        None if the value is missing, the value otherwise.
    """
    return None if value is None or pd.isna(value) else value


def next_id(frame: pd.DataFrame) -> int:
    """
    Give the first free identifier of a table.

    Parameters
    ----------
    frame : pd.DataFrame
        The table content, with an ``id`` column.

    Returns
    -------
    int
        ``max(id) + 1``, or 1 if the table is empty.
    """
    if frame.empty:
        return 1

    return int(pd.to_numeric(frame['id']).max()) + 1


def game_result(score_team: Optional[int], score_rival: Optional[int]) -> Optional[str]:
    """
    Deduce the result of a game from its score.

    Parameters
    ----------
    score_team : Optional[int]
        Goals of the team, None if not played.
    score_rival : Optional[int]
        Goals of the rival, None if not played.

    Returns
    -------
    Optional[str]
        ``won``, ``lost`` or ``tied``; None without a score.
    """
    if score_team is None or score_rival is None:
        return None
    if score_team > score_rival:
        return 'won'

    return 'lost' if score_team < score_rival else 'tied'


def build_plan(sheet: pd.DataFrame, calendar: pd.DataFrame, competitions: pd.DataFrame, teams: pd.DataFrame,
               links: pd.DataFrame, games: pd.DataFrame) -> dict[str, Any]:
    """
    Work out which rows are missing in the four reference tables.

    Parameters
    ----------
    sheet : pd.DataFrame
        The teams sheet, as read by ``read_competitions_teams``.
    calendar : pd.DataFrame
        The calendars, as read by ``read_teams_games``.
    competitions : pd.DataFrame
        Current content of ``competitions``.
    teams : pd.DataFrame
        Current content of ``teams``.
    links : pd.DataFrame
        Current content of ``competitions_teams``.
    games : pd.DataFrame
        Current content of ``teams_games``.

    Returns
    -------
    dict
        ``competitions``, ``teams``, ``competitions_teams`` and ``teams_games`` with the columns of their
        models and only the rows to write, plus ``warnings``, a list of texts.
    """
    warnings: list[str] = []

    # Competitions, by tournament, season, level and group.
    competition_ids: dict[tuple, int] = {}
    for record in competitions.to_dict('records'):
        lookup = [record[field] for field in ('tournament', 'season', 'level', 'group')]
        if any(missing_value(value) is None for value in lookup):
            continue
        competition_ids[(lookup[0], int(lookup[1]), int(lookup[2]), int(lookup[3]))] = int(record['id'])
    next_competition = next_id(competitions)
    new_competitions: list[dict[str, Any]] = []
    for row in sheet.itertuples():
        competition_key = (row.tournament, int(row.season), int(row.level), int(row.group))
        if competition_key not in competition_ids:
            competition_ids[competition_key] = next_competition
            new_competitions.append({'id': next_competition, 'tournament': row.tournament,
                                     'season': int(row.season), 'level': int(row.level),
                                     'group': int(row.group), 'instat_alias': None})
            next_competition += 1

    # Teams, by exact name; existing ones are never modified.
    existing_teams = {record['name']: record for record in teams.to_dict('records')
                      if missing_value(record['name']) is not None}
    team_ids: dict[str, int] = {name: int(record['id']) for name, record in existing_teams.items()}
    next_team = next_id(teams)
    new_teams: list[dict[str, Any]] = []
    for row in sheet.itertuples():
        if row.name in existing_teams:
            record = existing_teams[row.name]
            for label, field, sheet_value in (('código', 'code', row.code), ('bs_ref', 'bs_ref', row.bs_ref)):
                database_value = missing_value(record[field])
                if sheet_value is None or pd.isna(sheet_value) or sheet_value == database_value:
                    continue
                warning = (f'{row.name} tiene el {label} {database_value} en la base de datos y '
                           f'{sheet_value} en la hoja: no se modifica')
                if warning not in warnings:
                    warnings.append(warning)
        elif row.name not in team_ids:
            team_ids[row.name] = next_team
            new_teams.append({'id': next_team, 'name': row.name, 'code': row.code,
                              'bs_ref': None if pd.isna(row.bs_ref) else row.bs_ref, 'instat_alias': []})
            next_team += 1

    # Links between competitions and teams.
    existing_links = {(int(record['competition_id']), int(record['team_id'])) for record in links.to_dict('records')
                      if missing_value(record['competition_id']) is not None
                      and missing_value(record['team_id']) is not None}
    new_links: list[dict[str, Any]] = []
    for row in sheet.itertuples():
        link = (competition_ids[(row.tournament, int(row.season), int(row.level), int(row.group))],
                team_ids[row.name])
        if link not in existing_links:
            existing_links.add(link)
            new_links.append({'competition_id': link[0], 'team_id': link[1]})

    # Games, by competition, team and day.
    codes: dict[tuple, dict[str, str]] = {}
    for row in sheet.itertuples():
        codes.setdefault((row.tournament, int(row.season), int(row.level), int(row.group)), {})[row.code] = row.name
    existing_games = {(int(record['competition_id']), int(record['team_id']), int(record['day'])): record
                      for record in games.to_dict('records')
                      if all(missing_value(record[field]) is not None for field in ('competition_id', 'team_id', 'day'))}
    next_game = next_id(games)
    plan_games: list[dict[str, Any]] = []
    for row in calendar.itertuples():
        competition_key = (row.tournament, int(row.season), int(row.level), int(row.group))
        sheet_codes = codes.get(competition_key, {})
        for code in (row.team, row.rival):
            if code not in sheet_codes:
                raise ReferenceFileError(
                    f'El código {code} del calendario de {row.team} no está en la pestaña '
                    f'{row.level}-{row.group} de la hoja de equipos')
        competition_id = competition_ids[competition_key]
        team_id = team_ids[sheet_codes[row.team]]
        rival_id = team_ids[sheet_codes[row.rival]]
        score_team = missing_value(row.score_team)
        score_rival = missing_value(row.score_rival)
        score_team = None if score_team is None else int(score_team)
        score_rival = None if score_rival is None else int(score_rival)
        date = missing_value(row.date)
        new_game = {
            'competition_id': competition_id, 'team_id': team_id, 'day': int(row.day),
            'date': pd.NaT if date is None else pd.Timestamp(date), 'loc': row.loc,
            'team_rival_id': rival_id, 'result': game_result(score_team, score_rival),
            'score_team': score_team, 'score_rival': score_rival
        }
        existing = existing_games.get((competition_id, team_id, int(row.day)))
        if existing is None:
            new_game['id'] = next_game
            next_game += 1
        else:
            # A blank calendar cell never clears what is stored: keep the stored value in its place.
            for field in ('date', 'score_team', 'score_rival', 'result'):
                if missing_value(new_game[field]) is None:
                    new_game[field] = missing_value(existing[field])
                    if new_game[field] is None and field == 'date':
                        new_game[field] = pd.NaT
            changed = False
            for field in ('date', 'loc', 'team_rival_id', 'score_team', 'score_rival', 'result'):
                old, new = missing_value(existing[field]), missing_value(new_game[field])
                if field == 'date' and old is not None and new is not None:
                    old, new = pd.Timestamp(old), pd.Timestamp(new)
                elif field in ('team_rival_id', 'score_team', 'score_rival') and old is not None and new is not None:
                    old, new = int(old), int(new)
                if old != new:
                    changed = True
            if not changed:
                continue
            new_game['id'] = int(existing['id'])
        plan_games.append(new_game)

    return {
        'competitions': pd.DataFrame(new_competitions, columns=list(models.Competitions.meta)),
        'teams': pd.DataFrame(new_teams, columns=list(models.Teams.meta)),
        'competitions_teams': pd.DataFrame(new_links, columns=list(models.CompetitionsTeams.meta)),
        'teams_games': pd.DataFrame(plan_games, columns=list(models.TeamsGames.meta)),
        'warnings': warnings
    }


def describe_plan(plan: dict[str, Any]) -> list[str]:
    """
    Describe a plan in lines of text.

    Parameters
    ----------
    plan : dict
        The plan returned by ``build_plan``.

    Returns
    -------
    list[str]
        One line per table and one per warning, in Spanish.
    """
    competitions = [f'{r.tournament}-{r.season}-{r.level}-{r.group}' for r in plan['competitions'].itertuples()]
    new_teams = plan['teams']['name'].tolist()

    def line(label: str, count: int, names: list[str]) -> str:
        """Build one summary line, with the names in brackets when there are any."""
        return f'{label}: {count}' + (f' ({", ".join(names)})' if names else '')

    lines = [
        line('Competiciones nuevas', len(competitions), competitions),
        line('Equipos nuevos', len(new_teams), new_teams),
        f'Enlaces competición-equipo nuevos: {len(plan["competitions_teams"])}',
        f'Partidos nuevos o cambiados: {len(plan["teams_games"])}'
    ]

    return lines + [f'Aviso: {warning}' for warning in plan['warnings']]
