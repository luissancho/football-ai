from ..lib import lineups, reference, utils, wordpress
from ..models import football as models

# The registry of this package resolves the name to the class, whichever way the submodule was imported before
from . import Reference as ReferenceJob


class WpGamesPlayers(ReferenceJob):
    """
    Load the players of one game from the match sheet of the club website into `players` and `games_players`.

    Without ``apply`` it only shows the plan; with it, it writes it. A player of the team of the game only gets a
    ``wp_id``, or is added to `players`, through a row of ``data/reference/players-wp.csv``.
    """

    def run(self, game: str = None, event: int = None, apply: bool = False, **kwargs) -> None:
        """
        Show the lineup plan of a game and, with ``apply``, write it.

        With ``apply`` the sequence of ``players`` is reset after writing, and also when there is nothing to write,
        so that a run that failed before resetting it is mended by the next one.

        Parameters
        ----------
        game : str
            Game key, ``<tournament>-<season>-<level>-<group>-<day>-<team>``, for example ``es-2627-5-3-12-cdl``.
        event : int, optional
            Wordpress id of the event. Without it, the event is looked for among those of the date of the game.
        apply : bool
            ``True`` writes the plan; ``False`` (the default) only shows it.

        Raises
        ------
        ValueError
            If ``game`` is missing, ``apply`` is not a boolean or ``event`` is not an integer, before anything is
            read; or if the game, the pairs file or the website cannot be paired safely.
        """
        if not game:
            raise ValueError('Falta el parámetro "game" (<torneo>-<temporada>-<nivel>-<grupo>-<jornada>-<equipo>), '
                             'por ejemplo es-2627-5-3-12-cdl')
        if apply is not True and apply is not False:
            raise ValueError('El parámetro "apply" debe ser true o false')
        if event == '':
            event = None
        if event is not None and (not isinstance(event, int) or isinstance(event, bool)):
            raise ValueError('El parámetro "event" debe ser el número del partido en la web')

        self.lines = []

        # The game, the confirmed pairs and the current content of the tables.
        ckey, day, team = lineups.parse_game_key(game)
        cgame = utils.get_team_game(ckey, day, team)
        if reference.missing_value(cgame.get('date')) is None:
            raise lineups.LineupError('El partido no tiene fecha en teams_games')
        pairs = lineups.read_pairs(self.app.data)
        players = models.Players().get_results(formatted=True)
        stored = models.GamesPlayers().get_results(
            query={'filters': ['game_id = {}'.format(int(cgame['game_id']))]}, formatted=True
        )

        # The match sheet of the website.
        event_id, timeline = self.read_event(cgame, event)

        plan = lineups.build_lineup_plan(cgame, wordpress.parse_players(timeline), wordpress.timeline_teams(timeline),
                                         players, pairs, stored)
        for line in lineups.describe_lineup_plan(plan, event_id, cgame):
            self.show(line)

        if all(len(plan[name]) == 0 for name in ('wp_ids', 'new_players', 'games_players', 'extra')):
            if apply:
                models.Players().reset_autokey()
            self.show('No hay nada que escribir')
            return
        if not apply:
            self.show('No se ha escrito nada. Para aplicar el plan, repite con "apply": true')
            return

        self.write_plan(plan, int(cgame['game_id']))

        self.show('Plan aplicado')

    def read_event(self, cgame: dict, event: int = None) -> tuple[int, dict]:
        """
        Read the match sheet of the game from the website.

        Parameters
        ----------
        cgame : dict
            The game, as returned by `utils.get_team_game`.
        event : int, optional
            Wordpress id of the event; without it, the events of the date of the game are read.

        Returns
        -------
        tuple[int, dict]
            The Wordpress id of the event and its match sheet, whose two teams are those of the game.
        """
        if event is not None:
            timelines = {event: wordpress.read_timeline(event)}
        else:
            timelines = {int(found['id']): wordpress.read_timeline(int(found['id']))
                         for found in wordpress.find_events(cgame['date'])}
        event_id = lineups.choose_event(timelines, cgame['team'], cgame['rival'])

        return event_id, timelines[event_id]

    def write_plan(self, plan: dict, game_id: int) -> None:
        """
        Write a lineup plan: `players` first, then `games_players`, then reset the sequence of `players`.

        Parameters
        ----------
        plan : dict
            The plan returned by `lineups.build_lineup_plan`.
        game_id : int
            `id` in `teams_games` of the game, the only one whose rows are deleted.
        """
        players = models.Players()
        for row in plan['wp_ids'].itertuples():
            players.execute(f'UPDATE {players.table} SET "wp_id" = {int(row.wp_id)} WHERE "id" = {int(row.id)}')
        if len(plan['new_players']) > 0:
            self.write_frame(models.Players(), plan['new_players'])

        games_players = models.GamesPlayers()
        if len(plan['games_players']) > 0:
            self.write_frame(games_players, plan['games_players'])
        if len(plan['extra']) > 0:
            keys = ', '.join(f'({int(row.split)}, {int(row.num)})' for row in plan['extra'].itertuples())
            games_players.execute(f'DELETE FROM {games_players.table} WHERE "game_id" = {game_id} '
                                  f'AND ("split", "num") IN ({keys})')

        models.Players().reset_autokey()
