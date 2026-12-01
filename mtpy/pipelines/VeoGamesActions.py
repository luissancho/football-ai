import pandas as pd
import re
from typing import NoReturn, Optional

from ..models.sources.football import VeoGamesActions as mSource
from ..models.football import VeoGamesActions as mTarget, TeamsGames
from ..core.worker import Pipeline

from ..lib import veo
from ..lib.utils import get_competition, get_competitions_teams


class VeoGamesActions(Pipeline):

    pipes = {
        'bulk': {
            'Setup': ['setup'],
            'Extract': ['read'],
            'Transform': ['transform'],
            'Load': ['insert']
        },
        'rebulk': {
            'Setup': ['setup'],
            'Extract': ['read'],
            'Transform': ['transform'],
            'Load': ['remove', 'upsert']
        },
        'remove': {
            'Setup': ['setup'],
            'Load': ['remove']
        }
    }

    source = mSource
    target = mTarget

    path = 'veo/{}-{}/{}/veo-events-{}-{}-{}-{}-{}-{}-{}-{}.csv'

    chunk_pattern = r'^[a-z]{2}-[0-9]{4}-[0-9]-[0-9]-[0-9]{2}-[a-z]{3}-[ha]-[a-z]{3}$'

    def __init__(self):
        super().__init__()

        self.ckey = None
        self.comp = None
        self.cteams = None
        self.cgame = None
        self.notes = []

    def fail(self, reason: str) -> NoReturn:
        """
        End the run as failed with a reason, before anything is deleted.

        Parameters
        ----------
        reason : str
            Explanation shown in the run summary, in Spanish.
        """
        self.end({'status': 'failed', 'reason': reason})

    def summary(self, chunk, **kwargs) -> Optional[str]:
        """
        Give the summary line of a run that ended as failed, so that `pipeline.py` prints its reason.

        `Pipeline.run` calls this hook only when the run left a result and no line of its own.

        Parameters
        ----------
        chunk : str, optional
            Chunk of the run.
        kwargs : dict
            The other arguments of the run; not used here.

        Returns
        -------
        str or None
            `'<chunk>: fallido (<reason>)'` for a failed run; `None` otherwise.
        """
        if isinstance(self.result, dict) and self.result.get('status') == 'failed':
            return '{}: fallido ({})'.format(chunk, self.result.get('reason'))

        return None

    def get_chunks(self) -> list[str]:
        """
        List the chunks that have an events file under `veo/`.

        Events are the files `veo/<tournament>-<season>/<TEAM>/veo-events-<chunk>.csv`; other files next to them
        (such as the video) are ignored.

        Returns
        -------
        list[str]
            Sorted chunk keys, as `tournament-season-level-group-day-team-loc-rival`.
        """
        chunks = []

        if not self.app.fs.exists('veo'):
            return chunks

        for key in [i for i in self.app.fs.listdir('veo') if re.search(r'^[a-z]{2}-[0-9]{4}$', i)]:
            for code in [i for i in self.app.fs.listdir('veo/{}'.format(key)) if re.search(r'^[A-Z]{3}$', i)]:
                for i in self.app.fs.listdir('veo/{}/{}'.format(key, code)):
                    regex = re.search(
                        r'^veo-events-([a-z]{2}-[0-9]{4}-[0-9]{1}-[0-9]{1}-[0-9]{2}-[a-z]{3}-[a-z]{1}-[a-z]{3}).csv$', i
                    )
                    if regex:
                        chunks.append(regex.group(1))

        return sorted(chunks)

    def setup_task(self, **kwargs) -> 'VeoGamesActions':
        """
        Look up in the database the competition, teams and game of the chunk.

        The game is found by competition, team and day. A chunk written wrongly, an unknown competition or team, or
        a game that is not in `teams_games` ends the run as failed, before anything is read or deleted.

        Parameters
        ----------
        kwargs : dict
            Task arguments passed by the pipeline run; `chunk` is
            `<tournament>-<season>-<level>-<group>-<day>-<team>-<h|a>-<rival>`.

        Returns
        -------
        Self
            The pipeline, so that tasks can be chained.
        """
        chunk = kwargs.get('chunk', None)

        if chunk is None:
            return self

        self.notes = []

        if not re.search(self.chunk_pattern, chunk):
            self.fail(
                'El chunk {} no tiene la forma <torneo>-<temporada>-<nivel>-<grupo>-<jornada>-<equipo>-<h|a>-<rival>'.format(chunk)
            )

        ckey = chunk.split('-')
        self.ckey = ckey[:4]
        day, team, _, _ = ckey[4:]
        competition = '-'.join(self.ckey)

        self.comp = get_competition(self.ckey)

        if not self.comp:
            self.fail('No existe la competición {}'.format(competition))

        self.cteams = get_competitions_teams(self.comp['id'])
        codes = self.cteams.set_index('code').team_id

        if team.upper() not in codes.index:
            self.fail('{} no está entre los equipos de {}'.format(team.upper(), competition))

        self.cgame = TeamsGames().get_row(query={
            'filters': [
                'competition_id = {}'.format(self.comp['id']),
                'team_id = {}'.format(codes.loc[team.upper()]),
                'day = {}'.format(day)
            ]
        })

        if not self.cgame:
            self.fail('No hay partido de {} en la jornada {} de {} en teams_games'.format(
                team.upper(), int(day), competition
            ))

        return self

    def read_task(self, **kwargs) -> 'VeoGamesActions':
        """
        Read the events file of the game found by `setup_task`.

        The file name is rebuilt from the game stored in the database (day, location and rival), not copied from
        the chunk: `veo/<tournament>-<season>/<TEAM>/veo-events-<chunk>.csv`. When it does not exist, is empty or is
        not a well-formed CSV, or cannot be trusted (`veo.parse_source`), the run ends as failed. The columns of the file that are not in the
        source model are kept in `self.notes`, since the extract stage drops them from the data.

        Parameters
        ----------
        kwargs : dict
            Task arguments passed by the pipeline run (`chunk`, `position`); not used here.

        Returns
        -------
        Self
            The pipeline, so that tasks can be chained.
        """
        tournament, season, level, group = self.ckey
        day = '{:02d}'.format(int(self.cgame['day']))
        loc = self.cgame['loc'][0]
        codes = self.cteams.set_index('team_id').code
        team = codes.loc[self.cgame['team_id']].lower()
        rival = codes.loc[self.cgame['team_rival_id']].lower()

        path = self.path.format(
            tournament, season, team.upper(), tournament, season, level, group, day, team, loc, rival
        )

        if not self.app.fs.exists(path):
            self.fail(
                'No existe el fichero {}, que es el nombre que corresponde al partido de la base de datos'.format(path)
            )

        try:
            raw = pd.read_csv('{}/{}'.format(self.app.fspath, path), encoding='utf-8-sig')
        except (pd.errors.EmptyDataError, pd.errors.ParserError) as error:
            self.fail('No se puede leer el fichero {} como CSV: {}'.format(path, error))

        try:
            self.data, extra = veo.parse_source(raw)
        except veo.VeoError as error:
            self.fail(str(error))

        self.notes = extra

        return self

    def transform_task(self, **kwargs) -> 'VeoGamesActions':
        """
        Translate the rows of the file into actions and write the run summary.

        The summary (`self.line`) has the number of actions and then only the warnings that have something to say:
        new columns, event types that are not among `veo.KNOWN_ACTIONS`, shot outcomes other than `goal`, and goals
        in the file that disagree with the score in `teams_games`.

        Parameters
        ----------
        kwargs : dict
            Task arguments passed by the pipeline run (`chunk`, `position`).

        Returns
        -------
        Self
            The pipeline, so that tasks can be chained.
        """
        names = self.cteams.set_index('team_id').name.to_dict()

        try:
            actions = veo.build_actions(self.data, self.cgame, names)
        except veo.VeoError as error:
            self.fail(str(error))

        self.data = actions

        chunk = kwargs.get('chunk', None)
        lines = ['{}: {} acciones de Veo'.format(chunk, len(actions))]

        if self.notes:
            lines.append('Aviso: columnas nuevas en el fichero: {}'.format(', '.join(self.notes)))

        unknown = sorted(set(actions['action'].dropna()) - set(veo.KNOWN_ACTIONS))
        if unknown:
            lines.append('Aviso: tipos de evento no reconocidos: {}'.format(', '.join(unknown)))

        outcomes = sorted(set(actions['shot_outcome'].dropna()) - {'goal'})
        if outcomes:
            lines.append('Aviso: desenlaces de tiro no reconocidos: {}'.format(', '.join(outcomes)))

        score_team, score_rival = self.cgame.get('score_team'), self.cgame.get('score_rival')
        if pd.notna(score_team) and pd.notna(score_rival):
            goals = actions[actions['action'] == 'goal']['team_id']
            own = int((goals == self.cgame['team_id']).sum())
            rival = int((goals == self.cgame['team_rival_id']).sum())
            if (own, rival) != (int(score_team), int(score_rival)):
                lines.append('Aviso: goles en el fichero {}-{}, marcador en teams_games {}-{}'.format(
                    own, rival, int(score_team), int(score_rival)
                ))

        self.line = lines

        return self

    def remove_task(self, **kwargs) -> 'VeoGamesActions':
        """
        Delete the rows of the game from the target table.

        Parameters
        ----------
        kwargs : dict
            Task arguments passed by the pipeline run; not used here.

        Returns
        -------
        Self
            The pipeline, so that tasks can be chained.
        """
        filters = [
            'competition_id = {}'.format(self.cgame['competition_id']),
            'day = {}'.format(self.cgame['day']),
            'game_id = {}'.format(self.cgame['id'])
        ]

        self.app.logger.debug('Delete...')
        self.target.execute('DELETE FROM {} WHERE {}'.format(self.target.table, ' AND '.join(filters)))

        return self
