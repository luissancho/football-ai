"""Lineups from the club website: choose the match, pair its players with `players` and plan the writes.

Nothing here opens a database connection or reads the web: the current content of the tables and the match sheets
are handed in. A player of the club only gets a `wp_id`, or is added to `players`, through a row of
`data/reference/players-wp.csv`; a name match only ever produces a proposal for that file.
"""
import csv
import json
import re
import unicodedata
from typing import Any, Optional

import numpy as np
import pandas as pd

from mtpy.core.io import FileSystem
from mtpy.lib import reference, wordpress
from mtpy.models import football as models

PAIRS_FILE = 'reference/players-wp.csv'
PAIRS_COLUMNS = ['wp_id', 'player_id']
GAME_KEY_PATTERN = re.compile(r'^([a-z]+)-([0-9]{4})-([0-9]+)-([0-9]+)-([0-9]+)-([A-Za-z]{3})$')
PLAYERS_COLUMNS = list(models.Players.meta)
GAMES_PLAYERS_COLUMNS = [column for section in models.GamesPlayers.meta_sections.values() for column in section]
COMPARED_COLUMNS = ['player_id', 'player', 'team_id', 'team', 'played', 'started', 'minutes', 'cards_yellow',
                    'cards_red', 'goals']
WEB_COLUMNS = ['played', 'started', 'minutes', 'cards_yellow', 'cards_red', 'goals']
ALIAS_COLUMNS = ['instat_alias', 'catapult_alias']


class LineupError(ValueError):
    """The lineup of the website cannot be paired safely with the database."""


def parse_game_key(game: str) -> tuple[list, int, str]:
    """
    Split a game key into competition, round and team.

    Parameters
    ----------
    game : str
        Key `<tournament>-<season>-<level>-<group>-<day>-<team>`, such as `es-2627-5-3-12-cdl`.

    Returns
    -------
    tuple[list, int, str]
        `[tournament, season, level, group]`, the round and the team code as written.
    """
    match = GAME_KEY_PATTERN.match(str(game))
    if match is None:
        raise LineupError(
            f'El partido {game} no tiene la forma <torneo>-<temporada>-<nivel>-<grupo>-<jornada>-<equipo>')
    tournament, season, level, group, day, team = match.groups()

    return [tournament, int(season), int(level), int(group)], int(day), team


def read_pairs(fs: FileSystem) -> pd.DataFrame:
    """
    Read the confirmed pairs between website players and `players`.

    Text after `#` is a comment, so the lines proposed by the plan can be pasted as they are. Blank and
    comment-only lines are skipped, and an error names the line of the file where it is.

    Parameters
    ----------
    fs : FileSystem
        File system holding the `reference/` folder (`app.data`).

    Returns
    -------
    pd.DataFrame
        Columns `wp_id` (integer) and `player_id` (`Int64`, empty for a player to add). Empty if there is no file.
    """
    empty = pd.DataFrame({'wp_id': pd.Series(dtype='int64'), 'player_id': pd.Series(dtype='Int64')})
    if not fs.exists(PAIRS_FILE):
        return empty

    # Each line keeps its number in the file; text after # and lines left blank by that are dropped.
    text = fs.read_bytes(PAIRS_FILE).decode('utf-8-sig')
    lines = [(number, content.split('#', 1)[0]) for number, content in enumerate(text.splitlines(), start=1)]
    lines = [(number, content) for number, content in lines if content.strip()]
    header = [reference.clean(name) for name in next(csv.reader([lines[0][1]]))] if lines else []
    missing = [column for column in PAIRS_COLUMNS if column not in header]
    if missing:
        raise reference.ReferenceFileError(f'A {PAIRS_FILE} le falta la columna {", ".join(missing)}')
    positions = {column: header.index(column) for column in PAIRS_COLUMNS}

    wp_ids: list[int] = []
    player_ids: list[Optional[int]] = []
    for line, content in lines[1:]:
        values = next(csv.reader([content]))
        record = {column: values[position] if position < len(values) else ''
                  for column, position in positions.items()}
        wp_text, player_text = reference.clean(record['wp_id']), reference.clean(record['player_id'])
        if not wp_text and not player_text:
            continue
        if not wp_text:
            raise reference.ReferenceFileError(f'La fila {line} de {PAIRS_FILE} no tiene wp_id')
        if not wp_text.isdigit():
            raise reference.ReferenceFileError(f'El wp_id "{wp_text}" de {PAIRS_FILE} no es un número entero')
        if player_text and not player_text.isdigit():
            raise reference.ReferenceFileError(
                f'El player_id "{player_text}" del wp_id {wp_text} en {PAIRS_FILE} no es un número entero')
        if int(wp_text) in wp_ids:
            raise reference.ReferenceFileError(f'El wp_id {int(wp_text)} está repetido en {PAIRS_FILE}')
        wp_ids.append(int(wp_text))
        player_ids.append(int(player_text) if player_text else None)

    if not wp_ids:
        return empty

    return pd.DataFrame({'wp_id': pd.Series(wp_ids, dtype='int64'),
                         'player_id': pd.array(player_ids, dtype='Int64')})


