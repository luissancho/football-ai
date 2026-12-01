import json
from lxml import etree, html
import numpy as np
import pandas as pd
import re
import requests
import sys

from ..core.app import App
from ..core.data import Model
from ..core.utils import helpers, strings
from ..models.sources import football as sources
from ..models import football as models
from . import utils


class InstatApi(object):

    def __init__(self, params):
        self.auth_token = None

        self.params = params

    def connected(self):
        return True if self.auth_token is not None else False

    def connect(self, force=False):
        if self.connected():
            if force:
                self.disconnect()
            else:
                return self

        self.auth_token = self.login()

        return self

    def disconnect(self):
        if self.connected():
            self.auth_token = None

        return self

    def login(self):
        requests.request(
            'OPTIONS',
            'https://api-football.instatscout.com/data',
            headers={
                'Origin': 'https://football.instatscout.com',
                'Access-Control-Request-Headers': 'content-type,x-auth-token',
                'Access-Control-Request-Method': 'POST'
            }
        )

        r = requests.request(
            'POST',
            'https://api-football.instatscout.com/users/login',
            headers={
                'content-type': 'application/json; charset=utf-8'
            },
            data=json.dumps({
                'user': self.params['credentials']
            })
        )

        return r.json()['user']['token']

    def get_rounds_map(self, tournament_id, season_id):
        self.connect()

        r = requests.request(
            'POST',
            'https://api-football.instatscout.com/data',
            headers={
                'content-type': 'application/json; charset=utf-8',
                'x-auth-token': self.auth_token
            },
            data=json.dumps({
                'params': {
                    '_p_tournament_id': int(tournament_id),
                    '_p_season_id': int(season_id)
                },
                'proc': 'scout_tournament_round_list'
            })
        )

        ds = pd.Series({
            int(row['ord']): int(row['round_id'])
            for row in r.json()['data'][0]['scout_tournament_round_list']
            if int(row['ord']) > 0
        }).sort_index()

        return ds

    def get_matches_info(self, tournament_id, season_id, round_id):
        self.connect()

        rounds_map = self.get_rounds_map(tournament_id, season_id)

        r = requests.request(
            'POST',
            'https://api-football.instatscout.com/data',
            headers={
                'content-type': 'application/json; charset=utf-8',
                'x-auth-token': self.auth_token
            },
            data=json.dumps({
                'params': {
                    '_p_tournament_id': int(tournament_id),
                    '_p_season_id': int(season_id),
                    '_p_round_id': int(rounds_map[int(round_id)])
                },
                'proc': 'scout_overview_tournament_matches'
            })
        )

        df = pd.DataFrame.from_dict(
            r.json()['data'][0]['scout_overview_tournament_matches'],
            orient='columns'
        )

        return df

    def get_matches_stats(self, tournament_id, season_id, round_id):
        self.connect()

        rounds_map = self.get_rounds_map(tournament_id, season_id)

        r = requests.request(
            'POST',
            'https://api-football.instatscout.com/data',
            headers={
                'content-type': 'application/json; charset=utf-8',
                'x-auth-token': self.auth_token
            },
            data=json.dumps({
                'params': {
                    '_p_tournament_id': int(tournament_id),
                    '_p_season_id': int(season_id),
                    '_p_round_id': int(rounds_map[int(round_id)])
                },
                'proc': 'scout_tournament_matches_stat'
            })
        )

        df = pd.DataFrame.from_dict([
            {
                k: v for k, v in row.items() if k in [
                    'f_match', 'match_date', 'match_status', 'home_match', 'win_lose', 'name_ru', 'name_en',
                    'name_opponent_ru', 'name_opponent_en', 'score', 'opponent_score', 'team_id', 'opp_team_id'
                ]
            }
            for row in r.json()['data'][0]['scout_tournament_matches_stat']
        ], orient='columns')

        return df

    def get_matches_report(self, tournament_id, season_id, round_id=None):
        self.connect()

        if round_id is not None:
            rounds_map = self.get_rounds_map(tournament_id, season_id)

        r = requests.request(
            'POST',
            'https://api-football.instatscout.com/report/tables_report',
            headers={
                'content-type': 'text/plain; charset=utf-8',
                'x-auth-token': self.auth_token
            },
            data=json.dumps({
                'uri': 'request_tournament_matches_scout',
                'params': {
                    'lang_id': 'en',
                    'matches': [],
                    'tournament_id': int(tournament_id),
                    'season_id': int(season_id),
                    'round_id': int(rounds_map[int(round_id)]) if round_id is not None else None,
                    'type': 'xls',
                    'show_team_stat': True,
                    'total': True,
                    'tables': [{
                        'name': 'MT',
                        'stat_type': 1,
                        'params': [
                            452, -18, 570, 510, 513, 13, 32, 33, 500, 51, 52, 4, 39, 254, 61, 49, 257, 105, 106, 258,
                            3, 2, 255, 40, 178, 395, 396, 397, 250, 251, 252, 345, 346, 436, 348, 349, 437, 36, 42,
                            249, 45, 46, 256, 43, 24, 261, 323, 56, 830, 840, 841, 845, 846, 831, 842, 843, 844,
                            277, 321, 318, 319, 557, 555, 558, 839, 875, 874, 868, 869, 870, 871, 872, 873, -2,
                            0, -12, 351, 453, 454, 455, 247, 287, 386, 273, 288, 388, 274, 289, 387, 244, 285, 384,
                            245, 276, 383, 246, 286, 385, 428, 429, 876, 642, 427, 644, 641, 643, 645, 120,
                            481, 482, 497, 498, 499
                        ]
                    }]
                }
            })
        )

        return r.content

    def get_teams_report(self, tournament_id, season_id):
        self.connect()

        r = requests.request(
            'POST',
            'https://api-football.instatscout.com/report/tables_report',
            headers={
                'content-type': 'text/plain; charset=utf-8',
                'x-auth-token': self.auth_token
            },
            data=json.dumps({
                'uri': 'request_tournament_stat_scout',
                'params': {
                    'lang_id': 'en',
                    'tournament_id': int(tournament_id),
                    'season_id': int(season_id),
                    'round_id': None,
                    'type': 'xls',
                    'tables': [{
                        'name': 'MT',
                        'sortby': None,
                        'aggr_view': 1,
                        'params': [
                            452, -18, 570, 510, 513, 13, 32, 33, 500, 51, 52, 4, 39, 254, 61, 49, 257, 105, 106, 258,
                            3, 2, 255, 40, 178, 395, 396, 397, 250, 251, 252, 345, 346, 436, 348, 349, 437, 36, 42,
                            249, 45, 46, 256, 43, 24, 261, 323, 56, 830, 840, 841, 845, 846, 831, 842, 843, 844,
                            277, 321, 318, 319, 557, 555, 558, 839, 875, 874, 868, 869, 870, 871, 872, 873, -2,
                            0, -12, 351, 453, 454, 455, 247, 287, 386, 273, 288, 388, 274, 289, 387, 244, 285, 384,
                            245, 276, 383, 246, 286, 385, 428, 429, 876, 642, 427, 644, 641, 643, 645, 120,
                            481, 482, 497, 498, 499
                        ]
                    }]
                }
            })
        )

        return r.content

    def get_players_fp_report(self, tournament_id, season_id):
        self.connect()

        r = requests.request(
            'POST',
            'https://api-football.instatscout.com/report/tables_report',
            headers={
                'content-type': 'text/plain; charset=utf-8',
                'x-auth-token': self.auth_token
            },
            data=json.dumps({
                'uri': 'request_tournament_players_scout',
                'params': {
                    'lang_id': 'en',
                    'tournament_id': int(tournament_id),
                    'season_id': int(season_id),
                    'round_id': None,
                    'is_gk': 0,
                    'type': 'xls',
                    'tables': [{
                        'name': 'MT',
                        'sortby': None,
                        'aggr_view': 1,
                        'params': [
                            0, 527, 957, 511, 512, 513, 514, 497, 508, 439, 437, 440, 436, 13, 22, 51, 509, 510,
                            4, 39, 260, 61, 49, 266, 105, 106, 341, 516, 515, 517, 3, 2, 258, 40, 178, 357, 358,
                            359, 288, 323, 316, 317, 963, 1002, 964, 1018, 1003, 998, 999, 1000, 1001, 1019, 277,
                            278, 279, 326, 327, 389, 329, 330, 390, 36, 42, 263, 45, 46, 264, 280, 281, 265, 298,
                            56, 870, 871, 872, 873, 874, 875, 876, 996, 997
                        ]
                    }]
                }
            })
        )

        return r.content

    def get_players_gk_report(self, tournament_id, season_id):
        self.connect()

        r = requests.request(
            'POST',
            'https://api-football.instatscout.com/report/tables_report',
            headers={
                'content-type': 'text/plain; charset=utf-8',
                'x-auth-token': self.auth_token
            },
            data=json.dumps({
                'uri': 'request_tournament_players_scout',
                'params': {
                    'lang_id': 'en',
                    'tournament_id': int(tournament_id),
                    'season_id': int(season_id),
                    'round_id': None,
                    'is_gk': 1,
                    'type': 'xls',
                    'tables': [{
                        'name': 'MT',
                        'sortby': None,
                        'aggr_view': 1,
                        'params': [
                            0, 527, 511, 374, 57, 779, 59, 58, 371, 26, 54, 55, 372, 3, 2, 258, 40, 178, 13,
                            825, 826, 827, 837, 838, 839, 813, 814, 815, 37, 109, 843, 110, 111, 844, 112,
                            113, 845, 1004, 1005, 1006, 1007, 1017, 781, 782, 791, 792, 784, 785, 793, 794,
                            787, 788, 795, 796, 798, 801, 803, 804, 807, 809, 810, 812, 1121, 1122, 1123, 857,
                            858, 859, 1124, 1125, 1126, 1127, 1128, 1129, 1130, 1131, 1132, 521, 520, 519, 522,
                            870, 871, 872, 873, 874, 875, 876, 996, 997
                        ]
                    }]
                }
            })
        )

        return r.content

    def get_game_players_fp_report(self, match_id, team_ids):
        self.connect()

        r = requests.request(
            'POST',
            'https://api-football.instatscout.com/report/tables_report',
            headers={
                'content-type': 'text/plain; charset=utf-8',
                'x-auth-token': self.auth_token
            },
            data=json.dumps({
                'uri': 'request_match_stat_scout_new',
                'params': {
                    'lang_id': 'en',
                    'is_gk': 0,
                    'matches': [int(match_id)],
                    'teams': [int(team_ids[0]), int(team_ids[1])],
                    'type': 'xls',
                    'tables': [{
                        'name': 'MT',
                        'params': [
                            0, -1, 957, 25, 64, 439, 437, 440, 436, 13, 22, 32, 33, 51, 4, 39, 260, 61, 49, 266,
                            105, 106, 341, 3, 2, 258, 40, 178, 357, 358, 359, 288, 323, 316, 317, 963, 1002, 964,
                            1018, 1003, 998, 999, 1000, 1001, 1019, 277, 278, 279, 326, 327, 389, 329, 330, 390,
                            36, 42, 263, 45, 46, 264, 280, 281, 265, 298, 56
                        ]
                    }]
                }
            })
        )

        return r.content

    def get_game_players_gk_report(self, match_id, team_ids):
        self.connect()

        r = requests.request(
            'POST',
            'https://api-football.instatscout.com/report/tables_report',
            headers={
                'content-type': 'text/plain; charset=utf-8',
                'x-auth-token': self.auth_token
            },
            data=json.dumps({
                'uri': 'request_match_stat_scout_new',
                'params': {
                    'lang_id': 'en',
                    'is_gk': 1,
                    'matches': [int(match_id)],
                    'teams': [int(team_ids[0]), int(team_ids[1])],
                    'type': 'xls',
                    'tables': [{
                        'name': 'MT',
                        'params': [
                            0, -1, 374, 57, 779, 59, 58, 371, 26, 888, 877, 884, 887, 3, 2, 258, 40, 178, 32, 33,
                            13, 825, 826, 827, 837, 838, 839, 813, 814, 815, 37, 109, 843, 110, 111, 844, 112, 113,
                            845, 781, 782, 791, 792, 784, 785, 793, 794, 787, 788, 795, 796, 798, 801, 803, 804,
                            807, 809, 810, 812, 1121, 1122, 1123, 857, 858, 859, 1124, 1125, 1126, 1127, 1128, 1129,
                            1130, 1131, 1132, 521, 520, 519, 522, 1004, 1005, 1006, 1007, 1017
                        ]
                    }]
                }
            })
        )

        return r.content

    def get_game_video_params(self, match_id):
        self.connect()

        r = requests.request(
            'POST',
            'https://api-football.instatscout.com/video/playlist',
            headers={
                'content-type': 'application/json; charset=utf-8',
                'x-auth-token': self.auth_token
            },
            data=json.dumps({
                'lang': 'en',
                'match_id': match_id,
                'playlist_subtitle': 'Full match',
                'playlist_title': 'Instat',
                'playlist_type': 'full_match'
            })
        )

        gc_url = r.json()['link']
        gc_token = gc_url.split('&')[-1].split('=')[-1]

        r = requests.request(
            'GET',
            gc_url,
            headers={
                'Origin': 'https://new.instatscout.com',
                'content-type': 'text/html; charset=utf-8',
                'Cookie': 'token={}'.format(gc_token)
            }
        )

        result = html.fromstring(r.content)
        csrf_token = result.xpath("//meta[@name='csrf-token']/@content")[0]
        gc_session = re.search(r'_goalcenter_session=([^;]*);', r.headers['Set-Cookie']).group(1)

        return gc_token, gc_session, csrf_token

    def get_game_sequences_report(self, match_id):
        gc_token, gc_session, csrf_token = self.get_game_video_params(match_id)

        r = requests.request(
            'POST',
            'https://new.instatscout.com/api/local/xml_reports/episodes',
            headers={
                'Origin': 'https://new.instatscout.com',
                'content-type': 'application/x-www-form-urlencoded; charset=utf-8',
                'X-CSRF-Token': csrf_token,
                'Cookie': 'token={}; _goalcenter_session={}'.format(gc_token, gc_session)
            },
            params={
                'mode': 'ball_in_game',
                'matchId': match_id,
                'langId': 1,
                'videoTitle': 'Instat Game'
            }
        )

        pdf_token = r.json()['token']

        r = requests.request(
            'GET',
            'https://new.instatscout.com/api/local/reports/get_pdf?token={}'.format(pdf_token),
            headers={
                'content-type': 'application/xml; charset=UTF-8',
                'Cookie': 'token={}; _goalcenter_session={}'.format(gc_token, gc_session)
            }
        )

        return r.content

    def get_game_actions_report(self, match_id):
        gc_token, gc_session, csrf_token = self.get_game_video_params(match_id)

        actions = [
            'AccuratePass', 'InaccuratePass', 'Assist', 'AccurateSharpPass', 'InaccurateSharpPass',
            'AccurateCross', 'InaccurateCross', 'DribbleSuccess', 'DribbleFail', 'TackleSuccess', 'TackleFail',
            'Shot', 'Goal', 'OwnGoal', 'GoalConceded', 'ShotOnTarget', 'ShotOnTargetSaved', 'ShotWide', 'ShotAtBar',
            'ShotWideConceded', 'ChallengeSuccess', 'ChallengeFail', 'AirChallengeSuccess', 'AirChallengeFail',
            'Pickup', 'PickupInAttack', 'Interception', 'InterceptionInAttack', 'LostBall', 'LostBallInDefense',
            'Fouls', 'Offsides', 'BadBallControl', 'GkChallengeSuccess', 'GkChallengeFail', 'GkSave',
            'GraveMistakes', 'GoalMistake', 'NotForcedMistake', 'DribbleMovementWithTheBall', 'Penalty',
            'SharpingPassAccurate', 'SharpingPassInaccurate', 'PassIntoTheBox', 'AttackPositional',
            'CounterAttack', 'AttackCorner', 'AttackFreeKick', 'AttackPenalty', 'AttackThrowIn', 'GoalKicks'
        ]

        r = requests.request(
            'POST',
            'https://new.instatscout.com/api/local/xml_reports/episodes',
            headers={
                'Origin': 'https://new.instatscout.com',
                'content-type': 'application/x-www-form-urlencoded; charset=utf-8',
                'X-CSRF-Token': csrf_token,
                'Cookie': 'token={}; _goalcenter_session={}'.format(gc_token, gc_session)
            },
            params={
                'mode': 'players',
                'download-full-match': 'on',
                'playersActions': actions,
                'matchId': match_id,
                'langId': 1,
                'videoTitle': 'Instat Game'
            }
        )

        pdf_token = r.json()['token']

        r = requests.request(
            'GET',
            'https://new.instatscout.com/api/local/reports/get_pdf?token={}'.format(pdf_token),
            headers={
                'content-type': 'application/xml; charset=UTF-8',
                'Cookie': 'token={}; _goalcenter_session={}'.format(gc_token, gc_session)
            }
        )

        return r.content


