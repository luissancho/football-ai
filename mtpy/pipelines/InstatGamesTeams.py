from ast import literal_eval
import io
import numpy as np
import pandas as pd
from zipfile import ZipFile

from ..models.sources import football as sources
from ..models import football as models
from ..core.worker import Pipeline
from ..lib.utils import get_competition, get_competitions_teams


class InstatGamesTeams(Pipeline):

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

        self.source = sources.InstatGamesTeams()
        self.target = models.InstatGamesTeams()

        self.ckey = None
        self.day = None
        self.comp = None
        self.cteams = None
        self.cgames = None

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

    def fix_excel(self, xls):
        buffer = io.BytesIO(xls)

        with ZipFile(buffer, 'a') as fz:
            content = bytes(
                fz.read('xl/worksheets/sheet1.xml').decode('utf-8').replace('<v>INF</v>', '<v></v>'),
                'utf-8'
            )
            fz.writestr('xl/worksheets/sheet1.xml', content)

        return buffer.getvalue()

    def read_excel(self, xls):
        try:
            df = pd.read_excel(xls, sheet_name='MT')
        except Exception:
            xls = self.fix_excel(xls)
            df = pd.read_excel(xls, sheet_name='MT')

        cols_meta = ['date', 'match', 'key', 'tactics']
        cols_values = [col for col in self.source.meta.keys() if col not in cols_meta]

        df.columns = self.source.meta.keys()

        df[cols_meta] = df[cols_meta].astype(str).replace({'-': None})
        df[cols_values] = df[cols_values].replace(
            r'-+', '0', regex=True
        ).replace(
            r'[^0-9.]', '', regex=True
        ).replace(
            r'^\s*$', None, regex=True
        ).astype(float)

        df['date'] = pd.to_datetime(df.date).dt.floor('d')

        df = df[(df.date.notnull()) & (df[cols_values].sum(axis=1) > 0)]

        return df

    def setup_task(self, **kwargs):
        chunk = kwargs.get('chunk', None)
        if chunk is None:
            return self

        ckey = chunk.split('-')
        self.ckey = ckey[:4]
        self.day = int(ckey[4]) if len(ckey) > 4 else None

        self.comp = get_competition(self.ckey)
        self.cteams = get_competitions_teams(self.comp['id'])

        filters = [
            'competition_id = {}'.format(self.comp['id']),
            'score_home IS NOT NULL',
            'score_away IS NOT NULL'
        ]
        if self.day is not None:
            filters.append('day = {}'.format(self.day))

        self.cgames = models.InstatGames().get_results(query={
            'filters': filters
        }, formatted=True)

        return self

    def read_task(self, **kwargs):
        tournament_id, season_id = literal_eval(self.comp['instat_alias'])

        xls = self.app.instat_api.get_matches_report(tournament_id, season_id, self.day)

        self.data = self.read_excel(xls)

        return self

    def transform_task(self, **kwargs):
        if self.rows == 0:
            return self

        df = self.data

        df[[
            'team_home', 'score_home', 'score_away', 'team_away'
        ]] = df.match.str.extract(r'^(.+)\s+(\d+)\s+:\s+(\d+)\s+(.+)$')
        df['team_home'] = df['team_home'].apply(self.parse_team)
        df['team_away'] = df['team_away'].apply(self.parse_team)
        df['split'] = df.groupby([
            'date', 'team_home', 'team_away'
        ])['key'].cumcount()
        df['team'] = df.apply(lambda x: x.team_away if x.split > 0 else x.team_home, axis=1)

        teams_map = self.cteams.set_index('name').team_id

        df['competition_id'] = self.comp['id']
        df['team_home_id'] = df.team_home.map(teams_map)
        df['team_away_id'] = df.team_away.map(teams_map)
        df['team_id'] = df.team.map(teams_map)

        df = df.merge(
            self.cgames[['competition_id', 'team_home_id', 'team_away_id', 'game_id', 'day']],
            on=['competition_id', 'team_home_id', 'team_away_id'],
            how='left'
        )

        df = self.target.set_metrics(df)

        self.data = df[self.target.columns].sort_values(self.target.key)

        return self

    def remove_task(self, **kwargs):
        """
        Delete from the target table the rows of the competition of the chunk, or only those of its day when
        the chunk has one.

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
            'competition_id = {}'.format(self.comp['id'])
        ]
        if self.day is not None:
            filters.append('day = {}'.format(self.day))

        self.app.logger.debug('Delete...')
        self.target.execute('DELETE FROM {} WHERE {}'.format(self.target.table, ' AND '.join(filters)))

        return self
