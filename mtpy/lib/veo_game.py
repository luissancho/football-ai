"""Load one Veo game for a notebook: the game, its players, its actions, events and plays, and the labels."""
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from ..models import football as models
from .utils import get_team_game
from .veo_plays import EVENT_PLAY_COLUMNS, HALF_LINE, PLAY_COLUMNS, VeoPlaysError, build_plays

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
        Veo events of the game, with the players attached and the columns of `EVENT_PLAY_COLUMNS` (empty outside
        every play, and in every event when the plays could not be worked out).
    labels : dict
        `labels[model][name]`, the text of `name` in the chosen language.
    plays : pd.DataFrame
        Plays of the game (`build_plays`), columns `PLAY_COLUMNS`; empty when they could not be worked out.
    warnings : list
        Warnings found while loading, in Spanish.
    """

    game: dict
    players: pd.DataFrame
    actions: pd.DataFrame
    events: pd.DataFrame
    labels: dict[str, dict[str, str]]
    plays: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=PLAY_COLUMNS))
    warnings: list[str] = field(default_factory=list)


def _is_empty(frame: pd.DataFrame | None) -> bool:
    """
    Tell whether a query result has no rows.

    Parameters
    ----------
    frame : pd.DataFrame or None
        The result of a query, None when there is none.

    Returns
    -------
    bool
        True if `frame` is None or has no rows.
    """
    return frame is None or len(frame) == 0


def _as_key(values: pd.Series) -> pd.Series:
    """
    Turn shirt numbers or team ids into nullable integers, so that both sides of a merge have the same type.

    Parameters
    ----------
    values : pd.Series
        Numbers, as integers, floats or text.

    Returns
    -------
    pd.Series
        The values as `Int64`; a value that is not a number is missing.
    """
    return pd.to_numeric(values, errors='coerce').astype('Int64')


def _single_players(players: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """
    Keep the rows of `games_players` whose team and shirt number are known and appear only once.

    Parameters
    ----------
    players : pd.DataFrame
        Rows of `games_players`, with `team_id` and `num`.
    columns : list[str]
        Columns to keep besides `team_id` and `num`; missing ones are added empty.

    Returns
    -------
    pd.DataFrame
        `team_id`, `num` (as `Int64`) and `columns`, without the rows whose team or number is missing and
        without any team and number that appears more than once: such a number cannot say who the player is.
    """
    keys = ['team_id', 'num']
    known = players.reindex(columns=keys + columns).copy()
    for key in keys:
        known[key] = _as_key(known[key])
    known = known.dropna(subset=keys)

    return known[~known.duplicated(subset=keys, keep=False)]


def attach_players(frame: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    """
    Add the player of each row, by team and shirt number.

    Adds or replaces `player`, `player_id`, `started` and `minutes`. A row whose team and number are not in
    `players`, or appear in it more than once, gets the four empty: nothing is guessed.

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
    known = _single_players(players, PLAYER_COLUMNS)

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
    List the shirt numbers of `frame` that have no player, or more than one in `players`.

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
    known = _single_players(players, []).assign(known=True)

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


def _without_plays(events: pd.DataFrame) -> pd.DataFrame:
    """
    Add the columns of `EVENT_PLAY_COLUMNS` to events, empty, as `build_plays` leaves them outside every play.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events.

    Returns
    -------
    pd.DataFrame
        A copy of `events` with `play_id` and `play_team_id` as missing `Int64` and `play_type` and `play_outcome`
        as None.
    """
    out = events.copy()
    for column in EVENT_PLAY_COLUMNS:
        if column in ('play_id', 'play_team_id'):
            out[column] = pd.Series(pd.NA, index=out.index, dtype='Int64')
        else:
            out[column] = None
    return out