class InstatGamesEvents(object):
    def __init__(self, verbose=0):
        self.verbose = verbose

        self._sequences = pd.DataFrame()
        self._actions = pd.DataFrame()
        self._events = pd.DataFrame()
        self._plays = pd.DataFrame()
        self._timeline = pd.DataFrame()

        self.attack_keys = [
            'attacks_positional', 'attacks_counter',
            'attacks_free_kick', 'attacks_corner', 'attacks_throwin', 'attacks_penalty'
        ]
        self.event_type_keys = {
            'shot': ['shots', 'goals'],
            'pass': ['assists', 'passes_ok', 'passes_ko'],
            'foul': ['fouls_made', 'offsides'],
            'duel': ['duels_ok', 'dribbles', 'dribbles_ok'],
            'interception': ['interceptions'],
            'pickup': ['pickups'],
            'bad_control': ['bad_controls'],
            'error': ['errors'],
            'move': self.attack_keys
        }
        self.action_keys = {}
        self.event_keys = []
        self.outcome_keys = []
        self.play_type_keys = []

        self.game_ids = None
        self.cgames = None
        self.cteams = None
        self.filters = None
        self.team_ids = None
        self.teams = None

    @property
    def sequences(self):
        return self._sequences.copy()

    @sequences.setter
    def sequences(self, sequences):
        self._sequences = sequences

    @property
    def actions(self):
        return self._actions.copy()

    @actions.setter
    def actions(self, actions):
        self._actions = actions

    @property
    def events(self):
        return self._events.copy()

    @events.setter
    def events(self, events):
        self._events = events

    @property
    def plays(self):
        return self._plays.copy()

    @plays.setter
    def plays(self, plays):
        self._plays = plays

    @property
    def timeline(self):
        return self._timeline.copy()

    @timeline.setter
    def timeline(self, timeline):
        self._timeline = timeline

    # Build

    def setup_games(self, game_ids):
        self.game_ids = {i + 1: game_id for i, game_id in enumerate(game_ids)}

        if self.verbose > 0:
            print('Set database filters...')

        cgames = []
        filters = []
        for game_id in game_ids:
            cgame = models.InstatGames().get_row(query={
                'filters': [
                    'game_id = {}'.format(game_id)
                ]
            })
            cgames.append(cgame)

            filters.append([
                'competition_id = {}'.format(cgame['competition_id']),
                'day = {}'.format(cgame['day']),
                'game_id = {}'.format(cgame['game_id'])
            ])

        self.cgames = pd.DataFrame(
            cgames,
            index=self.game_ids.keys()
        ).rename_axis('id')[['competition_id', 'day', 'game_id']]
        self.cteams = utils.get_competitions_teams(self.cgames.iloc[0]['competition_id'])

        self.filters = [
            ' OR '.join(['({})'.format(' AND '.join(f)) for f in filters])
        ]

        if self.verbose > 0:
            print('Set event keys...')

        self.get_event_keys()

        return self

    def build_games(self, game_ids=None, team_id=None):
        if game_ids is not None:
            if self.verbose > 0:
                print('Setup games...')

            self.setup_games(game_ids)

        if self.verbose > 0:
            print('Load sequences...')

        sequences = self.load_model('sequences')

        self.sequences = sequences.merge(
            self.cgames.reset_index(), on=['competition_id', 'day', 'game_id'], how='left'
        ).drop(columns=[
            'competition_id', 'day', 'game_id'
        ]).rename(columns={
            'id': 'game_id'
        }).set_index([
            'game_id', 'seq_id'
        ])

        if self.verbose > 0:
            print('Load actions...')

        actions = self.load_model('actions')

        self.actions = actions.merge(
            self.cgames.reset_index(), on=['competition_id', 'day', 'game_id'], how='left'
        ).drop(columns=[
            'competition_id', 'day', 'game_id'
        ]).rename(columns={
            'id': 'game_id'
        }).set_index([
            'game_id', 'event_id', 'action_id'
        ])

        if self.verbose > 0:
            print('Get teams...')

        self.team_ids = {}
        self.teams = {}
        if team_id is not None and not helpers.is_number(team_id):
            team_id = self.cteams.set_index('code').team_id.loc[team_id.upper()]
        for game_id, cgame in self.cgames.iterrows():
            game_team_id = team_id if team_id is not None else cgame['team_home_id']
            teams = sorted(self.actions.loc[game_id][self.actions.loc[game_id].team_id.notnull()].team_id.unique())
            self.team_ids[game_id] = list(np.roll(teams, teams.index(game_team_id)))
            self.teams[game_id] = [self.cteams.set_index('team_id').name.loc[tid] for tid in self.team_ids[game_id]]

        if self.verbose > 0:
            print('Load events...')

        events = self.load_model('events')

        self.events = events.merge(
            self.cgames.reset_index(), on=['competition_id', 'day', 'game_id'], how='left'
        ).drop(columns=[
            'competition_id', 'day', 'game_id'
        ]).rename(columns={
            'id': 'game_id'
        }).set_index([
            'game_id', 'event_id', 'sub_id'
        ])

        if self.verbose > 0:
            print('Load plays...')

        plays = self.load_model('plays')

        self.plays = plays.merge(
            self.cgames.reset_index(), on=['competition_id', 'day', 'game_id'], how='left'
        ).drop(columns=[
            'competition_id', 'day', 'game_id'
        ]).rename(columns={
            'id': 'game_id'
        }).set_index([
            'game_id', 'play_id'
        ])

        if self.verbose > 0:
            print('Build timeline...')

        self.timeline = self.events.loc[
            (self.events.event_type != 'duel') | (self.events.success)
        ]

        if self.verbose > 0:
            print('Merge play info...')

        plays_map = pd.DataFrame(
            columns=['play_id', 'event_id', 'team'] + list(models.InstatGamesPlays().meta_sections['result']),
            index=pd.MultiIndex.from_frame(self.events.reset_index()[['game_id', 'event_id']].drop_duplicates())
        ).sort_index()
        rows = self.plays.reset_index('play_id').set_index(['event_start', 'event_end'], append=True)[plays_map.columns]
        for (game_id, event_from, event_to), row in rows.iterrows():
            plays_map.loc[pd.IndexSlice[game_id, event_from:event_to], :] = row.values
        plays_map = plays_map.rename(columns={'play_id': 'id'}).add_prefix('play_')

        self.events = self.events.merge(
            plays_map, left_index=True, right_index=True, how='left'
        ).reset_index().set_index(['game_id', 'play_id', 'event_id', 'sub_id'])

        self.timeline = self.timeline.merge(
            plays_map, left_index=True, right_index=True, how='left'
        ).reset_index().set_index(['game_id', 'play_id', 'event_id', 'sub_id'])

        return self

    # Tables

    def get_model_instance(self, model):
        if model == 'sequences':
            return models.InstatGamesSequences()
        elif model == 'actions':
            return models.InstatGamesActions()
        elif model == 'events':
            return models.InstatGamesEvents()
        elif model == 'plays':
            return models.InstatGamesPlays()

    def load_model(self, model):
        model_inst = self.get_model_instance(model)
        if model_inst is None:
            return

        return model_inst.get_results(query={
            'filters': self.filters
        }, formatted=True)

    # Helpers

    def get_event_keys(self):
        event_keys = []
        outcome_keys = []

        for event_type in self.event_type_keys:
            module = sys.modules[__name__]
            cname = 'InstatGameEvent' + strings.to_camel(event_type)
            etype_class = getattr(module, cname)

            event_keys.extend(etype_class.event_keys)
            outcome_keys.extend(etype_class.outcome_keys)

        self.event_keys = pd.Series(event_keys).drop_duplicates(keep='first').tolist()
        self.outcome_keys = pd.Series(outcome_keys).drop_duplicates(keep='first').tolist()

        self.play_type_keys = [
            i.replace('attacks_', '') for i in InstatGameEvent.attack_keys
        ]

        return self

    def get_summary(self, events=None, expand=False):
        if events is None:
            events = self.events

        keys = [
            'event_type', 'event', 'success', 'outcome'
        ]
        dix = []

        for event_type in self.event_type_keys:
            module = sys.modules[__name__]
            cname = 'InstatGameEvent' + strings.to_camel(event_type)
            etype_class = getattr(module, cname)

            for event in etype_class.event_keys:
                for success in ['1', '0']:
                    for outcome in ['-'] + etype_class.outcome_keys:
                        dix.append((event_type, event, success, outcome))

        dix = pd.DataFrame(dix, columns=keys)
        for key in keys:
            if key not in events.columns:
                dix = dix.drop(columns=[key])
        keys = list(dix.columns)
        dix = pd.MultiIndex.from_frame(
            dix.drop_duplicates(keep='first')
        )

        gse = events.astype(str).fillna('-').groupby(keys)[['tsec']].count().rename(columns={
            'tsec': 'total'
        }).reindex(dix)

        if not expand:
            gse = gse.dropna()

        return gse

    def reverse_coords(self, data):
        df = data.copy()
        pitch_dim = InstatGameEvent.pitch_dim

        df['cx'] = pitch_dim[0] - df.cx
        df['cy'] = pitch_dim[1] - df.cy
        if 'dx' in df.columns:
            df['dx'] = pitch_dim[0] - df.dx
        if 'dy' in df.columns:
            df['dy'] = pitch_dim[1] - df.dy

        return df

    def norm_coords(self, data, game_id, reverse=False):
        df = data.copy()

        cfilter = df.team_id == self.team_ids[game_id][1]
        df.loc[cfilter] = self.reverse_coords(df.loc[cfilter])

        if reverse:
            df = self.reverse_coords(df)

        return df


