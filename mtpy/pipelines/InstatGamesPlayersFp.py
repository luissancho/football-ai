import io
import json
import numpy as np
import pandas as pd
import re
from zipfile import ZipFile

from ..models.sources import football as sources
from ..models import football as models
from ..core.worker import Pipeline
from ..lib.utils import get_competition, get_competitions_teams


class InstatGamesPlayersFp(Pipeline):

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

        self.source = sources.InstatGamesPlayersFp()
        self.target = models.InstatGamesPlayersFp()

        self.ckey = None
        self.comp = None
        self.cteams = None
        self.cgame = None
        self.positions = None
        self.n_start = 10

    def get_chunks(self):
        """
        List the chunks that have a game report under `instat/`.

        Reports are the files `instat/<tournament>-<season>/games/instat-game-<chunk>-fp.xlsx`.

        Returns
        -------
        list[str]
            Sorted chunk keys, as `tournament-season-level-group-day-home-away`.
        """
        items = self.app.fs.listdir('instat')
        keys = [i for i in items if re.search(r'^[a-z]{2}-[0-9]{4}$', i)]

        chunks = []

        for key in keys:
            items = self.app.fs.listdir('instat/{}/games'.format(key))
            for i in items:
                regex = re.search(r'^instat-game-([a-z]{2}-[0-9]{4}-[0-9]{1}-[0-9]{1}-[0-9]{2}-[a-z]{3}-[a-z]{3})-fp.xlsx', i)
                if regex:
                    chunks.append(regex.group(1))

        return sorted(chunks)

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
        doc = pd.ExcelFile(xls)

        nums = [None, None]
        names = [None, None]
        ds = [None, None]

        alias_home = re.search(r'^(.+)\.', doc.sheet_names[0]).group(1)

        for s in doc.sheet_names:
            if 'MT' in s:
                d = doc.parse(s)
                i = 0 if alias_home in s else 1

                if nums[i] is None:
                    nums[i] = d[d.columns[0]].str.extract(r'^([0-9]+)', expand=False)
                if names[i] is None:
                    names[i] = d[d.columns[0]].str.extract(r'^[0-9]+\.\s?(.*)$', expand=False)

                ds[i] = pd.concat([
                    ds[i],
                    d[d.columns[1:]]
                ], axis=1)

        for i in np.arange(2):
            ds[i]['split'] = i
            ds[i]['num'] = nums[i].astype(float).values
            ds[i]['name'] = names[i].values

        cols_meta = ['split', 'num', 'name', 'position']
        cols_values = [col for col in self.source.meta.keys() if col not in cols_meta]

        df = pd.concat(ds)
        df = df[list(df.columns[-3:]) + list(df.columns[:-3])]
        df.columns = self.source.meta.keys()

        df[cols_meta] = df[cols_meta].astype(str).replace({'-': None})
        df[cols_values] = df[cols_values].replace(
            r'-+', '0', regex=True
        ).replace(
            r'[^0-9.]', '', regex=True
        ).replace(
            r'^\s*$', None, regex=True
        ).astype(float)

        return df

    def setup_task(self, **kwargs):
        """
        Load what the chunk needs: its competition, teams and game from the database, and the Instat dictionary of positions from `static/`.

        Parameters
        ----------
        kwargs : dict
            Task arguments; `chunk` is the key `tournament-season-level-group-day-home-away`. Without a chunk nothing is loaded.

        Returns
        -------
        Self
            The pipeline, so that tasks can be chained.
        """
        chunk = kwargs.get('chunk', None)
        if chunk is None:
            return self

        ckey = chunk.split('-')
        self.ckey = ckey[:4]
        day, team_home, team_away = ckey[4:]

        self.comp = get_competition(self.ckey)
        self.cteams = get_competitions_teams(self.comp['id'])

        team_home_id = self.cteams.set_index('code').team_id.loc[team_home.upper()]
        team_away_id = self.cteams.set_index('code').team_id.loc[team_away.upper()]

        self.cgame = models.InstatGames().get_row(query={
            'filters': [
                'competition_id = {}'.format(self.comp['id']),
                'day = {}'.format(day),
                'team_home_id = {}'.format(team_home_id),
                'team_away_id = {}'.format(team_away_id)
            ]
        })

        self.positions = json.loads(self.app.fs.read('static/instat-positions.json'))

        return self

    def read_task(self, **kwargs):
        xls = self.app.instat_api.get_game_players_fp_report(
            self.cgame['game_id'], [self.cgame['instat_home_id'], self.cgame['instat_away_id']]
        )

        self.data = self.read_excel(xls)

        return self

    def transform_task(self, **kwargs):
        if self.rows == 0:
            return self

        df = self.data

        df['player'] = df.name
        df['position'] = df['position'].str.lower().map(self.positions)

        df['played'] = (df['minutes'] > 0).astype(float)
        df['started'] = (df.groupby('split').cumcount() < self.n_start).astype(float)

        df['competition_id'] = self.cgame['competition_id']
        df['day'] = self.cgame['day']
        df['game_id'] = self.cgame['game_id']
        df['team_id'] = df.split.map({
            0: self.cgame['team_home_id'],
            1: self.cgame['team_away_id']
        })

        df = self.target.set_metrics(df)

        self.data = df[self.target.columns].sort_values(self.target.key)

        return self

    def remove_task(self, **kwargs):
        """
        Delete from the target table the rows of the game of the chunk.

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
            'competition_id = {}'.format(self.cgame['competition_id']),
            'day = {}'.format(self.cgame['day']),
            'game_id = {}'.format(self.cgame['game_id'])
        ]

        self.app.logger.debug('Delete...')
        self.target.execute('DELETE FROM {} WHERE {}'.format(self.target.table, ' AND '.join(filters)))

        return self