def load_game(competition: str, day: int, team: str, lang: str = 'es') -> VeoGame:
    """
    Load a game of one team with its players, Veo actions, events and plays, and the labels.

    Reads the database; the filters of actions and events are those of `VeoGamesEvents.read_task`. The plays come
    from `build_plays`; when it fails, the game is loaded without plays and with a warning.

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
        """
        Print a warning and keep it in the warnings of the game.

        Parameters
        ----------
        message : str
            The warning, in Spanish.
        """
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

    actions = attach_players(actions, players)
    events = attach_players(events, players)
    try:
        plays, events = build_plays(actions, events)
    except VeoPlaysError as error:
        warn('No se han podido calcular las jugadas: {}'.format(error))
        plays = pd.DataFrame(columns=PLAY_COLUMNS)
        events = _without_plays(events)
    else:
        if plays.empty:
            warn('El partido no tiene jugadas: ningún evento de posesión ni saque abre una')

    return VeoGame(
        game=game,
        players=players,
        actions=actions,
        events=events,
        labels=labels,
        plays=plays,
        warnings=warnings
    )


PITCH_LENGTH = 105
PITCH_WIDTH = 68


def _team_events(events: pd.DataFrame, team_id: int) -> pd.DataFrame:
    """
    Take the events of one team.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events, with `team_id`.
    team_id : int
        Team to take.

    Returns
    -------
    pd.DataFrame
        The rows of `events` of that team.
    """
    return events[_as_key(events['team_id']) == team_id]


def summary(events: pd.DataFrame, game: dict, labels: dict) -> pd.DataFrame:
    """
    Count the events of each team by type and event, with the share of the successful ones.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events of the game, with `event_type`, `event`, `success` and `team_id`.
    game : dict
        The game as returned by `get_team_game`; uses `team_id`, `team`, `rival_id` and `rival`.
    labels : dict
        `VeoGame.labels`.

    Returns
    -------
    pd.DataFrame
        Indexed by `event_type` and `event` (labels), with a column per team (the count, the team of `game` first)
        and `<team> %`, the percentage of events with `success` = 1 among those whose `success` is known (empty
        when none is).
    """
    teams = [(game['team_id'], game['team']), (game['rival_id'], game['rival'])]
    keys = events[['event_type', 'event']].drop_duplicates()
    keys = keys.sort_values(['event_type', 'event']).set_index(['event_type', 'event'])

    columns = {}
    for team_id, name in teams:
        rows = _team_events(events, team_id)
        grouped = rows.groupby(['event_type', 'event'])
        columns[name] = grouped.size().reindex(keys.index, fill_value=0)
        known = rows[rows['success'].notna()]
        known_count = known.groupby(['event_type', 'event']).size().reindex(keys.index, fill_value=0)
        won = known[known['success'] == 1].groupby(['event_type', 'event']).size().reindex(keys.index, fill_value=0)
        columns['{} %'.format(name)] = (100 * won / known_count.where(known_count > 0)).round(1)

    out = pd.DataFrame(columns, index=keys.index)
    out.index = pd.MultiIndex.from_arrays(
        [
            [label(labels, 'EventTypes', value) for value in out.index.get_level_values('event_type')],
            [label(labels, 'Events', value) for value in out.index.get_level_values('event')]
        ],
        names=['event_type', 'event']
    )
    return out


def mean_positions(events: pd.DataFrame, team_id: int, split: Optional[int] = None) -> pd.DataFrame:
    """
    Mean position of each outfield player of a team, by shirt number.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events with the players attached.
    team_id : int
        Team to take.
    split : int, optional
        Half to take; all of the game when omitted.

    Returns
    -------
    pd.DataFrame
        Indexed by `num`, with `cx`, `cy` (mean), `events` (count), `player` and `started` (first known). Goalkeepers
        (`position` = `gk`) and rows without number or position are left out.
    """
    rows = _team_events(events, team_id)
    if split is not None:
        rows = rows[rows['split'] == split]
    rows = rows[(rows['position'] != 'gk') & rows['num'].notna() & rows['cx'].notna() & rows['cy'].notna()]
    out = rows.groupby('num').agg(
        cx=('cx', 'mean'), cy=('cy', 'mean'), events=('cx', 'size'), player=('player', 'first'),
        started=('started', 'first')
    )
    out.index = out.index.astype('int64')
    return out


def _team_passes(events: pd.DataFrame, team_id: int) -> pd.DataFrame:
    """
    Take the passes of one team whose result is known.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events, with `team_id`, `event_type` and `success`.
    team_id : int
        Team to take.

    Returns
    -------
    pd.DataFrame
        The rows with `event_type` = `pass` and `success` 1 or 0.
    """
    rows = _team_events(events, team_id)
    return rows[(rows['event_type'] == 'pass') & rows['success'].isin([0, 1])]


def passes(events: pd.DataFrame, team_id: int) -> dict[str, pd.DataFrame]:
    """
    Origins and destinations of the passes of a team, completed and failed.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events.
    team_id : int
        Team to take.

    Returns
    -------
    dict[str, pd.DataFrame]
        `completed` (origin of the completed passes), `received` (their destination), `failed` (origin of the failed
        ones) and `destinations` (their destination), each with `cx` and `cy`. Passes without a destination are left
        out of `received` and `destinations`.
    """
    rows = _team_passes(events, team_id)
    done = rows[rows['success'] == 1]
    lost = rows[rows['success'] == 0]

    def destination(frame: pd.DataFrame) -> pd.DataFrame:
        """Destination of the passes, named like an origin."""
        out = frame[['dx', 'dy']].dropna().rename(columns={'dx': 'cx', 'dy': 'cy'})
        return out

    return {
        'completed': done[['cx', 'cy']],
        'received': destination(done),
        'failed': lost[['cx', 'cy']],
        'destinations': destination(lost)
    }


def pass_network(events: pd.DataFrame, team_id: int, min_count: int = 1) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Players and passing pairs of a team, for a pass network.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events with the players attached.
    team_id : int
        Team to take.
    min_count : int
        Fewest passes a pair needs to be an edge.

    Returns
    -------
    tuple[pd.DataFrame, pd.DataFrame]
        Nodes, indexed by `num`, with `cx`, `cy` (mean of all the events of the player), `passes` (completed passes
        given or received, whatever `min_count`) and `started`; and edges, with `num` (passer), `dnum` (receiver)
        and `count`, of the completed passes that have a receiver and whose `count` is at least `min_count`.
    """
    rows = _team_events(events, team_id)
    done = _team_passes(events, team_id)
    done = done[(done['success'] == 1) & done['num'].notna() & done['dnum'].notna()]

    edges = done.assign(num=_as_key(done['num']), dnum=_as_key(done['dnum']))
    pairs = edges.groupby(['num', 'dnum']).size().rename('count').reset_index()
    edges = pairs[pairs['count'] >= min_count].astype('int64').reset_index(drop=True)

    located = rows[rows['num'].notna() & rows['cx'].notna() & rows['cy'].notna()]
    nodes = located.groupby('num').agg(cx=('cx', 'mean'), cy=('cy', 'mean'), started=('started', 'first'))
    nodes.index = nodes.index.astype('int64')
    given = pairs.groupby('num')['count'].sum()
    received = pairs.groupby('dnum')['count'].sum()
    nodes['passes'] = given.add(received, fill_value=0).reindex(nodes.index, fill_value=0).astype('int64')
    return nodes[['cx', 'cy', 'passes', 'started']], edges