class InstatGameEvents(object):
    def __init__(self, verbose=0):
        self.verbose = verbose

        self._sequences = pd.DataFrame()
        self._actions = pd.DataFrame()
        self._events = pd.DataFrame()
        self._plays = pd.DataFrame()
        self._timeline = pd.DataFrame()

        self.attack_keys = [
            'attacks_positional', 'attacks_counter',
            'attacks_free_kick', 'attacks_corner', 'attacks_throwin', 'attacks_penalty'
        ]
        self.event_type_keys = {
            'shot': ['shots', 'goals'],
            'pass': ['assists', 'passes_ok', 'passes_ko'],
            'foul': ['fouls_made', 'offsides'],
            'duel': ['duels_ok', 'dribbles', 'dribbles_ok'],
            'interception': ['interceptions'],
            'pickup': ['pickups'],
            'bad_control': ['bad_controls'],
            'error': ['errors'],
            'move': self.attack_keys
        }
        self.action_keys = {}
        self.event_keys = []
        self.outcome_keys = []
        self.play_type_keys = []

        self.game_id = None
        self.cgame = None
        self.cteams = None
        self.fields = None
        self.filters = None
        self.team_ids = None
        self.teams = None

    @property
    def sequences(self):
        return self._sequences.copy()

    @sequences.setter
    def sequences(self, sequences):
        self._sequences = sequences

    @property
    def actions(self):
        return self._actions.copy()

    @actions.setter
    def actions(self, actions):
        self._actions = actions

    @property
    def events(self):
        return self._events.copy()

    @events.setter
    def events(self, events):
        self._events = events

    @property
    def plays(self):
        return self._plays.copy()

    @plays.setter
    def plays(self, plays):
        self._plays = plays

    @property
    def timeline(self):
        return self._timeline.copy()

    @timeline.setter
    def timeline(self, timeline):
        self._timeline = timeline

    # Build

    def setup_game(self, game_id):
        self.game_id = game_id

        if self.verbose > 0:
            print('Load game info...')

        self.cgame = models.InstatGames().get_row(query={
            'filters': [
                'game_id = {}'.format(self.game_id)
            ]
        })

        if self.verbose > 0:
            print('Load competition teams...')

        self.cteams = utils.get_competitions_teams(self.cgame['competition_id'])

        if self.verbose > 0:
            print('Set database filters...')

        self.filters = [
            'competition_id = {}'.format(self.cgame['competition_id']),
            'day = {}'.format(self.cgame['day']),
            'game_id = {}'.format(self.cgame['game_id'])
        ]

        if self.verbose > 0:
            print('Load field names...')

        self.fields = models.InstatModels().get_results(query={'filters': ["model = 'Events'"]})
        self.action_keys = self.fields[['pos', 'name']].set_index('pos').name.to_dict()

        if self.verbose > 0:
            print('Get event keys...')

        self.get_event_keys()

        return self

    def build_game(self, game_id=None, team_id=None, download_actions=False, build_events=False):
        if game_id is not None:
            if self.verbose > 0:
                print('Setup game...')

            self.setup_game(game_id)

        if download_actions:
            if self.verbose > 0:
                print('Download sequences...')

            sequences = self.download_sequences()
        else:
            if self.verbose > 0:
                print('Load sequences...')

            sequences = self.load_model('sequences')

        self.sequences = sequences.drop(columns=[
            'competition_id', 'day', 'game_id'
        ]).set_index([
            'seq_id'
        ])

        if download_actions:
            if self.verbose > 0:
                print('Download actions...')

            actions = self.download_actions()
        else:
            if self.verbose > 0:
                print('Load actions...')

            actions = self.load_model('actions')

        if self.verbose > 0:
            print('Get teams...')

        if team_id is None:
            team_id = self.cgame['team_home_id']
        elif not helpers.is_number(team_id):
            team_id = self.cteams.set_index('code').team_id.loc[team_id.upper()]
        teams = sorted(actions[actions.team_id.notnull()].team_id.unique())
        self.team_ids = list(np.roll(teams, teams.index(team_id)))
        self.teams = [self.cteams.set_index('team_id').name.loc[tid] for tid in self.team_ids]

        self.actions = actions.drop(columns=[
            'competition_id', 'day', 'game_id'
        ]).set_index([
            'event_id', 'action_id'
        ])

        if build_events:
            if self.verbose > 0:
                print('Build events...')

            events = self.build_events()
        else:
            if self.verbose > 0:
                print('Load events...')

            events = self.load_model('events')

        self.events = events.drop(columns=[
            'competition_id', 'day', 'game_id'
        ]).set_index([
            'event_id', 'sub_id'
        ])

        if build_events:
            if self.verbose > 0:
                print('Build plays...')

            plays = self.build_plays()
        else:
            if self.verbose > 0:
                print('Load plays...')

            plays = self.load_model('plays')

        self.plays = plays.drop(columns=[
            'competition_id', 'day', 'game_id'
        ]).set_index([
            'play_id'
        ])

        if self.verbose > 0:
            print('Build timeline...')

        self.timeline = self.events.loc[
            self.events.action_id == self.events.tuple_id
        ]

        if self.verbose > 0:
            print('Merge play info...')

        plays_map = pd.DataFrame(
            columns=['play_id', 'event_id', 'team'] + list(models.InstatGamesPlays().meta_sections['result']),
            index=self.events.index.get_level_values('event_id').unique()
        )
        rows = self.plays.reset_index().set_index(['event_start', 'event_end'])[plays_map.columns]
        for (event_from, event_to), row in rows.iterrows():
            plays_map.loc[event_from:event_to] = row.values
        plays_map = plays_map.rename(columns={'play_id': 'id'}).add_prefix('play_')

        self.events = self.events.merge(
            plays_map, left_index=True, right_index=True, how='left'
        ).reset_index().set_index(['play_id', 'event_id', 'sub_id'])

        self.timeline = self.timeline.merge(
            plays_map, left_index=True, right_index=True, how='left'
        ).reset_index().set_index(['play_id', 'event_id', 'sub_id'])

        return self

    # Tables

    def get_model_instance(self, model):
        if model == 'sequences':
            return models.InstatGamesSequences()
        elif model == 'actions':
            return models.InstatGamesActions()
        elif model == 'events':
            return models.InstatGamesEvents()
        elif model == 'plays':
            return models.InstatGamesPlays()

    def save_game(self):
        self.remove_game()

        for model in ['sequences', 'actions', 'events', 'plays']:
            if self.verbose > 0:
                print('Save {}...'.format(model))

            self.save_model(model)

        return self

    def remove_game(self):
        for model in ['sequences', 'actions', 'events', 'plays']:
            if self.verbose > 0:
                print('Remove {}...'.format(model))

            self.remove_model(model)

        return self

    def load_model(self, model):
        model_inst = self.get_model_instance(model)
        if model_inst is None:
            return

        return model_inst.get_results(query={
            'filters': self.filters
        }, formatted=True)

    def save_model(self, model):
        model_inst = self.get_model_instance(model)
        if model_inst is None:
            return

        df = getattr(self, model).reset_index()

        df['competition_id'] = self.cgame['competition_id']
        df['day'] = self.cgame['day']
        df['game_id'] = self.cgame['game_id']
        if 'team_id' in df.columns:
            df['team'] = df.team_id.map(self.cteams.set_index('team_id').name)

        return model_inst.upsert(
            model_inst.format_data(df, int_type='nullable', bin_type='nullable', sort=True)
        )

    def remove_model(self, model):
        """
        Delete the rows of the loaded game from the table of one of its models.

        Parameters
        ----------
        model : str
            One of `'sequences'`, `'actions'`, `'events'` or `'plays'`.

        Returns
        -------
        Any
            Result of the adapter, or None when the model name is unknown.
        """
        model_inst = self.get_model_instance(model)
        if model_inst is None:
            return

        return model_inst.execute(
            'DELETE FROM {} WHERE {}'.format(model_inst.table, ' AND '.join(self.filters))
        )

    # Files / API

    def download_sequences(self):
        xml = App.get_().instat_api.get_game_sequences_report(self.game_id)
        df = self.read_xml(xml)
        df = sources.InstatGamesSequences().format_data(df)

        df['tsec_start'] = df.start
        df['tsec_end'] = df.end

        msec = df[df.code == 'Start'].start.reset_index(drop=True).to_dict()  # Margin seconds between video and game start frames
        hsec = (45 * 60)  # Halftime start frame second

        df = df[df.code != 'Start']

        df['split'] = df.tsec_start.apply(lambda x: 1 if x >= msec[1] else 0)

        df.loc[df.split == 0, 'second'] = (df.loc[df.split == 0, 'tsec_start'] - msec[0]).apply(np.floor).astype(int)
        df.loc[df.split == 1, 'second'] = (df.loc[df.split == 1, 'tsec_start'] - msec[1] + hsec).apply(np.floor).astype(int)
        df['minute'] = (df.second / 60).apply(np.floor).astype(int)

        df['dsec'] = df.tsec_end - df.tsec_start
        df['second_to'] = df.second + df.dsec

        df['competition_id'] = self.cgame['competition_id']
        df['day'] = self.cgame['day']
        df['game_id'] = self.cgame['game_id']

        df['seq_id'] = np.arange(df.shape[0]) + 1

        df = models.InstatGamesSequences().format_data(df, sort=True)

        return df

    def download_actions(self):
        xml = App.get_().instat_api.get_game_actions_report(self.game_id)
        df = self.read_xml(xml)
        df = sources.InstatGamesActions().format_data(df)

        df = df[df.action.notnull()]

        df['tsec'] = (df.start + df.end) / 2
        df['tsec_start'] = df.start
        df['tsec_end'] = df.end

        df['split'] = df.half.map({
            '1st half': 0,
            '2nd half': 1
        })

        msec = df.groupby('split')['tsec'].min().to_dict()  # Margin seconds between video and game start frames
        hsec = (45 * 60)  # Halftime start frame second

        df.loc[df.split == 0, 'second'] = (df.loc[df.split == 0, 'tsec'] - msec[0]).apply(np.floor).astype(int)
        df.loc[df.split == 1, 'second'] = (df.loc[df.split == 1, 'tsec'] - msec[1] + hsec).apply(np.floor).astype(int)
        df['minute'] = (df.second / 60).apply(np.floor).astype(int)

        df['cx'] = df.pos_x
        df['cy'] = df.pos_y

        df['num'] = df.code.str.extract(r'^([0-9]+)', expand=False)
        df['player'] = df.code.str.extract(r'^[0-9]+\.\s?(.*)$', expand=False)

        df['team'] = df.team.apply(self.parse_team)
        df['team_id'] = df.team.map(self.cteams.set_index('name').team_id)

        df['action'] = df.action.map(self.fields.set_index('source').name)

        gks = df[df.action.isin([
            'goals_opp', 'shots_saved', 'shots_saved_super', 'shots_wide_opp'
        ])][['team_id', 'num']].value_counts().index
        df['position'] = df.apply(lambda x: 'gk' if (x.team_id, x.num) in gks else 'fp', axis=1)

        df['competition_id'] = self.cgame['competition_id']
        df['day'] = self.cgame['day']
        df['game_id'] = self.cgame['game_id']

        df = df.sort_values(['tsec', 'id']).reset_index(drop=True)

        df['event_id'] = df.groupby('tsec').ngroup() + 1
        df['action_id'] = np.arange(df.shape[0]) + 1
        df['instat_id'] = df.id

        df = models.InstatGamesActions().format_data(df, sort=True)

        return df

    def build_events(self, actions=None):
        if actions is None:
            actions = self.actions

        # Events

        actions_ = actions[[
            'split', 'second', 'action', 'team_id', 'position', 'num', 'cx', 'cy'
        ]].reset_index()
        actions_ = actions_.merge(
            actions_.groupby('event_id').apply(lambda x: {
                r.action: {
                    'id': r.action_id,
                    'split': r.split,
                    'second': r.second,
                    'team_id': r.team_id,
                    'num': r.num,
                    'position': r.position,
                    'cx': r.cx,
                    'cy': r.cy
                } for k, r in x.iterrows()
            }).rename('drel'),
            on='event_id', how='left'
        )
        actions_['event_type'] = actions_.apply(self._build_event_type, axis=1)
        actions_['success'] = -1
        actions_['tuple_id'] = actions_.action_id

        df = actions_.loc[actions_.event_type.notnull()]

        df = df.apply(self._build_event, axis=1, result_type='expand')
        df = df.loc[df.event.notnull()]

        df = self.sort_events(
            df,
            event_type_keys=[
                'pickup', 'bad_control', 'duel', 'move', 'error', 'pass', 'shot', 'interception', 'foul'
            ]
        )

        # Outcomes

        events_ = df[[
            'event_id', 'action_id', 'tuple_id', 'split', 'second',
            'action', 'event_type', 'event', 'success', 'outcome', 'team_id', 'position', 'num', 'cx', 'cy'
        ]].merge(
            actions_[['event_id', 'action_id', 'drel']],
            on=['event_id', 'action_id'], how='left'
        )

        df = pd.concat([
            events_,
            events_.groupby('split').apply(lambda xs: xs.shift()).add_suffix('_prev'),
            events_.groupby('split').apply(lambda xs: xs.shift(-1)).add_suffix('_next'),
            events_.groupby('split').apply(lambda xs: xs.shift(-2)).add_suffix('_next2')
        ], axis=1)
        df[['drel', 'drel_prev', 'drel_next', 'drel_next2']] = df[['drel', 'drel_prev', 'drel_next', 'drel_next2']].applymap(
            lambda x: {} if pd.isnull(x) else x
        )

        rel_cols = list(df.columns)[2:]
        df[rel_cols] = df[rel_cols].where(df.drel.notnull(), df[rel_cols].shift())

        df = df.apply(self._build_outcome, axis=1, result_type='expand')

        # Tuples

        tuples_ = df.merge(
            events_[['event_id', 'action_id', 'drel']],
            on=['event_id', 'action_id'], how='left'
        )
        tuples_ = tuples_.apply(self._build_tuple, axis=1, result_type='expand')
        tuples_ = tuples_.loc[
            tuples_.action_id != tuples_.tuple_id
        ]

        df = self.sort_events(
            pd.concat([df, tuples_], ignore_index=True),
            event_type_keys=[
                'pickup', 'bad_control', 'duel', 'move', 'error', 'pass', 'shot', 'interception', 'foul'
            ]
        )

        # Merge / Format

        df = df.merge(
            actions[[
                'minute', 'tsec', 'tsec_start', 'tsec_end', 'team', 'player'
            ]].reset_index(),
            on=['event_id', 'action_id'], how='left'
        )
        df['sub_id'] = df.groupby('event_id')['action_id'].cumcount() + 1

        df = models.InstatGamesEvents().format_data(df, sort=True)

        return df

    def _build_event_type(self, x):
        for etype, keys in self.event_type_keys.items():
            if x['action'] in keys:
                if etype not in ['error', 'move'] or (len(x.drel) == 1 and x['cx'] + x['cy'] > 0):
                    return etype

    def _build_event(self, x):
        module = sys.modules[__name__]
        cname = 'InstatGameEvent' + strings.to_camel(x.event_type)
        etype_class = getattr(module, cname)

        return etype_class(x).build_event(x).get_()

    def _build_outcome(self, x):
        module = sys.modules[__name__]
        cname = 'InstatGameEvent' + strings.to_camel(x.event_type)
        etype_class = getattr(module, cname)

        return etype_class(x).build_outcome(x).get_()

    def _build_tuple(self, x):
        module = sys.modules[__name__]
        cname = 'InstatGameEvent' + strings.to_camel(x.event_type)
        etype_class = getattr(module, cname)

        return etype_class(x).build_tuple(x).get_()

    def build_plays(self, events=None, actions=None, sequences=None, expand=False):
        if events is None:
            events = self.events
        if actions is None:
            actions = self.actions
        if sequences is None:
            sequences = self.sequences

        sequences['tsec_start'] = sequences.tsec_start.where(
            (sequences.split != sequences.shift().split) | (sequences.tsec_start >= sequences.shift().tsec_end),
            sequences.shift().tsec_end
        )
        sequences['tsec_end'] = sequences.tsec_end.where(
            (sequences.split != sequences.shift(-1).split) | (sequences.shift(-1).tsec_end.isnull()),
            sequences.shift(-1).tsec_start
        )

        # Clips

        df = events[[
            'split', 'minute', 'second', 'tsec', 'tsec_start', 'tsec_end', 'action_id', 'tuple_id',
            'action', 'event_type', 'event', 'success', 'outcome', 'team_id'
        ]]
        df['seq_id'] = df.tsec.apply(
            lambda x: sequences[
                (x >= sequences.tsec_start) & (x < sequences.tsec_end)
            ].index[0] if sequences.tsec_start.min() <= x <= sequences.tsec_end.max() else np.nan
        ).fillna(method='bfill')

        seq = self.sort_events(
            df,
            event_type_keys=[
                'foul', 'shot', 'pass', 'interception', 'pickup', 'bad_control', 'duel', 'move', 'error'
            ]
        ).groupby(level='event_id').first()

        pos_actions = seq.loc[(
            seq.event_type == 'shot'
        ) | (
            (seq.event_type.isin(['pass', 'interception', 'pickup'])) & (seq.success)
        ) | (
            (seq.event.isin(['take_on', 'dribble'])) & (seq.success)
        )]
        clips = pos_actions[
            (pos_actions.seq_id != pos_actions.seq_id.shift()) | (pos_actions.team_id != pos_actions.team_id.shift())
        ].reset_index()
        clips = clips.loc[clips.event_id.diff().shift(-1) > 1].set_index('event_id')
        clips = clips[(clips.seq_id != clips.seq_id.shift()) | (clips.team_id != clips.team_id.shift())]

        seq['play_clip'] = [1 if eid in clips.index else 0 for eid in seq.index]
        seq['sub_id'] = 1
        seq = seq.set_index('sub_id', append=True).play_clip

        df = df.merge(
            seq,
            left_index=True, right_index=True, how='left'
        )
        df['play_clip'] = df.play_clip.fillna(0).astype(int)
        df['play_id'] = df.play_clip.cumsum()

        df = df.drop(columns=['play_clip']).reset_index().set_index(['play_id', 'event_id', 'sub_id']).sort_index()

        # Plays

        plays_ = pd.concat([
            df.reset_index().groupby('play_id')[
                'seq_id', 'team_id', 'event_id', 'split', 'minute', 'second', 'tsec_start'
            ].first().rename(columns={
                'event_id': 'event_start',
                'second': 'second_start'
            }),
            df.reset_index().groupby('play_id')[
                'event_id', 'second', 'tsec_end'
            ].last().rename(columns={
                'event_id': 'event_end',
                'second': 'second_end'
            })
        ], axis=1)
        plays_ = plays_.merge(
            df.loc[
                df.action_id == df.tuple_id
            ].reset_index().groupby(['play_id', 'event_id']).first().reset_index().groupby('play_id').apply(lambda x: [{
                'id': r.event_id,
                'event_type': r.event_type,
                'team_id': r.team_id
            } for k, r in x.iterrows()]).rename('drel'),
            left_index=True, right_index=True, how='left'
        )
        plays_ = plays_.merge(
            plays_.apply(
                lambda x: actions[actions.team_id == x.team_id].loc[x.event_start:x.event_end].action.unique().tolist(),
                axis=1
            ).rename('patt'),
            left_index=True, right_index=True, how='left'
        )
        plays_ = plays_.merge(
            plays_.reset_index().apply(self._build_play_events, axis=1, result_type='expand').set_index('play_id')[['event_id', 'play_type']],
            left_index=True, right_index=True, how='left'
        )

        # Merge / Format

        df = plays_.set_index('event_id', append=True).drop(columns=['drel', 'patt']).merge(
            df.groupby(level=['play_id', 'event_id'])['event_type', 'event', 'outcome', 'tsec'].first(),
            left_index=True, right_index=True, how='left'
        ).reset_index()
        df['team'] = df.team_id.map(self.cteams.set_index('team_id').name)

        df = models.InstatGamesPlays().format_data(df, sort=True)

        return df

    def _build_play_events(self, x):
        return InstatGamePlay(x).build_play(x).get_()

    # Helpers

    def read_xml(self, xml):
        doc = etree.fromstring(xml)

        rows = []

        for row in doc.xpath('./ALL_INSTANCES/instance'):
            elem = {}
            for col in row.getchildren():
                if col.tag == 'label':
                    group = col.find('group').text
                    text = col.find('text').text
                    elem[group.lower()] = text
                else:
                    elem[col.tag.lower()] = col.text

            rows.append(elem)

        df = pd.DataFrame(rows)

        return df

    def parse_team(self, x):
        for t, m in self.cteams.set_index('name').instat_alias.items():
            if x in m:
                return t

        return np.nan

    def get_event_keys(self):
        event_keys = []
        outcome_keys = []

        for event_type in self.event_type_keys:
            module = sys.modules[__name__]
            cname = 'InstatGameEvent' + strings.to_camel(event_type)
            etype_class = getattr(module, cname)

            event_keys.extend(etype_class.event_keys)
            outcome_keys.extend(etype_class.outcome_keys)

        self.event_keys = pd.Series(event_keys).drop_duplicates(keep='first').tolist()
        self.outcome_keys = pd.Series(outcome_keys).drop_duplicates(keep='first').tolist()

        self.play_type_keys = [
            i.replace('attacks_', '') for i in InstatGameEvent.attack_keys
        ]

        return self

    def sort_events(self, events=None, event_type_keys=None):
        if events is None:
            events = self.events
        if event_type_keys is None:
            event_type_keys = self.event_type_keys

        df = events.copy()

        df['event_type'] = helpers.set_categorical(df.event_type, categories=event_type_keys)
        df['success'] = helpers.set_categorical(df.success, categories=['1', '0', '-1'])

        df = df.sort_values(['event_id', 'event_type', 'tuple_id', 'success', 'action_id'])

        df['event_type'] = helpers.unset_categorical(df.event_type)
        df['success'] = helpers.unset_categorical(df.success).astype(int)

        return df

    def get_summary(self, events=None, expand=False):
        if events is None:
            events = self.events

        keys = [
            'event_type', 'event', 'success', 'outcome'
        ]
        dix = []

        for event_type in self.event_type_keys:
            module = sys.modules[__name__]
            cname = 'InstatGameEvent' + strings.to_camel(event_type)
            etype_class = getattr(module, cname)

            for event in etype_class.event_keys:
                for success in ['1', '0']:
                    for outcome in ['-'] + etype_class.outcome_keys:
                        dix.append((event_type, event, success, outcome))

        dix = pd.DataFrame(dix, columns=keys)
        for key in keys:
            if key not in events.columns:
                dix = dix.drop(columns=[key])
        keys = list(dix.columns)
        dix = pd.MultiIndex.from_frame(
            dix.drop_duplicates(keep='first')
        )

        gse = events.astype(str).fillna('-').groupby(keys)[['tsec']].count().rename(columns={
            'tsec': 'total'
        }).reindex(dix)

        if not expand:
            gse = gse.dropna()

        return gse

    def get_matrix(self, events=None, expand=False, team_id=None):
        if events is None:
            events = self.events

        team_ids = self.team_ids
        if team_id is not None:
            if not helpers.is_number(team_id):
                team_id = self.cteams.set_index('code').team_id.loc[team_id.upper()]
            team_ids = list(np.roll(team_ids, team_ids.index(team_id)))

        df = events.reset_index()

        key = 'second' if expand else 'event_id'
        value = 'event' if 'event' in df.columns else 'action'
        columns = self.event_keys if 'event' in df.columns else df.action.unique()
        index = np.arange(df.second.max()) if expand else sorted(df.event_id.unique())

        gmat = pd.DataFrame(columns=columns, index=index, dtype='float')

        rows = df[[key, 'team_id', 'num', value]].to_dict(orient='records')
        for row in rows:
            gmat.loc[row[key], row[value]] = row['num'] if row['team_id'] == team_ids[0] else -row['num']

        gmat = gmat.where(gmat != 0, np.nan)

        return gmat

    def reverse_coords(self, data):
        df = data.copy()
        pitch_dim = InstatGameEvent.pitch_dim

        df['cx'] = pitch_dim[0] - df.cx
        df['cy'] = pitch_dim[1] - df.cy
        if 'dx' in df.columns:
            df['dx'] = pitch_dim[0] - df.dx
        if 'dy' in df.columns:
            df['dy'] = pitch_dim[1] - df.dy

        return df

    def norm_coords(self, data, reverse=False):
        df = data.copy()

        cfilter = df.team_id == self.team_ids[1]
        df.loc[cfilter] = self.reverse_coords(df.loc[cfilter])

        if reverse:
            df = self.reverse_coords(df)

        return df

    def get_event_clip(self, events=None, play_id=None, event_id=None, second=None, margin=None):
        if events is None:
            events = self.events

        events = events.reset_index()

        if play_id is not None and play_id > 0:
            column = 'play_id'
            key = play_id
        elif event_id is not None and event_id > 0:
            column = 'event_id'
            key = event_id
        elif second is not None and second > 0:
            column = 'second'
            key = second
        else:
            return

        if not helpers.is_empty(margin):
            if not isinstance(margin, (list, tuple)):
                margin = [0, margin]
        else:
            margin = [0, 0]

        event = events[events[column] == key].iloc[0]
        clip = events[events[column].between(event[column] - margin[0], event[column] + margin[1])]

        clip['devent'] = clip.event_id - event.event_id
        clip['dsecond'] = clip.second - event.second
        clip['dxy'] = (((clip.cx - event.cx) ** 2 + (clip.cy - event.cy) ** 2) ** 0.5).round(1)

        clip = clip.set_index(['play_id', 'event_id', 'action_id'])

        return clip


