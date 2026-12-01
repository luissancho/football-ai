from ast import literal_eval
import io
import json
import numpy as np
import pandas as pd
from zipfile import ZipFile

from ..models.sources import football as sources
from ..models import football as models
from ..core.worker import Pipeline
from ..lib.utils import get_competition, get_competitions_teams


class InstatPlayersFp(Pipeline):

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

        self.source = sources.InstatPlayersFp()
        self.target = models.InstatPlayersFp()

        self.ckey = None
        self.comp = None
        self.cteams = None
        self.countries = None
        self.positions = None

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

    def parse_country(self, x):
        if x is None:
            return 'Spain'

        cs = x.split(', ')

        if 'Spain' in cs:
            return 'Spain'

        return cs[0]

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

        cols_meta = [
            'num', 'name', 'position', 'country', 'team', 'national_team',
            'age', 'height', 'weight', 'foot', 'national_team_last', 'national_team_youth'
        ]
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

        df['team'] = df.team.apply(self.parse_team).fillna(df.national_team.apply(self.parse_team))
        df['num'] = df.num.astype(float)
        df['name'] = df.name.str.replace("'", '', regex=True)
        df['national_team_last'] = pd.to_datetime(df.national_team_last, format='%m.%y', errors='coerce')
        df['national_team_youth'] = pd.to_datetime(df.national_team_youth, format='%m.%y', errors='coerce')

        df = (
            df
            .loc[df[['team', 'num']].notnull().all(axis=1)]
            .sort_values('minutes')
            .groupby(['team', 'num'])
            .last()
            .sort_index()
            .reset_index()
        )

        return df

    def setup_task(self, **kwargs):
        """
        Load what the chunk needs: its competition and teams from the database, and the Instat dictionaries of countries and positions from `static/`.

        Parameters
        ----------
        kwargs : dict
            Task arguments; `chunk` is the key `tournament-season-level-group`. Without a chunk nothing is loaded.

        Returns
        -------
        Self
            The pipeline, so that tasks can be chained.
        """
        chunk = kwargs.get('chunk', None)
        if chunk is None:
            return self

        self.ckey = chunk.split('-')

        self.comp = get_competition(self.ckey)
        self.cteams = get_competitions_teams(self.comp['id'])

        self.countries = json.loads(self.app.fs.read('static/instat-countries.json'))
        self.positions = json.loads(self.app.fs.read('static/instat-positions.json'))

        return self

    def read_task(self, **kwargs):
        tournament_id, season_id = literal_eval(self.comp['instat_alias'])

        xls = self.app.instat_api.get_players_fp_report(tournament_id, season_id)

        self.data = self.read_excel(xls)

        return self

    def transform_task(self, **kwargs):
        if self.rows == 0:
            return self

        df = self.data

        df['competition_id'] = self.comp['id']
        df['team_id'] = df.team.map(self.cteams.set_index('name').team_id)

        df['player'] = df.name
        df['position'] = df['position'].str.lower().map(self.positions)
        df['country'] = df['country'].astype(str, errors='ignore').replace({
            'None': None, 'nan': None
        }).apply(self.parse_country).map(self.countries)
        df['foot'] = df['foot'].str.lower()

        df = self.target.set_metrics(df)

        self.data = df[self.target.columns].sort_values(self.target.key)

        return self

    def remove_task(self, **kwargs):
        """
        Delete from the target table the rows of the competition of the chunk.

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

        self.app.logger.debug('Delete...')
        self.target.execute('DELETE FROM {} WHERE {}'.format(self.target.table, ' AND '.join(filters)))

        return self