def _in_order(events: pd.DataFrame) -> pd.DataFrame:
    """
    Sort events in the order of the game.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events, with `action_id`.

    Returns
    -------
    pd.DataFrame
        The rows sorted by `action_id`, keeping their order within an action, with their index.
    """
    return events.sort_values('action_id', kind='stable')


def _neighbour_plays(plays: pd.DataFrame) -> pd.DataFrame:
    """
    Give each play the previous and the next play of its half.

    Parameters
    ----------
    plays : pd.DataFrame
        Plays of the game, columns `PLAY_COLUMNS`.

    Returns
    -------
    pd.DataFrame
        `plays` sorted by `play_id`, with `previous_id` and `previous_end` (the `play_id` and `end` of the previous
        play of the same `split`) and `next_id` and `next_outcome` (the `play_id` and `outcome` of the next one),
        empty when there is none.
    """
    out = plays.sort_values('play_id', kind='stable').copy()
    halves = out.groupby('split', sort=False)
    out['previous_id'] = halves['play_id'].shift(1)
    out['previous_end'] = halves['end'].shift(1)
    out['next_id'] = halves['play_id'].shift(-1)
    out['next_outcome'] = halves['outcome'].shift(-1)
    return out


def _play_event(events: pd.DataFrame, play_id: int, team_id: int, last: bool) -> pd.DataFrame:
    """
    Take the first or the last event of a team in one play.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events with their play (`play_id`) and `action_id`.
    play_id : int
        Play to look in.
    team_id : int
        Team whose event is taken.
    last : bool
        True for the last event, False for the first.

    Returns
    -------
    pd.DataFrame
        That event as a one-row frame with its index, or no rows when the team has no event in the play.
    """
    rows = _in_order(_team_events(events[_as_key(events['play_id']) == play_id], team_id))
    return rows.tail(1) if last else rows.head(1)