class InstatGamePlay(Model):
    def __init__(self, data=None):
        super().__init__()

        self.key = 'play_id'
        self.sort = 'play_id'

        self.meta = {
            'play_id': 'int',
            'team_id': 'int',
            'event_id': 'int',
            'play_type': 'cat'
        }

        self.data = {col: data[col] if data is not None and col in data else np.nan for col in self.columns}

    def get_(self, key=None):
        if key is not None:
            return self.data[key]

        return self.data

    def set_(self, key, value=None):
        if isinstance(key, dict):
            self.data |= key
        elif value is not None:
            self.data[key] = value

        return self

    def build_play(self, x):
        play_type = None
        for key in InstatGameEvent.attack_keys[::-1]:
            if key in x.patt:
                play_type = key.replace('attacks_', '')

        self.set_('play_type', play_type)

        if dr := self._rget(x.drel, inc=['shot']):
            self.set_('event_id', dr['id'])
        elif dr := self._rget(x.drel, inc=['foul']):
            self.set_('event_id', dr['id'])
        elif dr := self._rget(x.drel, eq_team=True):
            self.set_('event_id', dr['id'])

        return self

    def _rcheck(self, drel, inc=[], exc=[], eq_team=None):
        dr = self._rfilter(drel, inc=inc, exc=exc, eq_team=eq_team)

        return len(dr) > 0

    def _rget(self, drel, inc=[], exc=[], eq_team=None):
        dr = self._rfilter(drel, inc=inc, exc=exc, eq_team=eq_team)

        if len(dr) == 0:
            return

        return dr[-1]

    def _rfilter(self, drel, inc=None, exc=None, eq_team=None):
        dr = drel.copy()
        inc = inc or [d['event_type'] for d in dr]
        exc = exc or []

        dr = [d for d in dr if d['event_type'] in inc and d['event_type'] not in exc]

        if eq_team is True:
            dr = [d for d in dr if d['team_id'] == self.data['team_id']]
        elif eq_team is False:
            dr = [d for d in dr if d['team_id'] != self.data['team_id']]

        return dr