def choose_event(timelines: dict[int, dict], team: str, rival: str,
                 titles: Optional[dict[int, str]] = None) -> int:
    """
    Choose, among the events of a day, the one played between two teams.

    Parameters
    ----------
    timelines : dict[int, dict]
        Match sheet of each event, by Wordpress id.
    team : str
        Exact name of one team.
    rival : str
        Exact name of the other team.
    titles : dict[int, str], optional
        Title of each event, by Wordpress id, shown with the candidates when there is no single match.

    Returns
    -------
    int
        The id of the only event whose two team names are exactly `team` and `rival`.

    Raises
    ------
    LineupError
        If no event, or more than one, matches; the message lists the candidates with their teams, title and
        kick-off time.
    """
    titles = titles or {}
    sides = {event_id: [side['name'] for side in wordpress.timeline_teams(timeline)]
             for event_id, timeline in timelines.items()}
    matches = [event_id for event_id, names in sides.items() if len(names) == 2 and set(names) == {team, rival}]
    if len(matches) == 1:
        return matches[0]

    candidates = []
    for event_id in (matches or sides):
        details = [text for text in (titles.get(event_id), reference.clean(timelines[event_id].get('date'))) if text]
        candidates.append(f'{event_id}: {" - ".join(sides[event_id])}'
                          + (f' ({", ".join(details)})' if details else ''))
    raise LineupError(f'No hay un único partido de la web entre {team} y {rival}'
                      + (f'. Candidatos: {"; ".join(candidates)}' if candidates else ''))


def normalize_name(text: str) -> str:
    """
    Normalise a name for comparison.

    Parameters
    ----------
    text : str
        A name, possibly missing.

    Returns
    -------
    str
        Lower case, without accents and with runs of spaces collapsed.
    """
    text = reference.clean(text)
    text = ''.join(char for char in unicodedata.normalize('NFKD', text) if not unicodedata.combining(char))

    return ' '.join(text.lower().split())


def _aliases(value: Any) -> list[str]:
    """
    List the aliases stored in an object column of `players`.

    Parameters
    ----------
    value : Any
        A list of names, its JSON text, a single name or a missing value.

    Returns
    -------
    list[str]
        The aliases.
    """
    if isinstance(value, (list, tuple, np.ndarray)):
        return [str(alias) for alias in value if reference.clean(alias)]
    text = reference.clean(value)
    if not text:
        return []
    if text.startswith('['):
        try:
            return [str(alias) for alias in json.loads(text) if reference.clean(alias)]
        except ValueError:
            pass

    return [text]


