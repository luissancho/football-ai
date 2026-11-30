import numpy as np
import pandas as pd
import re
import xlrd

from ..models.sources.football import CatapultSessions as mSource
from ..models.football import CatapultSessions as mTarget, Players, TeamsGames
from ..core.worker import Pipeline

from ..lib.utils import get_competition, get_competitions_teams


class CatapultSessions(Pipeline):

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

    path = 'football/catapult/{}-{}/{}/catapult-session-{}-{}-{}-{}-{}-{}-{}-{}.csv'

    def __init__(self):
        super().__init__()

        self.ckey = None
        self.comp = None
        self.cteams = None
        self.cgame = None
        self.cplayers = None

    def parse_player(self, x):
        for p, m in self.cplayers.set_index('id').catapult_alias.items():
            if m is not None and x in m:
                return p

        return x

    def get_chunks(self):
        items = self.app.fs.listdir('football/catapult')
        keys = [i for i in items if re.search(r'^[a-z]{2}-[0-9]{4}$', i)]

        chunks = []

        for key in keys:
            items = self.app.fs.listdir('football/catapult/{}'.format(key))
            codes = [i for i in items if re.search(r'^[A-Z]{3}$', i)]
            for code in codes:
                items = self.app.fs.listdir('football/catapult/{}/{}'.format(key, code))
                for i in items:
                    regex = re.search(r'^catapult-session-([a-z]{2}-[0-9]{4}-[0-9]{1}-[0-9]{1}-[0-9]{2}-[a-z]{3}-[a-z]{1}-[a-z]{3}).csv', i)
                    if regex:
                        chunks.append(regex.group(1))

        return sorted(chunks)

    def read_csv(self, path):
        if not self.app.fs.exists(path):
            return self.source.build_df()

        df = pd.read_csv('{}/{}'.format(self.app.fspath, path), quoting=3).replace({'"': ''}, regex=True)

        if 'Max Deceleration (m/s/s)' not in df.columns:
            df[[
                'Max Deceleration (m/s/s)', 'Max Acceleration (m/s/s)'
            ]] = np.nan
            df = df[list(df.columns[:21]) + [
                'Max Deceleration (m/s/s)', 'Max Acceleration (m/s/s)'
            ] + list(df.columns[21:-2])]

        df.columns = self.source.meta.keys()

        df[[
            'date', 'split_start_time', 'split_end_time'
        ]] = df[[
            'date', 'split_start_time', 'split_end_time'
        ]].astype(float).applymap(xlrd.xldate_as_datetime, datemode=0)

        return df

    def setup_task(self, **kwargs):
        chunk = kwargs.get('chunk', None)

        if chunk is None:
            return self

        ckey = chunk.split('-')
        self.ckey = ckey[:4]
        day, team, _, _ = ckey[4:]

        self.comp = get_competition(self.ckey)
        self.cteams = get_competitions_teams(self.comp['id'])

        team_id = self.cteams.set_index('code').team_id.loc[team.upper()]
        self.cgame = TeamsGames().get_row(query={
            'filters': [
                'competition_id = {}'.format(self.comp['id']),
                'team_id = {}'.format(team_id),
                'day = {}'.format(day)
            ]
        })
        self.cplayers = Players().get_results(query={
            'columns': [
                'id', 'name', 'code', 'catapult_alias'
            ],
            'filters': [
                'catapult_alias IS NOT NULL'
            ]
        })

        return self

    def read_task(self, **kwargs):
        tournament, season, level, group = self.ckey
        day = self.cgame['day']
        loc = self.cgame['loc'][0]
        team = self.cteams.set_index('team_id').code.loc[self.cgame['team_id']].lower()
        rival = self.cteams.set_index('team_id').code.loc[self.cgame['team_rival_id']].lower()

        path = self.path.format(tournament, season, team, tournament, season, level, group, day, team, loc, rival)

        self.data = self.read_csv(path)

        return self

    def transform_task(self, **kwargs):
        if self.rows == 0:
            return self

        df = self.data

        df['split'] = df.split.map({
            'all': 0,
            '1st.half': 1,
            'Split 1': 1,
            'Separar 1': 1,
            '2nd.half': 2,
            'Split 2': 2,
            'Separar 2': 2
        })
        df['played'] = [1 if x > 0 else 0 for x in df.time]
        df['distance_sprint'] = df.distance_sprint / 1000

        df['competition_id'] = self.cgame['competition_id']
        df['day'] = self.cgame['day']
        df['game_id'] = self.cgame['id']
        df['team_id'] = self.cgame['team_id']
        df['player_id'] = df.player.apply(self.parse_player)

        df = df[(df.split.notnull()) & (df.time > 0)].sort_values(self.target.key)

        self.data = df[self.target.columns].sort_values(self.target.key)

        return self

    def remove_task(self, **kwargs):
        filters = [
            'competition_id = {}'.format(self.cgame['competition_id']),
            'day = {}'.format(self.cgame['day']),
            'game_id = {}'.format(self.cgame['id']),
            'team_id = {}'.format(self.cgame['team_id'])
        ]

        self.app.logger.debug('Delete...')
        self.target.execute('DELETE FROM {} WHERE {}'.format(self.target.table, ' AND '.join(filters)))

        return self