class InstatGameEvent(Model):
    attack_keys = [
        'attacks_positional', 'attacks_counter',
        'attacks_free_kick', 'attacks_corner', 'attacks_throwin', 'attacks_penalty'
    ]
    action_keys = []
    event_keys = []
    outcome_keys = []
    pitch_dim = (105, 68)

    def __init__(self, data=None):
        super().__init__()

        self.key = ['event_id', 'action_id']
        self.sort = ['event_id', 'action_id']

        self.meta = {
            'event_id': 'int',
            'action_id': 'int',
            'tuple_id': 'int',
            'split': 'int',
            'second': 'int',
            'action': 'cat',
            'event_type': 'cat',
            'event': 'cat',
            'success': 'int',
            'outcome': 'cat',
            'team_id': 'int',
            'position': 'cat',
            'num': 'int',
            'cx': 'num',
            'cy': 'num',
            'dnum': 'int',
            'dx': 'num',
            'dy': 'num',
            'dst': 'num',
            'dadv': 'num'
        }

        self.data = {col: data[col] if data is not None and col in data else np.nan for col in self.columns}
        self.set_coords()

    def get_(self, key=None):
        if key is not None:
            return self.data[key]

        return self.data

    def set_(self, key, value=None):
        if isinstance(key, dict):
            self.data |= key
        elif value is not None:
            self.data[key] = value

        return self.set_coords()

    def build_event(self, x):
        return self

    def build_outcome(self, x):
        return self

    def build_tuple(self, x):
        return self

    def set_coords(self, cx=None, cy=None, dx=None, dy=None):
        cx = cx if cx is not None else self.data['cx']
        cy = cy if cy is not None else self.data['cy']
        dx = dx if dx is not None else self.data['dx'] if not np.isnan(self.data['dx']) else self.data['cx']
        dy = dy if dy is not None else self.data['dy'] if not np.isnan(self.data['dy']) else self.data['cy']

        self.data['dx'] = dx
        self.data['dy'] = dy
        self.data['dst'] = np.round(((dx - cx) ** 2 + (dy - cy) ** 2) ** 0.5, 1)
        self.data['dadv'] = dx - cx

        return self

    def is_inbounds(self, cx=None, cy=None, axis=None):
        cx = cx if cx is not None else self.data['cx']
        cy = cy if cy is not None else self.data['cy']

        is_x = cx > 0 and cx < self.pitch_dim[0]
        is_y = cy > 0 and cy < self.pitch_dim[1]

        if axis == 'x':
            return is_x
        elif axis == 'y':
            return is_y

        return is_x and is_y

    def _rcheck(self, drel, inc=[], exc=[], eq_team=None, eq_num=None, eq_dnum=None):
        dr = self._rfilter(drel, inc=inc, exc=exc, eq_team=eq_team, eq_num=eq_num, eq_dnum=eq_dnum)

        return len(dr) > 0

    def _rget(self, drel, inc=[], exc=[], eq_team=None, eq_num=None, eq_dnum=None):
        dr = self._rfilter(drel, inc=inc, exc=exc, eq_team=eq_team, eq_num=eq_num, eq_dnum=eq_dnum)

        if len(dr) == 0:
            return

        action = list(dr)[0]
        dr_ = {
            'action': action
        } | dr[action]

        return dr_

    def _rfilter(self, drel, inc=None, exc=None, eq_team=None, eq_num=None, eq_dnum=None):
        dr = drel.copy()
        inc = inc or list(dr)
        exc = exc or []

        dr = {k: v for k, v in dr.items() if k in inc and k not in exc}

        if eq_team is True:
            dr = {k: v for k, v in dr.items() if v['team_id'] == self.data['team_id']}
        elif eq_team is False:
            dr = {k: v for k, v in dr.items() if v['team_id'] != self.data['team_id']}

        if eq_num is True:
            dr = {k: v for k, v in dr.items() if v['num'] == self.data['num']}
        elif eq_num is False:
            dr = {k: v for k, v in dr.items() if v['num'] != self.data['num']}

        if eq_dnum is True:
            dr = {k: v for k, v in dr.items() if v['num'] == self.data['dnum']}
        elif eq_dnum is False:
            dr = {k: v for k, v in dr.items() if v['num'] != self.data['dnum']}

        return dr