def _name_matches(web_name: str, players: dict[int, dict]) -> list[int]:
    """
    Find the players whose name, full name or an alias is a website name, ignoring case and accents.

    Parameters
    ----------
    web_name : str
        Name on the website.
    players : dict[int, dict]
        Rows of `players` by `id`.

    Returns
    -------
    list[int]
        The `id` of every matching player, in increasing order, whatever their `wp_id`.
    """
    target = normalize_name(web_name)
    if not target:
        return []
    matches = []
    for player_id in sorted(players):
        record = players[player_id]
        names = [record.get('name'), record.get('fullname')]
        for column in ALIAS_COLUMNS:
            names.extend(_aliases(record.get(column)))
        if any(normalize_name(name) == target for name in names):
            matches.append(player_id)

    return matches


def _same(stored: Any, planned: Any) -> bool:
    """
    Tell whether a stored value and a planned one are the same: two missing values are, and 80 equals 80.0.

    Parameters
    ----------
    stored : Any
        Value in the database.
    planned : Any
        Value from the website.

    Returns
    -------
    bool
        True if they are equal.
    """
    stored, planned = reference.missing_value(stored), reference.missing_value(planned)
    if stored is None or planned is None:
        return stored is None and planned is None
    numbers = (int, float, np.integer, np.floating)
    if isinstance(stored, numbers) and isinstance(planned, numbers):
        return float(stored) == float(planned)

    return stored == planned


def _check_pairs(used: dict[int, Optional[int]], players: dict[int, dict], owners: dict[int, int]) -> None:
    """
    Stop the plan if a row of the pairs file used in this game contradicts `players`.

    A row that adds a player (empty `player_id`) is never checked: once applied, its `wp_id` belongs to the new
    player and pairs him before the file is looked at, so the row stays in the file without effect.

    Parameters
    ----------
    used : dict[int, Optional[int]]
        `player_id` (None to add a player) of each `wp_id` of the file that plays this game.
    players : dict[int, dict]
        Rows of `players` by `id`.
    owners : dict[int, int]
        `id` of the player that holds each `wp_id` in `players`.
    """
    errors: list[str] = []
    seen: dict[int, int] = {}
    for wp_id, player_id in used.items():
        owner = owners.get(wp_id)
        if player_id is None:
            continue
        if player_id not in players:
            errors.append(f'El jugador {player_id} del wp_id {wp_id} en {PAIRS_FILE} no existe en players')
            continue
        current = reference.optional_int(players[player_id].get('wp_id'))
        if current is not None and current != wp_id:
            errors.append(f'El jugador {player_id} ({players[player_id]["name"]}) ya tiene el wp_id {current} y '
                          f'{PAIRS_FILE} le da el {wp_id}')
        if player_id in seen:
            errors.append(f'El jugador {player_id} está repetido en {PAIRS_FILE} (wp_id {seen[player_id]} y {wp_id})')
        seen[player_id] = wp_id
        if owner is not None and owner != player_id:
            errors.append(f'El wp_id {wp_id} es del jugador {owner} en players y {PAIRS_FILE} lo empareja con el '
                          f'{player_id}')
    if errors:
        raise LineupError('; '.join(errors))


