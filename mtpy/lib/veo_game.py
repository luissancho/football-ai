"""Load one Veo game for a notebook: the game, its players, its actions and events, and the labels."""
from dataclasses import dataclass, field

import pandas as pd

from ..models import football as models
from .utils import get_team_game

PLAYER_COLUMNS = ['player', 'player_id', 'started', 'minutes']


class VeoGameError(ValueError):
    """A game that cannot be loaded; the message is the reason, in Spanish."""


@dataclass
class VeoGame:
    """
    One Veo game, ready to analyse.

    Attributes
    ----------
    game : dict
        The game as returned by `get_team_game`.
    players : pd.DataFrame
        Rows of `games_players` of the game, both teams.
    actions : pd.DataFrame
        Veo actions of the game, with the players attached.
    events : pd.DataFrame
        Veo events of the game, with the players attached.
    labels : dict
        `labels[model][name]`, the text of `name` in the chosen language.
    warnings : list
        Warnings found while loading, in Spanish.
    """

    game: dict
    players: pd.DataFrame
    actions: pd.DataFrame
    events: pd.DataFrame
    labels: dict[str, dict[str, str]]
    warnings: list[str] = field(default_factory=list)


def _is_empty(frame: pd.DataFrame | None) -> bool:
    """Whether a query result has no rows."""
    return frame is None or len(frame) == 0


def _as_key(values: pd.Series) -> pd.Series:
    """Shirt numbers and team ids as nullable integers, so that both sides of a merge have the same type."""
    return pd.to_numeric(values, errors='coerce').astype('Int64')


def attach_players(frame: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    """
    Add the player of each row, by team and shirt number.

    Adds or replaces `player`, `player_id`, `started` and `minutes`. A row whose team and number are not in
    `players` gets the four empty: nothing is guessed. A repeated team and number in `players` uses the first one.

    Parameters
    ----------
    frame : pd.DataFrame
        Veo actions or events, with `team_id` and `num`.
    players : pd.DataFrame
        Rows of `games_players`, with `team_id`, `num` and the four columns above.

    Returns
    -------
    pd.DataFrame
        A copy of `frame`, with its rows and index unchanged.
    """
    keys = ['team_id', 'num']
    known = players.reindex(columns=keys + PLAYER_COLUMNS).copy()
    for key in keys:
        known[key] = _as_key(known[key])
    known = known.dropna(subset=keys).drop_duplicates(subset=keys)

    out = frame.drop(columns=PLAYER_COLUMNS, errors='ignore')
    lookup = pd.DataFrame({key: _as_key(out[key]) for key in keys}, index=out.index)
    joined = lookup.merge(known, on=keys, how='left')
    joined.index = out.index

    out = out.copy()
    for column in PLAYER_COLUMNS:
        out[column] = joined[column]
    return out


def unknown_numbers(frame: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    """
    List the shirt numbers of `frame` that have no player.

    Parameters
    ----------
    frame : pd.DataFrame
        Veo actions or events, with `team_id` and `num`.
    players : pd.DataFrame
        Rows of `games_players`, with `team_id` and `num`.

    Returns
    -------
    pd.DataFrame
        `team_id`, `num` and `events` (rows of `frame`), sorted by team and number.
    """
    keys = ['team_id', 'num']
    known = players.reindex(columns=keys).copy()
    for key in keys:
        known[key] = _as_key(known[key])
    known = known.dropna().drop_duplicates().assign(known=True)

    rows = pd.DataFrame({key: _as_key(frame[key]) for key in keys}).dropna()
    rows = rows.merge(known, on=keys, how='left')
    missing = rows[rows['known'].isna()]

    counts = missing.groupby(keys).size().rename('events').reset_index()
    return counts.sort_values(keys).reset_index(drop=True).astype('int64')


def label(labels: dict, model: str, name: str) -> str:
    """
    Text of a Veo name in the language the labels were loaded in.

    Parameters
    ----------
    labels : dict
        `VeoGame.labels`.
    model : str
        Model of `veo_models` (`Actions`, `EventTypes`, `Events` or `Outcomes`).
    name : str
        Internal name.

    Returns
    -------
    str
        The label, or `name` itself when there is none.
    """
    return labels.get(model, {}).get(name, name)


def load_game(competition: str, day: int, team: str, lang: str = 'es') -> VeoGame:
    """
    Load a game of one team with its players, Veo actions and events, and the labels.

    Reads the database; the filters of actions and events are those of `VeoGamesEvents.read_task`.

    Parameters
    ----------
    competition : str
        Competition key, `tournament-season-level-group`, for example `es-2627-5-3`.
    day : int
        Round of the game.
    team : str
        Code of the team, in any case.
    lang : str
        Language of the labels, `es` or `en`.

    Returns
    -------
    VeoGame
        The game; each warning is also printed.

    Raises
    ------
    VeoGameError
        If the game has no Veo events.
    ValueError
        If the game is not in the database (from `get_team_game`).
    """
    game = get_team_game(competition.split('-'), day, team)
    filters = [
        'competition_id = {}'.format(game['competition_id']),
        'day = {}'.format(game['day']),
        'game_id = {}'.format(game['game_id'])
    ]
    warnings = []

    def warn(message: str) -> None:
        """Print a warning and keep it."""
        print(message)
        warnings.append(message)

    players = models.GamesPlayers().get_results(query={'filters': filters}, formatted=True)
    actions = models.VeoGamesActions().get_results(query={'filters': filters}, formatted=True)
    events = models.VeoGamesEvents().get_results(query={'filters': filters}, formatted=True)
    veo_models = models.VeoModels().get_results(formatted=True)

    if _is_empty(events):
        raise VeoGameError(
            'El partido no tiene eventos de Veo: ejecuta antes los pipelines veo_games_actions y '
            'veo_games_events de ese partido'
        )
    if _is_empty(players):
        players = pd.DataFrame(columns=['team_id', 'num'] + PLAYER_COLUMNS)
        warn('El partido no tiene jugadores en games_players: ejecuta wp_games_players; se sigue solo con dorsales')
    if _is_empty(actions):
        actions = pd.DataFrame(columns=['team_id', 'num'])

    labels = {}
    if _is_empty(veo_models):
        warn('veo_models está vacía: las etiquetas son los nombres internos')
    else:
        column = 'lang_{}'.format(lang)
        for model, rows in veo_models.groupby('model'):
            labels[str(model)] = {
                row['name']: row[column] if column in rows and not pd.isna(row[column]) else row['name']
                for _, row in rows.iterrows()
            }

    return VeoGame(
        game=game,
        players=players,
        actions=attach_players(actions, players),
        events=attach_players(events, players),
        labels=labels,
        warnings=warnings
    )