def _plays_events(events: pd.DataFrame, plays: pd.DataFrame, team_id: int, recovered: bool) -> pd.DataFrame:
    """
    Take the event of each loss or each recovery of a team.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events with their play.
    plays : pd.DataFrame
        Plays of the game.
    team_id : int
        Team to take.
    recovered : bool
        True for the recoveries (plays of the team whose previous play in the half ends with `rival`, by their
        first event of the team), False for the losses (plays of the team that end with `rival`, by their last
        event of the team).

    Returns
    -------
    pd.DataFrame
        One row of `events` per loss or recovery, in the order of the plays, with their index (which must not
        repeat labels). A loss whose play has no event of the team (a lone restart that the rival wins at once)
        gives a row built from the play (`_play_row`), labelled `-play_id`; a recovery always has the event that
        opens its play.
    """
    neighbours = _neighbour_plays(plays)
    own = neighbours[_as_key(neighbours['team_id']) == team_id]
    ends = own['previous_end'] if recovered else own['end']
    chosen = own[ends == 'rival']
    picked = []
    built = {}
    for play in chosen.itertuples(index=False):
        found = _play_event(events, int(play.play_id), team_id, last=not recovered).index
        if len(found):
            picked.extend(found)
        else:
            picked.append(-int(play.play_id))
            built[-int(play.play_id)] = play
    out = events.reindex(picked)
    for row_label, play in built.items():
        _play_row(out, row_label, play)
    return out


def _play_row(out: pd.DataFrame, row_label: int, play: tuple) -> None:
    """
    Fill the row of a loss that has no event of its team with what its play says.

    Parameters
    ----------
    out : pd.DataFrame
        Losses, with an empty row labelled `row_label`; changed in place.
    row_label : int
        Label of that row.
    play : tuple
        The play (a named tuple of `_neighbour_plays`).

    Returns
    -------
    None
        `play_id`, `team_id`, `team`, `split` and `minute` come from the play, `tsec` is its `tsec_start` and
        `event` its `restart` (empty if none); the other columns stay empty, so the row has no number, no position
        and no place to draw.
    """
    values = {'play_id': play.play_id, 'team_id': play.team_id, 'team': play.team, 'split': play.split,
              'minute': play.minute, 'tsec': play.tsec_start, 'event': play.restart}
    for column, value in values.items():
        if column in out and value is not None and not pd.isna(value):
            out.loc[row_label, column] = value