def build_lineup_plan(game: dict, web: pd.DataFrame, teams: list[dict], players: pd.DataFrame,
                      pairs: pd.DataFrame, stored: pd.DataFrame) -> dict:
    """
    Work out what the lineup of the website writes in `players` and `games_players`.

    Parameters
    ----------
    game : dict
        The game, as returned by `utils.get_team_game`.
    web : pd.DataFrame
        Players of the website, as returned by `wordpress.parse_players`.
    teams : list[dict]
        Teams of the website, as returned by `wordpress.timeline_teams`.
    players : pd.DataFrame
        Current content of `players`.
    pairs : pd.DataFrame
        Confirmed pairs, as returned by `read_pairs`.
    stored : pd.DataFrame
        Current rows of `games_players` of this game.

    Returns
    -------
    dict
        `wp_ids` (`id`, `wp_id` to update), `new_players` (columns of `Players`), `games_players` (columns of
        `GamesPlayers`, new and changed rows), `extra` (`split`, `num` of stored rows no longer on the website),
        `paired` (`wp_id`, `web_name`, `player_id`, `player` of each pair of the file to write), `added`
        (`wp_id`, `name`, `team`, `origin` of each new player, `origin` being `del fichero` or `rival`), `known`
        (players paired by `wp_id`), `unpaired` (players of the team left without `player_id`), `proposals`
        (lines for the pairs file), `changes`, `warnings`, `result` (goals of the team and of the rival on the
        website, None while the website has no result) and `teams` (`(name, goals)` of each side, home first).

    Raises
    ------
    LineupError
        If the teams of the website are not those of the game, the team is on the other side of the website
        than `loc` of `teams_games` says, a `wp_id` is held by several players or a row of the pairs file used in
        this game contradicts `players`.
    """
    # Side of each team: one must be the team of the game and the other its rival.
    names = [side['name'] for side in teams]
    if len(teams) != 2 or sorted(names) != sorted([game['team'], game['rival']]) or game['team'] == game['rival']:
        raise LineupError(f'Los equipos de la web ({" - ".join(names)}) no son {game["team"]} y {game["rival"]}')
    sides: dict[int, dict] = {}
    for side in teams:
        own = side['name'] == game['team']
        sides[int(side['split'])] = {
            'own': own,
            'team_id': int(game['team_id'] if own else game['rival_id']),
            'team': game['team'] if own else game['rival'],
            'goals': side['goals'],
        }
    own_split = next(split for split, side in sides.items() if side['own'])
    side_names = {0: 'local', 1: 'visitante'}
    loc_split = {'home': 0, 'away': 1}.get(game.get('loc'))
    if loc_split is not None and own_split != loc_split:
        raise LineupError(f'La web pone al {game["team"]} de {side_names[own_split]} y teams_games de '
                          f'{side_names[loc_split]}')

    # Players by id, and the owner of each stored wp_id.
    player_rows = {int(record['id']): record for record in players.to_dict('records')}
    owners: dict[int, list[int]] = {}
    for player_id, record in player_rows.items():
        wp_id = reference.optional_int(record.get('wp_id'))
        if wp_id is not None:
            owners.setdefault(wp_id, []).append(player_id)
    web = web.sort_values(['split', 'num']).reset_index(drop=True)
    web_ids = [int(wp_id) for wp_id in web['wp_id']]
    shared = [wp_id for wp_id in web_ids if len(owners.get(wp_id, [])) > 1]
    if shared:
        raise LineupError('; '.join(f'El wp_id {wp_id} está en varios jugadores de players '
                                    f'({", ".join(map(str, owners[wp_id]))})' for wp_id in shared))
    owner_of = {wp_id: ids[0] for wp_id, ids in owners.items()}

    # Rows of the pairs file for players of this game only, checked against players.
    used: dict[int, Optional[int]] = {}
    for record in pairs.to_dict('records'):
        wp_id = int(record['wp_id'])
        if wp_id in web_ids:
            used[wp_id] = reference.optional_int(record['player_id'])
    _check_pairs(used, player_rows, owner_of)
    assigned = {player_id for player_id in used.values() if player_id is not None}

    next_player = reference.next_id(players)
    wp_ids: list[dict] = []
    new_players: list[dict] = []
    paired: list[dict] = []
    added: list[dict] = []
    proposals: list[str] = []
    warnings: list[str] = []
    rows: list[dict] = []
    known = unpaired = 0
    for record in web.to_dict('records'):
        side = sides[int(record['split'])]
        wp_id, web_name = int(record['wp_id']), record['name']
        player_id: Optional[int] = None
        player = web_name
        if wp_id in owner_of:
            player_id = owner_of[wp_id]
            known += 1
        elif wp_id in used and used[wp_id] is not None:
            # _check_pairs leaves only players without a wp_id here: the ones holding it took the branch above.
            player_id = used[wp_id]
            wp_ids.append({'id': player_id, 'wp_id': wp_id})
            paired.append({'wp_id': wp_id, 'web_name': web_name, 'player_id': player_id,
                           'player': player_rows[player_id]['name']})
        elif wp_id in used or not side['own']:
            player_id = next_player
            next_player += 1
            new_players.append({'id': player_id, 'name': web_name, 'instat_alias': [], 'catapult_alias': [],
                                'wp_id': wp_id})
            added.append({'wp_id': wp_id, 'name': web_name, 'team': side['team'],
                          'origin': 'del fichero' if wp_id in used else 'rival'})
            if wp_id not in used:
                # A rival is never paired by name, but a player without wp_id with that name may be the same one.
                for match in _free_matches(web_name, player_rows, assigned):
                    warnings.append(f'posible duplicado: {web_name} ({side["team"]}) coincide con {match} '
                                    f'{player_rows[match]["name"]}; para evitarlo, añade {wp_id},{match} a '
                                    'players-wp.csv')
        else:
            unpaired += 1
            proposals.extend(_proposals(wp_id, web_name, player_rows, assigned))
        if player_id is not None and player_id in player_rows:
            player = player_rows[player_id]['name']
        rows.append({
            'competition_id': int(game['competition_id']), 'day': int(game['day']), 'game_id': int(game['game_id']),
            'split': int(record['split']), 'num': int(record['num']), 'player_id': player_id, 'player': player,
            'team_id': side['team_id'], 'team': side['team'],
            **{column: int(record[column]) for column in WEB_COLUMNS}
        })

    # Compare with what is stored for this game.
    stored_rows: dict[tuple, dict] = {}
    if not stored.empty:
        for record in stored.to_dict('records'):
            if 'game_id' in record and reference.optional_int(record['game_id']) != int(game['game_id']):
                continue
            stored_rows[(int(record['split']), int(record['num']))] = record
    planned: list[dict] = []
    changes: list[str] = []
    for row in rows:
        old = stored_rows.get((row['split'], row['num']))
        if old is None:
            planned.append(row)
            continue
        differences = [f'{column} {reference.show_value(old.get(column))} → {reference.show_value(row[column])}'
                       for column in COMPARED_COLUMNS if not _same(old.get(column), row[column])]
        if differences:
            planned.append(row)
            changes.append(f'{row["team"]} dorsal {row["num"]}: ' + ', '.join(differences))
    web_keys = {(row['split'], row['num']) for row in rows}
    extra = [{'split': key[0], 'num': key[1]} for key in sorted(stored_rows) if key not in web_keys]

    # The score of the website against the one in teams_games; a sheet without a result is not a 0-0.
    result = (sides[own_split]['goals'], sides[1 - own_split]['goals'])
    score = (reference.optional_int(game.get('score_team')), reference.optional_int(game.get('score_rival')))
    if None in result:
        warnings.append('La web aún no tiene resultado de este partido')
    if None in score:
        warnings.append('teams_games aún no tiene marcador de este partido')
    elif None not in result and score != result:
        warnings.append(f'La web da {result[0]}-{result[1]} y teams_games {score[0]}-{score[1]}')

    games_players = pd.DataFrame(planned, columns=GAMES_PLAYERS_COLUMNS)
    games_players['player_id'] = games_players['player_id'].astype('Int64')

    return {
        'wp_ids': pd.DataFrame(wp_ids, columns=['id', 'wp_id']).astype('int64'),
        'new_players': pd.DataFrame(new_players, columns=PLAYERS_COLUMNS),
        'games_players': games_players,
        'extra': pd.DataFrame(extra, columns=['split', 'num']).astype('int64'),
        'paired': paired,
        'added': added,
        'known': known,
        'unpaired': unpaired,
        'proposals': proposals,
        'changes': changes,
        'warnings': warnings,
        'result': result,
        'teams': [(side['name'], side['goals']) for side in teams],
    }