class InstatGameEventShot(InstatGameEvent):
    action_keys = ['shots', 'goals']
    event_keys = ['shot', 'free_kick_shot', 'penalty_shot']
    outcome_keys = ['goal', 'saved', 'post', 'wide', 'blocked']

    def build_event(self, x):
        self.set_('event', 'shot')

        if 'goals_own' in x.drel:
            self.set_({
                'action': 'goals_own',
                'event_type': 'interception',
                'event': 'own_goal',
                'success': 0
            })
        elif 'free_kick_direct_ok' in x.drel:
            self.set_({
                'action': 'free_kick_direct_ok',
                'event': 'free_kick_shot',
                'success': 1
            })
        elif 'free_kick_direct_ko' in x.drel:
            self.set_({
                'action': 'free_kick_direct_ko',
                'event': 'free_kick_shot',
                'success': 0
            })
        elif 'attacks_penalty' in x.drel:
            self.set_('event', 'penalty_shot')

        return self

    def build_outcome(self, x):
        self.set_({
            'dx': self.pitch_dim[0],
            'dy': self.pitch_dim[1] / 2
        })
        if x.action == 'goals' or 'goals' in x.drel:
            self.set_({
                'success': 1,
                'outcome': 'goal'
            })

        if 'shots_saved' in x.drel:
            self.set_({
                'success': 1,
                'outcome': 'saved'
            })
        elif 'shots_post' in x.drel:
            self.set_({
                'action': 'shots_post',
                'success': 1,
                'outcome': 'post'
            })
        elif 'shots_ok' in x.drel:
            self.set_({
                'action': 'shots_ok',
                'success': 1
            })
        elif 'shots_wide' in x.drel:
            self.set_({
                'action': 'shots_wide',
                'success': 0,
                'outcome': 'wide'
            })
        elif self._rcheck(x.drel, inc=['interceptions'], eq_team=False):
            self.set_({
                'success': 0,
                'outcome': 'blocked',
                'dnum': x.num_next,
                'dx': self.pitch_dim[0] - x.cx_next,
                'dy': self.pitch_dim[1] - x.cy_next
            })

        return self