def losses(events: pd.DataFrame, plays: pd.DataFrame, team_id: int) -> pd.DataFrame:
    """
    Event of each loss of the ball of a team, deduced from the plays.

    A loss is a play of the team that ends with `end` = `rival`; its event is the last event of the team in it.
    A play with no event of the team (a lone restart that the rival wins at once) is a loss too, with a row built
    from the play: `play_id`, `team_id`, `team`, `split`, `minute`, `tsec` (the play's `tsec_start`) and `event`
    (its `restart`), and every other column empty. Each loss of a team is a recovery of the other (`recoveries`).

    Parameters
    ----------
    events : pd.DataFrame
        Veo events with their play, as `load_game` gives them.
    plays : pd.DataFrame
        Plays of the game, as `load_game` gives them.
    team_id : int
        Team to take.

    Returns
    -------
    pd.DataFrame
        One row per loss, in the order of the plays: the rows of `events` with their index, and those built from a
        play labelled `-play_id`.
    """
    return _plays_events(events, plays, team_id, recovered=False)


def recoveries(events: pd.DataFrame, plays: pd.DataFrame, team_id: int) -> pd.DataFrame:
    """
    Event of each recovery of the ball of a team, deduced from the plays.

    A recovery is a play of the team whose previous play in the same half ends with `end` = `rival`: the ball was
    won in play, with no stoppage between both. Its event is the first event of the team in it.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events with their play, as `load_game` gives them.
    plays : pd.DataFrame
        Plays of the game, as `load_game` gives them.
    team_id : int
        Team to take.

    Returns
    -------
    pd.DataFrame
        One row of `events` per recovery, in the order of the plays, with their index.
    """
    return _plays_events(events, plays, team_id, recovered=True)


def shots(events: pd.DataFrame, team_id: int) -> pd.DataFrame:
    """
    Shots of a team, whatever their outcome.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events.
    team_id : int
        Team to take.

    Returns
    -------
    pd.DataFrame
        The rows with `event_type` = `shot`.
    """
    rows = _team_events(events, team_id)
    return rows[rows['event_type'] == 'shot']


def flip(frame: pd.DataFrame) -> pd.DataFrame:
    """
    Turn the coordinates half a turn, to draw the rival on the same pitch.

    Parameters
    ----------
    frame : pd.DataFrame
        Rows with `cx`, `cy` and, optionally, `dx` and `dy`.

    Returns
    -------
    pd.DataFrame
        A copy with `cx` and `dx` as 105 minus themselves and `cy` and `dy` as 68 minus themselves.
    """
    out = frame.copy()
    for column, size in [('cx', PITCH_LENGTH), ('dx', PITCH_LENGTH), ('cy', PITCH_WIDTH), ('dy', PITCH_WIDTH)]:
        if column in out:
            out[column] = size - out[column]
    return out


def _rows_of_plays(events: pd.DataFrame, play_ids: list[int]) -> pd.DataFrame:
    """
    Take the events of some plays, play by play and in the order of the game within each.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events with their play.
    play_ids : list[int]
        Plays to take, in the order wanted.

    Returns
    -------
    pd.DataFrame
        The rows of those plays, with their index.
    """
    rank = {int(play_id): position for position, play_id in enumerate(play_ids)}
    rows = events[_as_key(events['play_id']).isin(list(rank))]
    order = _as_key(rows['play_id']).map(rank)
    return _in_order(rows.assign(_rank=order)).sort_values('_rank', kind='stable').drop(columns='_rank')


def _flip_rival(rows: pd.DataFrame, team_id: int) -> pd.DataFrame:
    """
    Turn the rows of the rival of a team half a turn, so that both teams share the pitch of that team.

    Parameters
    ----------
    rows : pd.DataFrame
        Veo events, with `team_id`, `cx` and `cy` and, optionally, `dx` and `dy`.
    team_id : int
        Team whose rows stay as they are; rows without a team stay too.

    Returns
    -------
    pd.DataFrame
        A copy of `rows`, with the rows of any other team passed through `flip`.
    """
    teams = _as_key(rows['team_id'])
    rival = (teams.notna() & (teams != team_id)).fillna(False).astype(bool)
    out = rows.copy()
    if rival.any():
        flipped = flip(rows.loc[rival])
        columns = [column for column in ('cx', 'cy', 'dx', 'dy') if column in out]
        out.loc[rival, columns] = flipped[columns]
    return out


