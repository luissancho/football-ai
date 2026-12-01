from ast import literal_eval
import numpy as np

from ..models.sources import football as sources
from ..models import football as models
from ..core.worker import Pipeline
from ..lib.utils import get_competition, get_competitions_teams


class InstatGames(Pipeline):

    def __init__(self):
        super().__init__()

        self.pipes = {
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

        self.source = sources.InstatGames()
        self.target = models.InstatGames()

        self.ckey = None
        self.day = None
        self.comp = None
        self.cteams = None

    def get_chunks(self):
        competitions = models.Competitions().get_results(formatted=True)

        chunks = competitions[[
            'tournament', 'season', 'level', 'group'
        ]].astype(str).apply(list, axis=1).apply(lambda x: '-'.join(x)).tolist()

        return sorted(chunks)

    def parse_team(self, x):
        for t, m in self.cteams.set_index('name').instat_alias.items():
            if x in m:
                return t

        return np.nan

    def setup_task(self, **kwargs):
        chunk = kwargs.get('chunk', None)
        if chunk is None:
            return self

        ckey = chunk.split('-')
        self.ckey = ckey[:4]
        self.day = int(ckey[4])

        self.comp = get_competition(self.ckey)
        self.cteams = get_competitions_teams(self.comp['id'])

        return self

    def read_task(self, **kwargs):
        tournament_id, season_id = literal_eval(self.comp['instat_alias'])

        self.data = self.app.instat_api.get_matches_info(tournament_id, season_id, self.day)

        return self

    def transform_task(self, **kwargs):
        if self.rows == 0:
            return self

        df = self.data

        df = df.rename(columns={
            'm_id': 'game_id',
            'md': 'date',
            'tm1_id': 'instat_home_id',
            'tm2_id': 'instat_away_id'
        })

        teams_map = self.cteams.set_index('name').team_id

        df['competition_id'] = self.comp['id']
        df['day'] = self.day
        df['team_home_id'] = df.tm1_eng.apply(self.parse_team).map(teams_map)
        df['team_away_id'] = df.tm2_eng.apply(self.parse_team).map(teams_map)
        df['score_home'] = df.apply(lambda x: x.sc1 if x.status == 5 else np.nan, axis=1)
        df['score_away'] = df.apply(lambda x: x.sc2 if x.status == 5 else np.nan, axis=1)

        self.data = df[self.target.columns].sort_values(self.target.key)

        return self

    def remove_task(self, **kwargs):
        """
        Delete from the target table the games of the competition and day of the chunk.

        It needs the state left by `setup_task`.

        Parameters
        ----------
        kwargs : dict
            Task arguments passed by the pipeline run (`chunk`, `position`); not used here.

        Returns
        -------
        Self
            The pipeline, so that tasks can be chained.
        """
        filters = [
            'competition_id = {}'.format(self.comp['id']),
            'day = {}'.format(self.day)
        ]

        self.app.logger.debug('Delete...')
        self.target.execute('DELETE FROM {} WHERE {}'.format(self.target.table, ' AND '.join(filters)))

        return self