def _proposals(wp_id: int, web_name: str, players: dict[int, dict], assigned: set[int]) -> list[str]:
    """
    Propose lines of the pairs file for a player of the team without a pair.

    Parameters
    ----------
    wp_id : int
        Wordpress id of the player.
    web_name : str
        Name on the website.
    players : dict[int, dict]
        Rows of `players` by `id`.
    assigned : set[int]
        Players that receive a `wp_id` from the pairs file in this game, which are not candidates.

    Returns
    -------
    list[str]
        One line per candidate (players without `wp_id` whose name, full name or an alias matches), or one line
        to add the player if there is none; that line names, in its comment, each player with that name who
        already holds another `wp_id`.
    """
    candidates = _free_matches(web_name, players, assigned)
    if candidates:
        return [f'{wp_id},{player_id}  # {web_name} = {players[player_id]["name"]}' for player_id in candidates]

    held = [(player_id, reference.optional_int(players[player_id].get('wp_id')))
            for player_id in _name_matches(web_name, players)]
    notes = ''.join(f' (coincide con {player_id} {players[player_id]["name"]}, que ya tiene wp_id {other})'
                    for player_id, other in held if other is not None)

    return [f'{wp_id},  # {web_name}: alta{notes}']


def _free_matches(web_name: str, players: dict[int, dict], assigned: set[int]) -> list[int]:
    """
    Find the players a website name may be: those that match it and have no `wp_id` yet.

    Parameters
    ----------
    web_name : str
        Name on the website.
    players : dict[int, dict]
        Rows of `players` by `id`.
    assigned : set[int]
        Players that receive a `wp_id` from the pairs file in this game, which are left out.

    Returns
    -------
    list[int]
        The `id` of each such player, in increasing order.
    """
    return [player_id for player_id in _name_matches(web_name, players)
            if player_id not in assigned and reference.optional_int(players[player_id].get('wp_id')) is None]