def play_events(events: pd.DataFrame, plays: pd.DataFrame, play_ids: list[int], team_id: int) -> pd.DataFrame:
    """
    Events of one or more plays, ready for `utils.plot_pitch_clip`.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events with their play, as `load_game` gives them.
    plays : pd.DataFrame
        Plays of the game. Not read: the rows come from `events`; it keeps the calls alike to the other functions.
    play_ids : list[int]
        Plays to take, in the order wanted.
    team_id : int
        Team whose sense of attack is kept; the rows of its rival are passed through `flip`.

    Returns
    -------
    pd.DataFrame
        The events of those plays, play by play and in the order of the game within each, with every column of
        `events` (those of `plot_pitch_clip` among them) and a new index from 0.
    """
    return _flip_rival(_rows_of_plays(events, play_ids), team_id).reset_index(drop=True)


def _number(value: object, missing: str) -> str:
    """
    Write a minute or a shirt number for a title.

    Parameters
    ----------
    value : object
        The number, possibly missing.
    missing : str
        Text for a missing number.

    Returns
    -------
    str
        The number as an integer, or `missing`.
    """
    return missing if value is None or pd.isna(value) else str(int(value))


def _text(value: object) -> str:
    """
    Write a name for a title.

    Parameters
    ----------
    value : object
        The name, possibly missing.

    Returns
    -------
    str
        The name, or `-` when it is missing.
    """
    return '-' if value is None or pd.isna(value) else str(value)


def _contexts(events: pd.DataFrame, plays: pd.DataFrame, team_id: int, recovered: bool,
              in_half: bool) -> dict[str, dict]:
    """
    Build the contexts of the losses or the recoveries of a team.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events with their play.
    plays : pd.DataFrame
        Plays of the game.
    team_id : int
        Team to take.
    recovered : bool
        True for the recoveries (the previous play and their own), False for the losses (their own play and the
        next one of the same half).
    in_half : bool
        Keep only the losses with `cx` < `HALF_LINE` or the recoveries with `cx` >= `HALF_LINE`.

    Returns
    -------
    dict[str, dict]
        See `loss_contexts` and `recovery_contexts`.
    """
    neighbours = _neighbour_plays(plays).set_index('play_id', drop=False)
    chosen = _plays_events(events, plays, team_id, recovered)
    if in_half:
        cx = pd.to_numeric(chosen['cx'], errors='coerce')
        chosen = chosen[cx >= HALF_LINE] if recovered else chosen[cx < HALF_LINE]

    out = {}
    for index, row in chosen.iterrows():
        play_id = int(row['play_id'])
        play = neighbours.loc[play_id]
        if recovered:
            play_ids = [int(play['previous_id']), play_id]
            title = "{}' | #{} | {} ({})".format(_number(row['minute'], '-'), _number(row['num'], '?'),
                                                 _text(row['event']), _text(play['outcome']))
        else:
            play_ids = [play_id] if pd.isna(play['next_id']) else [play_id, int(play['next_id'])]
            title = "{}' | #{} | {} -> {}".format(_number(row['minute'], '-'), _number(row['num'], '?'),
                                                  _text(row['event']), _text(play['next_outcome']))
        if title in out:
            title = '{} [jugada {}]'.format(title, play_id)
        out[title] = {
            'play_id': play_id,
            'events': play_events(events, plays, play_ids, team_id),
            'highlight': (_rows_of_plays(events, play_ids).index == index).tolist()
        }
    return out