class InstatGameEventPass(InstatGameEvent):
    action_keys = ['assists', 'passes_ok', 'passes_ko']
    event_keys = [
        'pass', 'pass_area', 'pass_key', 'cross', 'free_kick_pass', 'free_kick_cross',
        'corner_pass', 'corner_cross', 'throwin', 'goal_kick'
    ]
    outcome_keys = [
        'goal', 'shot', 'recovery', 'completed', 'close', 'offside', 'blocked',
        'loss', 'pickup', 'interception', 'bad_control', 'out'
    ]

    def build_event(self, x):
        suffix = 'ok' if x.action == 'assists' else x.action[-2:]
        success = int(suffix == 'ok')

        self.set_({
            'event': 'pass',
            'success': success
        })

        if self._rcheck(x.drel, inc=['goal_kicks'], eq_team=True, eq_num=True):
            self.set_({
                'action': 'goal_kicks',
                'event': 'goal_kick'
            })
        elif dr := self._rget(x.drel, inc=['corners_left_' + suffix, 'corners_right_' + suffix], eq_team=True, eq_num=True):
            if self._rcheck(x.drel, inc=['passes_area'], eq_team=True, eq_num=True):
                event = 'corner_cross'
            else:
                event = 'corner_pass'

            self.set_({
                'action': dr['action'],
                'event': event
            })
        elif not self.is_inbounds(axis='y'):
            if not self.is_inbounds(axis='x'):
                if self._rcheck(x.drel, inc=['passes_area'], eq_team=True, eq_num=True):
                    event = 'corner_cross'
                else:
                    event = 'corner_pass'
            else:
                event = 'throwin'

            self.set_('event', event)
        elif 'sp_crosses_' + suffix in x.drel:
            self.set_({
                'action': 'sp_crosses_' + suffix,
                'event': 'free_kick_cross'
            })
        elif 'crosses_' + suffix in x.drel:
            self.set_({
                'action': 'crosses_' + suffix,
                'event': 'cross'
            })
        elif self._rcheck(x.drel, inc=['interceptions'], eq_team=True, eq_num=True):
            self.set_({
                'action': 'interceptions',
                'event_type': 'interception',
                'event': 'interception_pass'
            })
        elif 'passes_area' in x.drel:
            self.set_({
                'action': 'passes_area',
                'event': 'pass_area'
            })
        elif 'passes_key_' + suffix in x.drel:
            self.set_({
                'action': 'passes_key_' + suffix,
                'event': 'pass_key'
            })

        return self

    def build_outcome(self, x):
        self.set_({
            'dnum': x.num_next if x.team_id_next != x.team_id or x.num_next != x.num else None,
            'dx': x.cx_next if x.team_id_next == x.team_id else self.pitch_dim[0] - x.cx_next,
            'dy': x.cy_next if x.team_id_next == x.team_id else self.pitch_dim[1] - x.cy_next
        })

        if x.action == 'assists' or 'assists' in x.drel:
            self.set_('outcome', 'goal')
        elif x.success > 0:
            self.set_('outcome', 'completed')
        elif not self.is_inbounds(self.get_('dx'), self.get_('dy')):
            self.set_('outcome', 'out')

        if x.success > 0:
            if self._rcheck(x.drel_next, inc=['penalty'], eq_team=False):
                self.set_('outcome', 'penalty')
            elif self._rcheck(x.drel_next, inc=['fouls_made'], eq_team=False):
                self.set_('outcome', 'foul')
            elif x.event == 'interception_pass' and x.team_id_next == x.team_id:
                self.set_('outcome', 'recovery')
            elif self._rcheck(x.drel_next | x.drel_next2, inc=['shots', 'goals'], eq_team=True):
                self.set_('outcome', 'shot')
            elif 'bad_controls' in x.drel_next:
                self.set_('outcome', 'bad_control')
        else:
            if x.event_type_next in ['pickup', 'interception', 'bad_control'] and x.team_id_next != x.team_id:
                if self.is_inbounds(self.get_('dx'), self.get_('dy')) and x.position_next != 'gk' and (
                    x.team_id_next2 != x.team_id or self._rcheck(x.drel_next, inc=['fouls_made'], eq_team=True)
                ):
                    self.set_('outcome', 'loss')
                else:
                    self.set_('outcome', x.event_type_next)
            elif self._rcheck(x.drel_next, inc=['offsides'], eq_team=True):
                self.set_('outcome', 'offside')
            elif dr := self._rget(x.drel, inc=['losses'], eq_team=True, eq_num=True):
                if x.event_next == 'move' and pd.notnull(x.second_next) and x.second_next < x.second + 10:
                    if x.team_id_next == x.team_id:
                        self.set_('outcome', 'close')
                    else:
                        self.set_('outcome', 'blocked')
                elif dr['cx'] != self.get_('cx') or dr['cy'] != self.get_('cy'):
                    self.set_({
                        'dx': self.get_('cx'),
                        'dy': self.get_('cy')
                    })
                    if not self.is_inbounds(self.get_('dx'), self.get_('dy')):
                        self.set_('outcome', 'out')
            elif x.team_id_next == x.team_id:
                self.set_('outcome', 'close')
            elif x.position_next != 'gk' and x.team_id_next2 != x.team_id:
                self.set_('outcome', 'loss')
            else:
                self.set_('outcome', 'blocked')

        return self


class InstatGameEventFoul(InstatGameEvent):
    action_keys = ['fouls_made', 'offsides']
    event_keys = ['foul', 'penalty', 'offside']
    outcome_keys = ['foul', 'penalty', 'offside']

    def build_event(self, x):
        self.set_({
            'event': 'foul',
            'success': 0,
            'outcome': 'foul'
        })

        if x.action == 'offsides':
            self.set_({
                'event': 'offside',
                'outcome': 'offside'
            })

        if 'penalty' in x.drel:
            self.set_({
                'action': 'penalty',
                'event': 'penalty',
                'outcome': 'penalty'
            })

        return self