def describe_lineup_plan(plan: dict, event_id: int, game: dict) -> list[str]:
    """
    Describe a lineup plan in lines of text.

    Parameters
    ----------
    plan : dict
        The plan returned by `build_lineup_plan`.
    event_id : int
        Wordpress id of the event.
    game : dict
        The game, as returned by `utils.get_team_game`.

    Returns
    -------
    list[str]
        The summary of the plan, in Spanish.
    """
    (home, home_goals), (away, away_goals) = plan['teams']
    if home_goals is None or away_goals is None:
        lines = [f'Partido de la web: {event_id} ({home} - {away}, sin resultado)']
    else:
        lines = [f'Partido de la web: {event_id} ({home} {home_goals}-{away_goals} {away})']
    lines += [
        f'Jugadores ya emparejados: {plan["known"]}',
        f'Parejas del fichero que se escribirán: {len(plan["wp_ids"])}',
    ]
    lines += [f'Pareja: {pair["wp_id"]} {pair["web_name"]} → {pair["player_id"]} {pair["player"]}'
              for pair in plan['paired']]
    lines.append(f'Jugadores nuevos: {len(plan["new_players"])}')
    lines += [f'Alta: {new["wp_id"]} {new["name"]} ({new["team"]}, {new["origin"]})' for new in plan['added']]
    lines.append(f'Jugadores del {game["team"]} sin pareja: {plan["unpaired"]}')
    lines += [f'Para players-wp.csv: {proposal}' for proposal in plan['proposals']]
    lines += [
        f'Filas de games_players nuevas: {len(plan["games_players"]) - len(plan["changes"])}',
        f'Filas de games_players cambiadas: {len(plan["changes"])}',
    ]
    lines += [f'Cambio: {change}' for change in plan['changes']]
    lines.append(f'Filas de games_players que sobran: {len(plan["extra"])}')

    return lines + [f'Aviso: {warning}' for warning in plan['warnings']]