def loss_contexts(events: pd.DataFrame, plays: pd.DataFrame, team_id: int, own_half: bool = True) -> dict[str, dict]:
    """
    Each loss of a team with its play and the next play of the same half, to draw them.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events with their play, as `load_game` gives them.
    plays : pd.DataFrame
        Plays of the game, as `load_game` gives them.
    team_id : int
        Team to take; the rows of its rival are passed through `flip`.
    own_half : bool
        Keep only the losses whose event starts in the team's own half (`cx` < `HALF_LINE`). A loss without an
        event of the team has no `cx`, so it is kept only when this is False; its context is its play (with no
        event of the team) and the next one, with nothing highlighted.

    Returns
    -------
    dict[str, dict]
        Keyed by the title, `"<minute>' | #<num> | <event> -> <outcome of the next play>"` (`?` for a missing
        number, `-` for a missing outcome or next play; a repeated title gets ` [jugada <play_id>]`), in the
        order of the plays. Each value has `play_id` (the play of the loss), `events` (as `play_events` gives them)
        and `highlight` (one boolean per row of `events`, True only in the event of the loss).
    """
    return _contexts(events, plays, team_id, recovered=False, in_half=own_half)


def recovery_contexts(events: pd.DataFrame, plays: pd.DataFrame, team_id: int,
                      rival_half: bool = True) -> dict[str, dict]:
    """
    Each recovery of a team with the previous play and its own, to draw them.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events with their play, as `load_game` gives them.
    plays : pd.DataFrame
        Plays of the game, as `load_game` gives them.
    team_id : int
        Team to take; the rows of its rival are passed through `flip`.
    rival_half : bool
        Keep only the recoveries whose event is in the rival's half (`cx` >= `HALF_LINE`).

    Returns
    -------
    dict[str, dict]
        Keyed by the title, `"<minute>' | #<num> | <event> (<outcome of its play>)"` (`?` for a missing number,
        `-` for a missing outcome; a repeated title gets ` [jugada <play_id>]`), in the order of the plays. Each
        value has `play_id` (the play of the recovery), `events` (as `play_events` gives them) and `highlight` (one
        boolean per row of `events`, True only in the event of the recovery).
    """
    return _contexts(events, plays, team_id, recovered=True, in_half=rival_half)


def clip(events: pd.DataFrame, tsec: float, before: float = 5, after: float = 5) -> pd.DataFrame:
    """
    Events around a moment of the game.

    Parameters
    ----------
    events : pd.DataFrame
        Veo events, with `tsec`.
    tsec : float
        Moment, in seconds of the video.
    before : float
        Seconds before `tsec` to include.
    after : float
        Seconds after `tsec` to include.

    Returns
    -------
    pd.DataFrame
        The rows with `tsec` in `[tsec - before, tsec + after]`, both ends included.
    """
    return events[(events['tsec'] >= tsec - before) & (events['tsec'] <= tsec + after)]


def video_path(game: dict) -> str:
    """
    Path, relative to `files/`, where the video of a game is expected.

    It is the name of the game's events file (`VeoGamesActions.path`) with `veo-video-` and `.mp4`.

    Parameters
    ----------
    game : dict
        The game as returned by `get_team_game`.

    Returns
    -------
    str
        `veo/<tournament>-<season>/<CODE>/veo-video-<tournament>-<season>-<level>-<group>-<dd>-<code>-<h|a>-<rival>.mp4`

    Raises
    ------
    VeoGameError
        If the game has no `loc`, which the name needs.
    """
    loc = game.get('loc')
    if not isinstance(loc, str) or not loc.strip():
        raise VeoGameError('El partido no tiene localía en teams_games: no se puede saber el nombre del vídeo')
    code = game['code'].lower()
    return 'veo/{}-{}/{}/veo-video-{}-{}-{}-{}-{:02d}-{}-{}-{}.mp4'.format(
        game['tournament'], game['season'], code.upper(), game['tournament'], game['season'], game['level'],
        game['group'], int(game['day']), code, game['loc'][0], game['rival_code'].lower()
    )