class InstatGameEventDuel(InstatGameEvent):
    action_keys = ['duels_ok', 'dribbles', 'dribbles_ok']
    event_keys = ['duel', 'duel_up', 'dribble', 'tackle']
    outcome_keys = ['recovery', 'foul', 'out']

    def build_event(self, x):
        if x.action == 'dribbles':
            if not self._rcheck(x.drel, inc=['duels_ko', 'tackles_ko'], eq_team=False):
                self.set_({
                    'event_type': 'move',
                    'event': 'take_on'
                })

                return self
            elif self._rcheck(x.drel, inc=['dribbles_ok'], eq_team=True, eq_num=True):
                return self

        self.set_({
            'event': 'duel',
            'success': 1
        })

        if dr := self._rget(x.drel, inc=['dribbles', 'dribbles_ok'], eq_team=True, eq_num=True):
            self.set_({
                'action': dr['action'],
                'event': 'dribble'
            })
        elif dr := self._rget(x.drel, inc=['tackles_ok'], eq_team=True, eq_num=True):
            self.set_({
                'action': 'tackles_ok',
                'event': 'tackle'
            })
        elif dr := self._rget(x.drel, inc=['duels_up_ok'], eq_team=True, eq_num=True):
            self.set_({
                'action': 'duels_up_ok',
                'event': 'duel_up'
            })

        return self

    def build_outcome(self, x):
        self.set_({
            'dx': x.cx_next if x.team_id_next == x.team_id else self.pitch_dim[0] - x.cx_next,
            'dy': x.cy_next if x.team_id_next == x.team_id else self.pitch_dim[1] - x.cy_next
        })

        if not self.is_inbounds(self.get_('dx'), self.get_('dy')):
            self.set_('outcome', 'out')

        if x.event == 'tackle':
            if x.team_id_next == x.team_id:
                if self.is_inbounds(self.get_('dx'), self.get_('dy')):
                    self.set_('outcome', 'recovery')
            elif dr := self._rget(x.drel_next, inc=['fouls_made']):
                if dr['team_id'] == x.team_id:
                    self.set_('outcome', 'foul')
                else:
                    self.set_('outcome', 'recovery')

        if dr := self._rget(x.drel, inc=['duels_ko', 'dribbles_ko', 'tackles_ko'], eq_team=False):
            self.set_('dnum', dr['num'])

        return self

    def build_tuple(self, x):
        if x.event == 'dribble' and (dr := self._rget(x.drel, inc=['tackles_ko'], eq_team=False, eq_dnum=True)):
            action = dr.copy()
        elif x.event == 'tackle' and (dr := self._rget(x.drel, inc=['dribbles_ko'], eq_team=False, eq_dnum=True)):
            action = dr.copy()
        elif x.event == 'duel_up' and (dr := self._rget(x.drel, inc=['duels_up_ko'], eq_team=False, eq_dnum=True)):
            action = dr.copy()
        elif dr := self._rget(x.drel, inc=['duels_ko'], eq_team=False, eq_dnum=True):
            action = dr.copy()
        else:
            return self

        self.set_({
            'action_id': action['id'],
            'tuple_id': x.action_id,
            'action': action['action'],
            'event': 'tackle' if x.event == 'dribble' else 'dribble' if x.event == 'tackle' else x.event,
            'success': 0,
            'outcome': 'loss' if x.outcome == 'recovery' else x.outcome,
            'team_id': action['team_id'],
            'position': action['position'],
            'num': action['num'],
            'cx': self.pitch_dim[0] - x.cx,
            'cy': self.pitch_dim[1] - x.cy,
            'dnum': x.num,
            'dx': self.pitch_dim[0] - x.dx,
            'dy': self.pitch_dim[1] - x.dy
        })

        return self


class InstatGameEventInterception(InstatGameEvent):
    action_keys = ['interceptions']
    event_keys = ['interception', 'interception_pass', 'clearance', 'own_goal']
    outcome_keys = ['recovery', 'pickup', 'interception', 'bad_control', 'error', 'loss', 'goal_opp']

    def build_event(self, x):
        if any(i in ['passes_ok', 'passes_ko'] for i in x.drel):
            return self

        return self.set_('event', 'interception')

    def build_outcome(self, x):
        self.set_({
            'success': 0,
            'dnum': x.num_next if x.team_id_next != x.team_id or x.num_next != x.num else None,
            'dx': x.cx_next if x.team_id_next == x.team_id else self.pitch_dim[0] - x.cx_next,
            'dy': x.cy_next if x.team_id_next == x.team_id else self.pitch_dim[1] - x.cy_next
        })

        if self.get_('dx') - x.cx > 10:
            self.set_('event', 'clearance')
        if not self.is_inbounds(self.get_('dx'), self.get_('dy')):
            self.set_('outcome', 'out')

        if x.event == 'own_goal':
            self.set_({
                'outcome': 'goal_opp',
                'num': np.nan,
                'dnum': x.num,
                'cx': self.pitch_dim[0] - x.cx,
                'cy': self.pitch_dim[1] - x.cy
            })
        elif x.event == 'interception_pass' and x.success > 0 and x.team_id_next == x.team_id:
            self.set_('outcome', 'recovery')
        elif self._rcheck(x.drel_next, inc=['errors'], eq_team=True):
            self.set_('outcome', 'error')
        elif self._rcheck(x.drel_next, inc=['fouls_made'], eq_team=False):
            self.set_({
                'success': 1,
                'outcome': 'foul'
            })
        elif self._rcheck(x.drel | x.drel_next, inc=['losses'], eq_team=True, eq_num=True):
            self.set_('outcome', 'loss')
        elif dr := self._rget(x.drel_next, inc=['pickups', 'bad_controls'], eq_team=True):
            self.set_({
                'success': 1,
                'outcome': dr['action'][:-1]
            })
        elif dr := self._rget(x.drel_next, inc=['pickup', 'interception', 'bad_control'], eq_team=False):
            self.set_('outcome', dr['action'][:-1])
        elif x.team_id_next == x.team_id:
            self.set_({
                'success': 1,
                'outcome': 'recovery'
            })

        return self


class InstatGameEventPickup(InstatGameEvent):
    action_keys = ['pickups']
    event_keys = ['pickup']
    outcome_keys = ['posession', 'loss']

    def build_event(self, x):
        return self.set_('event', 'pickup')

    def build_outcome(self, x):
        self.set_({
            'success': 0,
            'dnum': x.num_next if x.team_id_next != x.team_id or x.num_next != x.num else None,
            'dx': x.cx_next if x.team_id_next == x.team_id else self.pitch_dim[0] - x.cx_next,
            'dy': x.cy_next if x.team_id_next == x.team_id else self.pitch_dim[1] - x.cy_next
        })

        if x.team_id_next == x.team_id:
            self.set_({
                'success': 1,
                'outcome': 'posession'
            })
        elif x.position_next != 'gk':
            self.set_('outcome', 'loss')

        return self


class InstatGameEventBadControl(InstatGameEvent):
    action_keys = ['bad_controls']
    event_keys = ['bad_control']
    outcome_keys = ['posession', 'loss']

    def build_event(self, x):
        return self.set_('event', 'bad_control')

    def build_outcome(self, x):
        self.set_({
            'success': 0,
            'dnum': x.num_next if x.team_id_next != x.team_id or x.num_next != x.num else None,
            'dx': x.cx_next if x.team_id_next == x.team_id else self.pitch_dim[0] - x.cx_next,
            'dy': x.cy_next if x.team_id_next == x.team_id else self.pitch_dim[1] - x.cy_next
        })

        if self._rcheck(x.drel | x.drel_next, inc=['losses'], eq_team=True, eq_num=True):
            self.set_('outcome', 'loss')
        elif x.team_id_next == x.team_id:
            self.set_({
                'success': 1,
                'outcome': 'posession'
            })
        elif x.position_next != 'gk':
            self.set_('outcome', 'loss')

        return self


class InstatGameEventError(InstatGameEvent):
    action_keys = ['errors']
    event_keys = ['error']
    outcome_keys = ['goal_opp']

    def build_event(self, x):
        return self.set_('event', 'error')

    def build_outcome(self, x):
        self.set_({
            'success': 0,
            'dx': x.cx_next if x.team_id_next == x.team_id else self.pitch_dim[0] - x.cx_next,
            'dy': x.cy_next if x.team_id_next == x.team_id else self.pitch_dim[1] - x.cy_next
        })

        if self._rcheck(x.drel, inc=['errors_goal'], eq_team=True, eq_num=True):
            self.set_({
                'action': 'errors_goal',
                'outcome': 'goal_opp'
            })

        return self


class InstatGameEventMove(InstatGameEvent):
    action_keys = [
        'attacks_positional', 'attacks_counter',
        'attacks_free_kick', 'attacks_corner', 'attacks_throwin', 'attacks_penalty'
    ]
    event_keys = ['move', 'take_on', 'disruption', 'posession', 'position']
    outcome_keys = []

    def build_event(self, x):
        return self.set_('event', 'move')

    def build_outcome(self, x):
        self.set_({
            'success': 1 if x.team_id_next == x.team_id else 0,
            'dx': x.cx_next if x.team_id_next == x.team_id else self.pitch_dim[0] - x.cx_next,
            'dy': x.cy_next if x.team_id_next == x.team_id else self.pitch_dim[1] - x.cy_next
        })

        if x.event == 'take_on':
            self.set_('success', 1)
        elif self._rcheck(x.drel_prev, inc=[x.action], eq_team=False):
            self.set_('event', 'disruption')
        elif self._rcheck(x.drel_prev, inc=['passes_ok', 'passes_ko'], eq_team=True, eq_num=False):
            self.set_('event', 'position')
        elif self._rcheck(x.drel_prev, inc=[x.action], eq_team=True, eq_num=True):
            self.set_('event', 'posession')
        elif self._rcheck(x.drel_next, inc=[x.action], eq_team=True, eq_num=True):
            self.set_('event', 'position')

        return self
