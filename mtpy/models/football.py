import numpy as np
import pandas as pd

from ..core.data import Model

from ..core.utils.helpers import to_pandas


class DataModels(Model):

    table = 'football.data_models'

    key = ['model', 'pos']
    sort = ['model', 'pos']

    meta = {
        'model': 'cat',
        'pos': ['int', 2],
        'name': ['str', None, False],
        'section': 'cat',
        'aggr': ['cat', 10],
        'sign': ['cat', 10],
        'level': ['int', 2],
        'lang_en': 'str',
        'lang_es': 'str'
    }


class InstatModels(Model):

    table = 'football.instat_models'

    key = ['model', 'pos']
    sort = ['model', 'pos']

    meta = {
        'model': 'cat',
        'pos': ['int', 2],
        'source': 'str',
        'name': ['str', None, False],
        'section': 'cat',
        'aggr': ['cat', 10],
        'sign': ['cat', 10],
        'level': ['int', 2],
        'lang_en': 'str',
        'lang_es': 'str'
    }


class CatapultModels(Model):

    table = 'football.catapult_models'

    key = ['model', 'pos']
    sort = ['model', 'pos']

    meta = {
        'model': 'cat',
        'pos': ['int', 2],
        'name': ['str', None, False],
        'section': 'cat',
        'aggr': ['cat', 10],
        'sign': ['cat', 10],
        'level': ['int', 2],
        'lang_en': 'str',
        'lang_es': 'str'
    }


class VeoModels(Model):
    """Labels of Veo's event vocabulary, one row per model and position."""

    table = 'football.veo_models'

    key = ['model', 'pos']
    sort = ['model', 'pos']

    meta = {
        'model': 'cat',
        'pos': ['int', 2],
        'source': 'str',
        'name': ['str', None, False],
        'section': 'cat',
        'aggr': ['cat', 10],
        'sign': ['cat', 10],
        'level': ['int', 2],
        'lang_en': 'str',
        'lang_es': 'str'
    }


class Competitions(Model):

    table = 'football.competitions'

    autokey = True

    meta = {
        'id': ['int', 3],
        'tournament': ['cat', 2, False],
        'season': ['int', 2, False],
        'level': ['int', 1],
        'group': ['int', 1],
        'instat_alias': 'obj'
    }


class Teams(Model):

    table = 'football.teams'

    autokey = True

    meta = {
        'id': ['int', 3],
        'name': ['str', None, False],
        'code': ['str', 3],
        'bs_ref': 'str',
        'instat_alias': 'obj'
    }


class Players(Model):

    table = 'football.players'

    autokey = True

    meta = {
        'id': ['int', 3],
        'name': ['str', None, False],
        'code': ['str', 3],
        'fullname': 'str',
        'bs_ref': 'str',
        'instat_alias': 'obj',
        'catapult_alias': 'obj',
        'roles': 'obj',
        'birth_date': 'dtd',
        'city': 'cat',
        'province': 'cat',
        'country': ['cat', 3],
        'height': ['int', 2],
        'weight': ['int', 2],
        'foot': ['cat', 5],
        'link_transfermarkt': 'str',
        'link_besoccer': 'str',
        'wp_id': ['int', 4]
    }


class CompetitionsTeams(Model):

    table = 'football.competitions_teams'

    key = ['competition_id', 'team_id']
    sort = ['competition_id', 'team_id']

    meta = {
        'competition_id': ['int', 3],
        'team_id': ['int', 3]
    }


class TeamsGames(Model):

    table = 'football.teams_games'

    autokey = True

    meta = {
        'id': ['int', 3],
        'competition_id': ['int', 3, False],
        'team_id': ['int', 3, False],
        'day': ['int', 1, False],
        'date': 'dtd',
        'loc': ['cat', 5],
        'team_rival_id': ['int', 3],
        'result': ['cat', 5],
        'score_team': ['int', 1],
        'score_rival': ['int', 1]
    }


class GamesPlayers(Model):

    table = 'football.games_players'

    key = ['competition_id', 'day', 'game_id', 'split', 'num']
    sort = ['competition_id', 'day', 'game_id', 'split', 'num']

    meta_sections = {
        'keys': {
            'competition_id': ['int', 3],
            'day': ['int', 1],
            'game_id': ['int', 3],
            'split': ['int', 1],
            'num': ['int', 1]
        },
        'info': {
            'player_id': ['int', 3],
            'player': 'str',
            'team_id': ['int', 3],
            'team': 'str'
        },
        'main': {
            'played': 'num',
            'started': 'num',
            'minutes': 'num',
            'cards_yellow': 'num',
            'cards_red': 'num',
            'goals': 'num'
        }
    }

    def __init__(self):
        # Merge meta field descriptions into a single dictionary
        self.meta = {k: v for _, d in self.meta_sections.items() for k, v in d.items()}

        super().__init__()


class InstatGames(Model):

    table = 'football.instat_games'

    key = ['competition_id', 'day', 'game_id']
    sort = ['competition_id', 'day', 'game_id']

    meta = {
        'competition_id': ['int', 3],
        'day': ['int', 1],
        'game_id': ['int', 3],
        'team_home_id': ['int', 3],
        'team_away_id': ['int', 3],
        'date': 'dtd',
        'score_home': ['int', 1],
        'score_away': ['int', 1],
        'instat_home_id': ['int', 3],
        'instat_away_id': ['int', 3]
    }


class InstatTeams(Model):

    table = 'football.instat_teams'

    key = ['competition_id', 'team_id']
    sort = ['competition_id', 'team_id']

    # Separate meta field definitions into descriptive sections
    meta_sections = {
        'keys': {
            'competition_id': ['int', 3],
            'team_id': ['int', 3]
        },
        'main': {
            'instat_index': 'num',
            'fouls_made': 'num',
            'cards_yellow': 'num',
            'cards_red': 'num',
            'offsides': 'num',
            'corners': 'num',
            'actions': 'num',
            'actions_ok': 'num',
            'actions_rate': 'num'
        },
        'passes': {
            'passes': 'num',
            'passes_ok': 'num',
            'passes_rate': 'num',
            'passes_key': 'num',
            'passes_key_ok': 'num',
            'passes_key_rate': 'num',
            'crosses': 'num',
            'crosses_ok': 'num',
            'crosses_rate': 'num'
        },
        'chances': {
            'shots': 'num',
            'shots_ok': 'num',
            'shots_rate': 'num',
            'shots_wide': 'num',
            'shots_blocked': 'num',
            'shots_post': 'num',
            'free_kicks': 'num',
            'free_kicks_goal': 'num',
            'free_kicks_rate': 'num',
            'penalties': 'num',
            'penalties_goal': 'num',
            'penalties_rate': 'num',
            'chances': 'num',
            'chances_ok': 'num',
            'chances_rate': 'num'
        },
        'goals': {
            'xg': 'num',
            'xg_opp': 'num',
            'xg_net': 'num',
            'xp': 'num',
            'xg_rate': 'num',
            'xg_per_shot': 'num',
            'xg_opp_per_shot': 'num',
            'xg_per_goal': 'num',
            'xg_opp_per_goal': 'num',
            'goals': 'num',
            'goals_per_shot': 'num',
            'goals_won': 'num',
            'goals_won_per_shot': 'num'
        },
        'posession': {
            'possesion_sec': 'num',
            'possesion_opp_sec': 'num',
            'possesion_per': 'num',
            'possesion_num': 'num',
            'possesion_avg_min': 'num',
            'to_opp_half': 'num',
            'to_opp_third': 'num',
            'to_opp_area': 'num',
            'interceptions': 'num',
            'pickups': 'num',
            'losses': 'num',
            'losses_own': 'num',
            'recoveries': 'num',
            'recoveries_opp': 'num'
        },
        'duels': {
            'duels': 'num',
            'duels_ok': 'num',
            'duels_rate': 'num',
            'duels_def': 'num',
            'duels_def_ok': 'num',
            'duels_def_rate': 'num',
            'duels_off': 'num',
            'duels_off_ok': 'num',
            'duels_off_rate': 'num',
            'duels_up': 'num',
            'duels_up_ok': 'num',
            'duels_up_rate': 'num',
            'dribbles': 'num',
            'dribbles_ok': 'num',
            'dribbles_rate': 'num',
            'tackles': 'num',
            'tackles_ok': 'num',
            'tackles_rate': 'num'
        },
        'pressings': {
            'pressings_ppda': 'num',
            'pressings_dapm': 'num',
            'pressings': 'num',
            'pressings_ok': 'num',
            'pressings_rate': 'num',
            'pressings_high': 'num',
            'pressings_high_ok': 'num',
            'pressings_high_rate': 'num',
            'pressings_low': 'num',
            'pressings_low_ok': 'num',
            'pressings_low_rate': 'num',
            'buildingups': 'num',
            'buildingups_wp': 'num'
        },
        'attacks': {
            'attacks_left': 'num',
            'attacks_left_shot': 'num',
            'attacks_left_rate': 'num',
            'attacks_center': 'num',
            'attacks_center_shot': 'num',
            'attacks_center_rate': 'num',
            'attacks_right': 'num',
            'attacks_right_shot': 'num',
            'attacks_right_rate': 'num',
            'attacks_positional': 'num',
            'attacks_positional_shot': 'num',
            'attacks_positional_rate': 'num',
            'attacks_counter': 'num',
            'attacks_counter_shot': 'num',
            'attacks_counter_rate': 'num',
            'attacks_sp': 'num',
            'attacks_sp_shot': 'num',
            'attacks_sp_rate': 'num',
            'attacks_free_kick': 'num',
            'attacks_free_kick_shot': 'num',
            'attacks_free_kick_rate': 'num',
            'attacks_corner': 'num',
            'attacks_corner_shot': 'num',
            'attacks_corner_rate': 'num',
            'attacks_throwin': 'num',
            'attacks_throwin_shot': 'num',
            'attacks_throwin_rate': 'num'
        }
    }

    def __init__(self):
        # Merge meta field descriptions into a single dictionary
        self.meta = {k: v for _, d in self.meta_sections.items() for k, v in d.items()}

        super().__init__()

    def set_metrics(self, data: pd.DataFrame) -> pd.DataFrame:
        df = to_pandas(data, pdtype='DataFrame')

        if 'passes_key_rate' not in df.columns:
            df['passes_key_rate'] = np.nan

        rate_cols = [col for col in df.columns if '_rate' in col]
        for col in rate_cols:
            base_name = col.replace('_rate', '')
            if base_name not in df.columns:
                continue

            ok_name = base_name + '_ok'
            if ok_name not in df.columns:
                ok_name = base_name + '_shot'
                if ok_name not in df.columns:
                    ok_name = base_name + '_goal'
                    if ok_name not in df.columns:
                        continue

            df[col] = np.where(df[base_name] > 0, 100 * df[ok_name] / df[base_name], np.nan).round(2)

        df['xg_per_shot'] = np.where(df['shots'] > 0, df['xg'] / df['shots'], np.nan).round(2)
        df['xg_per_goal'] = np.where(df['goals'] > 0, df['xg'] / df['goals'], np.nan).round(2)
        df['goals_per_shot'] = np.where(df['shots'] > 0, df['goals'] / df['shots'], np.nan).round(2)
        df['goals_won'] = (df['goals'] - df['xg']).round(2)
        df['goals_won_per_shot'] = (df['goals_per_shot'] - df['xg_per_shot']).round(2)

        df['possesion_opp_sec'] = np.where(
            df['possesion_per'] > 0,
            df['possesion_sec'] * (100 - df['possesion_per']) / df['possesion_per'],
            np.nan
        ).round()
        df['pressings_dapm'] = np.where(
            df['possesion_opp_sec'] > 0,
            (df['duels_def'] + df['interceptions'] + df['tackles']) / (df['possesion_opp_sec'] / 60),
            np.nan
        ).round(2)

        return df


class InstatGamesTeams(Model):

    table = 'football.instat_games_teams'

    key = ['competition_id', 'day', 'game_id', 'split']
    sort = ['competition_id', 'day', 'game_id', 'split']

    # Separate meta field definitions into descriptive sections
    meta_sections = {
        'keys': {
            'competition_id': ['int', 3],
            'day': ['int', 1],
            'game_id': ['int', 3],
            'split': ['int', 1]
        },
        'info': {
            'team_id': ['int', 3],
            'tactics': 'cat'
        },
        'main': {
            'instat_index': 'num',
            'fouls_made': 'num',
            'cards_yellow': 'num',
            'cards_red': 'num',
            'offsides': 'num',
            'corners': 'num',
            'actions': 'num',
            'actions_ok': 'num',
            'actions_rate': 'num'
        },
        'passes': {
            'passes': 'num',
            'passes_ok': 'num',
            'passes_rate': 'num',
            'passes_key': 'num',
            'passes_key_ok': 'num',
            'passes_key_rate': 'num',
            'crosses': 'num',
            'crosses_ok': 'num',
            'crosses_rate': 'num'
        },
        'chances': {
            'shots': 'num',
            'shots_ok': 'num',
            'shots_rate': 'num',
            'shots_wide': 'num',
            'shots_blocked': 'num',
            'shots_post': 'num',
            'free_kicks': 'num',
            'free_kicks_goal': 'num',
            'free_kicks_rate': 'num',
            'penalties': 'num',
            'penalties_goal': 'num',
            'penalties_rate': 'num',
            'chances': 'num',
            'chances_ok': 'num',
            'chances_rate': 'num'
        },
        'goals': {
            'xg': 'num',
            'xg_opp': 'num',
            'xg_net': 'num',
            'xp': 'num',
            'xg_rate': 'num',
            'xg_per_shot': 'num',
            'xg_opp_per_shot': 'num',
            'xg_per_goal': 'num',
            'xg_opp_per_goal': 'num',
            'goals': 'num',
            'goals_per_shot': 'num',
            'goals_won': 'num',
            'goals_won_per_shot': 'num'
        },
        'posession': {
            'possesion_sec': 'num',
            'possesion_opp_sec': 'num',
            'possesion_per': 'num',
            'possesion_num': 'num',
            'possesion_avg_min': 'num',
            'to_opp_half': 'num',
            'to_opp_third': 'num',
            'to_opp_area': 'num',
            'interceptions': 'num',
            'pickups': 'num',
            'losses': 'num',
            'losses_own': 'num',
            'recoveries': 'num',
            'recoveries_opp': 'num'
        },
        'duels': {
            'duels': 'num',
            'duels_ok': 'num',
            'duels_rate': 'num',
            'duels_def': 'num',
            'duels_def_ok': 'num',
            'duels_def_rate': 'num',
            'duels_off': 'num',
            'duels_off_ok': 'num',
            'duels_off_rate': 'num',
            'duels_up': 'num',
            'duels_up_ok': 'num',
            'duels_up_rate': 'num',
            'dribbles': 'num',
            'dribbles_ok': 'num',
            'dribbles_rate': 'num',
            'tackles': 'num',
            'tackles_ok': 'num',
            'tackles_rate': 'num'
        },
        'pressings': {
            'pressings_ppda': 'num',
            'pressings_dapm': 'num',
            'pressings': 'num',
            'pressings_ok': 'num',
            'pressings_rate': 'num',
            'pressings_high': 'num',
            'pressings_high_ok': 'num',
            'pressings_high_rate': 'num',
            'pressings_low': 'num',
            'pressings_low_ok': 'num',
            'pressings_low_rate': 'num',
            'buildingups': 'num',
            'buildingups_wp': 'num'
        },
        'attacks': {
            'attacks_left': 'num',
            'attacks_left_shot': 'num',
            'attacks_left_rate': 'num',
            'attacks_center': 'num',
            'attacks_center_shot': 'num',
            'attacks_center_rate': 'num',
            'attacks_right': 'num',
            'attacks_right_shot': 'num',
            'attacks_right_rate': 'num',
            'attacks_positional': 'num',
            'attacks_positional_shot': 'num',
            'attacks_positional_rate': 'num',
            'attacks_counter': 'num',
            'attacks_counter_shot': 'num',
            'attacks_counter_rate': 'num',
            'attacks_sp': 'num',
            'attacks_sp_shot': 'num',
            'attacks_sp_rate': 'num',
            'attacks_free_kick': 'num',
            'attacks_free_kick_shot': 'num',
            'attacks_free_kick_rate': 'num',
            'attacks_corner': 'num',
            'attacks_corner_shot': 'num',
            'attacks_corner_rate': 'num',
            'attacks_throwin': 'num',
            'attacks_throwin_shot': 'num',
            'attacks_throwin_rate': 'num'
        }
    }

    def __init__(self):
        # Merge meta field descriptions into a single dictionary
        self.meta = {k: v for _, d in self.meta_sections.items() for k, v in d.items()}

        super().__init__()

    def set_metrics(self, data: pd.DataFrame) -> pd.DataFrame:
        df = to_pandas(data, pdtype='DataFrame')

        if 'passes_key_rate' not in df.columns:
            df['passes_key_rate'] = np.nan

        rate_cols = [col for col in df.columns if '_rate' in col]
        for col in rate_cols:
            base_name = col.replace('_rate', '')
            if base_name not in df.columns:
                continue

            ok_name = base_name + '_ok'
            if ok_name not in df.columns:
                ok_name = base_name + '_shot'
                if ok_name not in df.columns:
                    ok_name = base_name + '_goal'
                    if ok_name not in df.columns:
                        continue

            df[col] = np.where(df[base_name] > 0, 100 * df[ok_name] / df[base_name], np.nan).round(2)

        df['xg_per_shot'] = np.where(df['shots'] > 0, df['xg'] / df['shots'], np.nan).round(2)
        df['xg_per_goal'] = np.where(df['goals'] > 0, df['xg'] / df['goals'], np.nan).round(2)
        df['goals_per_shot'] = np.where(df['shots'] > 0, df['goals'] / df['shots'], np.nan).round(2)
        df['goals_won'] = (df['goals'] - df['xg']).round(2)
        df['goals_won_per_shot'] = (df['goals_per_shot'] - df['xg_per_shot']).round(2)

        df['possesion_opp_sec'] = np.where(
            df['possesion_per'] > 0,
            df['possesion_sec'] * (100 - df['possesion_per']) / df['possesion_per'],
            np.nan
        ).round()
        df['pressings_dapm'] = np.where(
            df['possesion_opp_sec'] > 0,
            (df['duels_def'] + df['interceptions'] + df['tackles']) / (df['possesion_opp_sec'] / 60),
            np.nan
        ).round(2)

        return df


class InstatGamesSequences(Model):

    table = 'football.instat_games_sequences'

    key = ['competition_id', 'day', 'game_id', 'seq_id']
    sort = ['competition_id', 'day', 'game_id', 'seq_id']

    # Separate meta field definitions into descriptive sections
    meta_sections = {
        'keys': {
            'competition_id': ['int', 3],
            'day': ['int', 1],
            'game_id': ['int', 3],
            'seq_id': ['int', 3]
        },
        'sequence': {
            'split': ['int', 1],
            'minute': ['int', 2],
            'second': ['int', 2],
            'second_to': ['int', 2],
            'dsec': ['int', 2]
        },
        'clip': {
            'tsec_start': 'num',
            'tsec_end': 'num'
        }
    }

    def __init__(self):
        # Merge meta field descriptions into a single dictionary
        self.meta = {k: v for _, d in self.meta_sections.items() for k, v in d.items()}

        super().__init__()


class InstatGamesActions(Model):

    table = 'football.instat_games_actions'

    key = ['competition_id', 'day', 'game_id', 'event_id', 'action_id']
    sort = ['competition_id', 'day', 'game_id', 'event_id', 'action_id']

    # Separate meta field definitions into descriptive sections
    meta_sections = {
        'keys': {
            'competition_id': ['int', 3],
            'day': ['int', 1],
            'game_id': ['int', 3],
            'event_id': ['int', 3],
            'action_id': ['int', 3]
        },
        'info': {
            'instat_id': ['int', 3],
            'team': 'str',
            'player': 'str'
        },
        'action': {
            'split': ['int', 1],
            'minute': ['int', 2],
            'second': ['int', 2],
            'action': 'str',
            'team_id': ['int', 3],
            'position': ['str', 3],
            'num': ['int', 1],
            'cx': 'num',
            'cy': 'num'
        },
        'clip': {
            'tsec': 'num',
            'tsec_start': 'num',
            'tsec_end': 'num'
        }
    }

    def __init__(self):
        # Merge meta field descriptions into a single dictionary
        self.meta = {k: v for _, d in self.meta_sections.items() for k, v in d.items()}

        super().__init__()


class InstatGamesEvents(Model):

    table = 'football.instat_games_events'

    key = ['competition_id', 'day', 'game_id', 'event_id', 'sub_id']
    sort = ['competition_id', 'day', 'game_id', 'event_id', 'sub_id']

    # Separate meta field definitions into descriptive sections
    meta_sections = {
        'keys': {
            'competition_id': ['int', 3],
            'day': ['int', 1],
            'game_id': ['int', 3],
            'event_id': ['int', 3],
            'sub_id': ['int', 1]
        },
        'info': {
            'action_id': ['int', 3],
            'tuple_id': ['int', 3],
            'team': 'str',
            'player': 'str'
        },
        'event': {
            'split': ['int', 1],
            'minute': ['int', 2],
            'second': ['int', 2],
            'action': 'str',
            'event_type': 'str',
            'event': 'str',
            'success': ['int', 1],
            'outcome': 'str',
            'team_id': ['int', 3],
            'position': ['str', 3],
            'num': ['int', 1],
            'cx': 'num',
            'cy': 'num',
            'dnum': ['int', 1],
            'dx': 'num',
            'dy': 'num',
            'dst': 'num',
            'dadv': 'num'
        },
        'clip': {
            'tsec': 'num',
            'tsec_start': 'num',
            'tsec_end': 'num'
        }
    }

    def __init__(self):
        # Merge meta field descriptions into a single dictionary
        self.meta = {k: v for _, d in self.meta_sections.items() for k, v in d.items()}

        super().__init__()


class InstatGamesPlays(Model):

    table = 'football.instat_games_plays'

    key = ['competition_id', 'day', 'game_id', 'play_id']
    sort = ['competition_id', 'day', 'game_id', 'play_id']

    # Separate meta field definitions into descriptive sections
    meta_sections = {
        'keys': {
            'competition_id': ['int', 3],
            'day': ['int', 1],
            'game_id': ['int', 3],
            'play_id': ['int', 3]
        },
        'info': {
            'seq_id': ['int', 3],
            'team': 'str',
            'event_id': ['int', 3]
        },
        'play': {
            'split': ['int', 1],
            'minute': ['int', 2],
            'event_start': ['int', 3],
            'event_end': ['int', 3],
            'second_start': ['int', 2],
            'second_end': ['int', 2]
        },
        'result': {
            'team_id': ['int', 3],
            'play_type': 'str',
            'event_type': 'str',
            'event': 'str',
            'outcome': 'str'
        },
        'clip': {
            'tsec': 'num',
            'tsec_start': 'num',
            'tsec_end': 'num'
        }
    }

    def __init__(self):
        # Merge meta field descriptions into a single dictionary
        self.meta = {k: v for _, d in self.meta_sections.items() for k, v in d.items()}

        super().__init__()


class VeoGamesActions(Model):
    """
    Table ``football.veo_games_actions``: one row per row of a Veo events CSV, translated to the own frame.

    ``x`` and ``z`` are Veo's coordinates as they come (four decimals on a 0 to 1 scale), so they keep five decimals.
    """

    table = 'football.veo_games_actions'

    key = ['competition_id', 'day', 'game_id', 'event_id', 'action_id']
    sort = ['competition_id', 'day', 'game_id', 'event_id', 'action_id']

    # Separate meta field definitions into descriptive sections
    meta_sections = {
        'keys': {
            'competition_id': ['int', 3],
            'day': ['int', 1],
            'game_id': ['int', 3],
            'event_id': ['int', 3],
            'action_id': ['int', 3]
        },
        'info': {
            'veo_id': 'str',
            'team': 'str',
            'player': 'str'
        },
        'action': {
            'split': ['int', 1],
            'minute': ['int', 2],
            'second': ['int', 2],
            'action': 'str',
            'outcome': ['int', 1],
            'team_id': ['int', 3],
            'position': ['str', 3],
            'num': ['int', 1],
            'x': ['num', [8, 5]],
            'z': ['num', [8, 5]],
            'cx': 'num',
            'cy': 'num'
        },
        'target': {
            'dnum': ['int', 1],
            'dx': 'num',
            'dy': 'num',
            'dtsec': 'num',
            'distance': 'num',
            'degree': 'num',
            'shot_outcome': 'str',
            'assist': ['int', 1]
        },
        'clip': {
            'tsec': 'num',
            'tsec_start': 'num',
            'tsec_end': 'num'
        }
    }

    def __init__(self):
        """
        Merge the sections of ``meta_sections`` into ``meta`` and build the model.
        """
        # Merge meta field descriptions into a single dictionary
        self.meta = {k: v for _, d in self.meta_sections.items() for k, v in d.items()}

        super().__init__()


class VeoGamesEvents(Model):
    """
    Table ``football.veo_games_events``: the events built from the Veo actions of a game, in the Instat event model.
    """

    table = 'football.veo_games_events'

    key = ['competition_id', 'day', 'game_id', 'event_id', 'sub_id']
    sort = ['competition_id', 'day', 'game_id', 'event_id', 'sub_id']

    # Separate meta field definitions into descriptive sections
    meta_sections = {
        'keys': {
            'competition_id': ['int', 3],
            'day': ['int', 1],
            'game_id': ['int', 3],
            'event_id': ['int', 3],
            'sub_id': ['int', 1]
        },
        'info': {
            'action_id': ['int', 3],
            'tuple_id': ['int', 3],
            'team': 'str',
            'player': 'str'
        },
        'event': {
            'split': ['int', 1],
            'minute': ['int', 2],
            'second': ['int', 2],
            'action': 'str',
            'event_type': 'str',
            'event': 'str',
            'success': ['int', 1],
            'outcome': 'str',
            'team_id': ['int', 3],
            'position': ['str', 3],
            'num': ['int', 1],
            'cx': 'num',
            'cy': 'num',
            'dnum': ['int', 1],
            'dx': 'num',
            'dy': 'num',
            'dst': 'num',
            'dadv': 'num'
        },
        'clip': {
            'tsec': 'num',
            'tsec_start': 'num',
            'tsec_end': 'num'
        }
    }

    def __init__(self):
        """
        Merge the sections of ``meta_sections`` into ``meta`` and build the model.
        """
        # Merge meta field descriptions into a single dictionary
        self.meta = {k: v for _, d in self.meta_sections.items() for k, v in d.items()}

        super().__init__()


class InstatPlayersFp(Model):

    table = 'football.instat_players_fp'

    key = ['competition_id', 'team_id', 'num']
    sort = ['competition_id', 'team_id', 'num']

    meta_sections = {
        'keys': {
            'competition_id': ['int', 3],
            'team_id': ['int', 3],
            'num': ['int', 1]
        },
        'info': {
            'player': 'str',
            'position': ['cat', 3],
            'country': ['cat', 3],
            'age': ['int', 1],
            'height': ['int', 2],
            'weight': ['int', 2],
            'foot': ['cat', 5]
        },
        'main': {
            'instat_index': 'num',
            'played': 'num',
            'started': 'num',
            'minutes': 'num',
            'fouls_made': 'num',
            'fouls_received': 'num',
            'cards_yellow': 'num',
            'cards_red': 'num',
            'offsides': 'num',
            'actions': 'num',
            'actions_ok': 'num',
            'actions_rate': 'num'
        },
        'passes': {
            'passes': 'num',
            'passes_ok': 'num',
            'passes_rate': 'num',
            'passes_key': 'num',
            'passes_key_ok': 'num',
            'passes_key_rate': 'num',
            'crosses': 'num',
            'crosses_ok': 'num',
            'crosses_rate': 'num'
        },
        'chances': {
            'shots': 'num',
            'shots_ok': 'num',
            'shots_rate': 'num',
            'shots_wide': 'num',
            'shots_blocked': 'num',
            'shots_post': 'num',
            'penalties': 'num',
            'penalties_ok': 'num',
            'penalties_rate': 'num',
            'chances': 'num',
            'chances_ok': 'num',
            'chances_rate': 'num',
            'chances_created': 'num'
        },
        'goals': {
            'xg': 'num',
            'xg_per_shot': 'num',
            'xg_per_goal': 'num',
            'xg_rate': 'num',
            'xgt': 'num',
            'xgt_opp': 'num',
            'xg_net': 'num',
            'xg_def': 'num',
            'xg_def_per_shot': 'num',
            'xa': 'num',
            'xga': 'num',
            'goals': 'num',
            'goals_per_shot': 'num',
            'goals_won': 'num',
            'goals_won_per_shot': 'num',
            'assists': 'num',
            'goals_assists': 'num'
        },
        'posession': {
            'interceptions': 'num',
            'pickups': 'num',
            'losses': 'num',
            'losses_own': 'num',
            'recoveries': 'num',
            'recoveries_opp': 'num'
        },
        'duels': {
            'duels': 'num',
            'duels_ok': 'num',
            'duels_rate': 'num',
            'duels_def': 'num',
            'duels_def_ok': 'num',
            'duels_def_rate': 'num',
            'duels_off': 'num',
            'duels_off_ok': 'num',
            'duels_off_rate': 'num',
            'duels_up': 'num',
            'duels_up_ok': 'num',
            'duels_up_rate': 'num',
            'dribbles': 'num',
            'dribbles_ok': 'num',
            'dribbles_rate': 'num',
            'tackles': 'num',
            'tackles_ok': 'num',
            'tackles_rate': 'num'
        }
    }

    def __init__(self):
        # Merge meta field descriptions into a single dictionary
        self.meta = {k: v for _, d in self.meta_sections.items() for k, v in d.items()}

        super().__init__()

    def set_metrics(self, data: pd.DataFrame) -> pd.DataFrame:
        df = to_pandas(data, pdtype='DataFrame')

        if 'passes_key_rate' not in df.columns:
            df['passes_key_rate'] = np.nan

        rate_cols = [col for col in df.columns if '_rate' in col]
        for col in rate_cols:
            base_name = col.replace('_rate', '')
            if base_name not in df.columns:
                continue

            ok_name = base_name + '_ok'
            if ok_name not in df.columns:
                ok_name = base_name + '_shot'
                if ok_name not in df.columns:
                    ok_name = base_name + '_goal'
                    if ok_name not in df.columns:
                        continue

            df[col] = np.where(df[base_name] > 0, 100 * df[ok_name] / df[base_name], np.nan).round(2)

        df['xg_per_shot'] = np.where(df['shots'] > 0, df['xg'] / df['shots'], np.nan).round(2)
        df['xg_per_goal'] = np.where(df['goals'] > 0, df['xg'] / df['goals'], np.nan).round(2)
        df['goals_per_shot'] = np.where(df['shots'] > 0, df['goals'] / df['shots'], np.nan).round(2)
        df['goals_won'] = (df['goals'] - df['xg']).round(2)
        df['goals_won_per_shot'] = (df['goals_per_shot'] - df['xg_per_shot']).round(2)
        df['xga'] = (df['xg'] + df['xa']).round()
        df['goals_assists'] = (df['goals'] + df['assists']).round()

        return df


class InstatPlayersGk(Model):

    table = 'football.instat_players_gk'

    key = ['competition_id', 'team_id', 'num']
    sort = ['competition_id', 'team_id', 'num']

    meta_sections = {
        'keys': {
            'competition_id': ['int', 3],
            'team_id': ['int', 3],
            'num': ['int', 1]
        },
        'info': {
            'player': 'str',
            'position': ['cat', 3],
            'country': ['cat', 3],
            'age': ['int', 1],
            'height': ['int', 2],
            'weight': ['int', 2],
            'foot': ['cat', 5]
        },
        'main': {
            'instat_index': 'num',
            'played': 'num',
            'started': 'num',
            'minutes': 'num',
            'clean_sheets': 'num',
            'fouls_made': 'num'
        },
        'passes': {
            'passes': 'num',
            'passes_ok': 'num',
            'passes_rate': 'num',
            'passes_key': 'num',
            'passes_key_ok': 'num',
            'passes_key_rate': 'num',
            'passes_foot': 'num',
            'passes_foot_ok': 'num',
            'passes_foot_rate': 'num',
            'passes_hand': 'num',
            'passes_hand_ok': 'num',
            'passes_hand_rate': 'num',
            'passes_sp': 'num',
            'passes_sp_ok': 'num',
            'passes_sp_rate': 'num',
            'passes_short': 'num',
            'passes_short_ok': 'num',
            'passes_short_rate': 'num',
            'passes_medium': 'num',
            'passes_medium_ok': 'num',
            'passes_medium_rate': 'num',
            'passes_long': 'num',
            'passes_long_ok': 'num',
            'passes_long_rate': 'num'
        },
        'chances': {
            'interceptions': 'num',
            'interceptions_ok': 'num',
            'interceptions_rate': 'num',
            'saves_up': 'num',
            'saves_down': 'num',
            'shots': 'num',
            'shots_on_target': 'num',
            'shots_saved': 'num',
            'shots_rate': 'num',
            'shots_saved_super': 'num',
            'shots_close': 'num',
            'shots_close_on_target': 'num',
            'shots_close_saved': 'num',
            'shots_close_rate': 'num',
            'shots_mid': 'num',
            'shots_mid_on_target': 'num',
            'shots_mid_saved': 'num',
            'shots_mid_rate': 'num',
            'shots_long': 'num',
            'shots_long_on_target': 'num',
            'shots_long_saved': 'num',
            'shots_long_rate': 'num',
            'free_kicks': 'num',
            'free_kicks_goal': 'num',
            'free_kicks_rate': 'num',
            'penalties': 'num',
            'penalties_saved': 'num',
            'penalties_rate': 'num'
        },
        'goals': {
            'xg': 'num',
            'xg_per_shot': 'num',
            'xg_per_goal': 'num',
            'xg_per_shot_saved': 'num',
            'xg_rate': 'num',
            'goals': 'num',
            'goals_per_shot': 'num',
            'goals_won': 'num',
            'goals_won_per_shot': 'num'
        },
        'attacks': {
            'attacks_sp': 'num',
            'attacks_sp_shot': 'num',
            'attacks_sp_rate': 'num',
            'attacks_free_kick': 'num',
            'attacks_free_kick_shot': 'num',
            'attacks_free_kick_rate': 'num',
            'attacks_corner': 'num',
            'attacks_corner_shot': 'num',
            'attacks_corner_rate': 'num',
            'attacks_throwin': 'num',
            'attacks_throwin_shot': 'num',
            'attacks_throwin_rate': 'num'
        }
    }

    def __init__(self):
        # Merge meta field descriptions into a single dictionary
        self.meta = {k: v for _, d in self.meta_sections.items() for k, v in d.items()}

        super().__init__()

    def set_metrics(self, data: pd.DataFrame) -> pd.DataFrame:
        df = to_pandas(data, pdtype='DataFrame')

        if 'passes_key_rate' not in df.columns:
            df['passes_key_rate'] = np.nan

        rate_cols = [col for col in df.columns if '_rate' in col]
        for col in rate_cols:
            base_name = col.replace('_rate', '')
            if base_name not in df.columns:
                continue

            ok_name = base_name + '_ok'
            if ok_name not in df.columns:
                ok_name = base_name + '_shot'
                if ok_name not in df.columns:
                    ok_name = base_name + '_goal'
                    if ok_name not in df.columns:
                        continue

            df[col] = np.where(df[base_name] > 0, 100 * df[ok_name] / df[base_name], np.nan).round(2)

        df['xg_per_shot'] = np.where(df['shots'] > 0, df['xg'] / df['shots'], np.nan).round(2)
        df['xg_per_goal'] = np.where(df['goals'] > 0, df['xg'] / df['goals'], np.nan).round(2)
        df['goals_per_shot'] = np.where(df['shots'] > 0, df['goals'] / df['shots'], np.nan).round(2)
        df['goals_won'] = (df['goals'] - df['xg']).round(2)
        df['goals_won_per_shot'] = (df['goals_per_shot'] - df['xg_per_shot']).round(2)

        return df


class InstatGamesPlayersFp(Model):

    table = 'football.instat_games_players_fp'

    key = ['competition_id', 'day', 'game_id', 'split', 'num']
    sort = ['competition_id', 'day', 'game_id', 'split', 'num']

    meta_sections = {
        'keys': {
            'competition_id': ['int', 3],
            'day': ['int', 1],
            'game_id': ['int', 3],
            'split': ['int', 1],
            'num': ['int', 1]
        },
        'info': {
            'player': 'str',
            'team_id': ['int', 3],
            'position': ['cat', 3]
        },
        'main': {
            'instat_index': 'num',
            'played': 'num',
            'started': 'num',
            'minutes': 'num',
            'fouls_made': 'num',
            'fouls_received': 'num',
            'cards_yellow': 'num',
            'cards_red': 'num',
            'offsides': 'num',
            'actions': 'num',
            'actions_ok': 'num',
            'actions_rate': 'num'
        },
        'passes': {
            'passes': 'num',
            'passes_ok': 'num',
            'passes_rate': 'num',
            'passes_key': 'num',
            'passes_key_ok': 'num',
            'passes_key_rate': 'num',
            'crosses': 'num',
            'crosses_ok': 'num',
            'crosses_rate': 'num'
        },
        'chances': {
            'shots': 'num',
            'shots_ok': 'num',
            'shots_rate': 'num',
            'shots_wide': 'num',
            'shots_blocked': 'num',
            'shots_post': 'num',
            'chances': 'num',
            'chances_ok': 'num',
            'chances_rate': 'num',
            'chances_created': 'num'
        },
        'goals': {
            'xg': 'num',
            'xg_per_shot': 'num',
            'xg_per_goal': 'num',
            'xg_rate': 'num',
            'xgt': 'num',
            'xgt_opp': 'num',
            'xg_net': 'num',
            'xg_def': 'num',
            'xg_def_per_shot': 'num',
            'xa': 'num',
            'xga': 'num',
            'goals': 'num',
            'goals_per_shot': 'num',
            'goals_won': 'num',
            'goals_won_per_shot': 'num',
            'assists': 'num',
            'goals_assists': 'num'
        },
        'posession': {
            'interceptions': 'num',
            'pickups': 'num',
            'losses': 'num',
            'losses_own': 'num',
            'recoveries': 'num',
            'recoveries_opp': 'num'
        },
        'duels': {
            'duels': 'num',
            'duels_ok': 'num',
            'duels_rate': 'num',
            'duels_def': 'num',
            'duels_def_ok': 'num',
            'duels_def_rate': 'num',
            'duels_off': 'num',
            'duels_off_ok': 'num',
            'duels_off_rate': 'num',
            'duels_up': 'num',
            'duels_up_ok': 'num',
            'duels_up_rate': 'num',
            'dribbles': 'num',
            'dribbles_ok': 'num',
            'dribbles_rate': 'num',
            'tackles': 'num',
            'tackles_ok': 'num',
            'tackles_rate': 'num'
        }
    }

    def __init__(self):
        # Merge meta field descriptions into a single dictionary
        self.meta = {k: v for _, d in self.meta_sections.items() for k, v in d.items()}

        super().__init__()

    def set_metrics(self, data: pd.DataFrame) -> pd.DataFrame:
        df = to_pandas(data, pdtype='DataFrame')

        if 'passes_key_rate' not in df.columns:
            df['passes_key_rate'] = np.nan

        rate_cols = [col for col in df.columns if '_rate' in col]
        for col in rate_cols:
            base_name = col.replace('_rate', '')
            if base_name not in df.columns:
                continue

            ok_name = base_name + '_ok'
            if ok_name not in df.columns:
                ok_name = base_name + '_shot'
                if ok_name not in df.columns:
                    ok_name = base_name + '_goal'
                    if ok_name not in df.columns:
                        continue

            df[col] = np.where(df[base_name] > 0, 100 * df[ok_name] / df[base_name], np.nan).round(2)

        df['xg_per_shot'] = np.where(df['shots'] > 0, df['xg'] / df['shots'], np.nan).round(2)
        df['xg_per_goal'] = np.where(df['goals'] > 0, df['xg'] / df['goals'], np.nan).round(2)
        df['goals_per_shot'] = np.where(df['shots'] > 0, df['goals'] / df['shots'], np.nan).round(2)
        df['goals_won'] = (df['goals'] - df['xg']).round(2)
        df['goals_won_per_shot'] = (df['goals_per_shot'] - df['xg_per_shot']).round(2)
        df['xga'] = (df['xg'] + df['xa']).round()
        df['goals_assists'] = (df['goals'] + df['assists']).round()

        return df


class InstatGamesPlayersGk(Model):

    table = 'football.instat_games_players_gk'

    key = ['competition_id', 'day', 'game_id', 'split', 'num']
    sort = ['competition_id', 'day', 'game_id', 'split', 'num']

    meta_sections = {
        'keys': {
            'competition_id': ['int', 3],
            'day': ['int', 1],
            'game_id': ['int', 3],
            'split': ['int', 1],
            'num': ['int', 1]
        },
        'info': {
            'player': 'str',
            'team_id': ['int', 3],
            'position': ['cat', 3]
        },
        'main': {
            'instat_index': 'num',
            'played': 'num',
            'started': 'num',
            'minutes': 'num',
            'clean_sheets': 'num',
            'fouls_made': 'num',
            'cards_yellow': 'num',
            'cards_red': 'num'
        },
        'passes': {
            'passes': 'num',
            'passes_ok': 'num',
            'passes_rate': 'num',
            'passes_key': 'num',
            'passes_key_ok': 'num',
            'passes_key_rate': 'num',
            'passes_foot': 'num',
            'passes_foot_ok': 'num',
            'passes_foot_rate': 'num',
            'passes_hand': 'num',
            'passes_hand_ok': 'num',
            'passes_hand_rate': 'num',
            'passes_sp': 'num',
            'passes_sp_ok': 'num',
            'passes_sp_rate': 'num',
            'passes_short': 'num',
            'passes_short_ok': 'num',
            'passes_short_rate': 'num',
            'passes_medium': 'num',
            'passes_medium_ok': 'num',
            'passes_medium_rate': 'num',
            'passes_long': 'num',
            'passes_long_ok': 'num',
            'passes_long_rate': 'num'
        },
        'chances': {
            'interceptions': 'num',
            'interceptions_ok': 'num',
            'interceptions_rate': 'num',
            'saves_up': 'num',
            'saves_down': 'num',
            'shots': 'num',
            'shots_on_target': 'num',
            'shots_saved': 'num',
            'shots_rate': 'num',
            'shots_saved_super': 'num',
            'shots_close': 'num',
            'shots_close_on_target': 'num',
            'shots_close_saved': 'num',
            'shots_close_rate': 'num',
            'shots_mid': 'num',
            'shots_mid_on_target': 'num',
            'shots_mid_saved': 'num',
            'shots_mid_rate': 'num',
            'shots_long': 'num',
            'shots_long_on_target': 'num',
            'shots_long_saved': 'num',
            'shots_long_rate': 'num',
            'free_kicks': 'num',
            'free_kicks_goal': 'num',
            'free_kicks_rate': 'num',
            'penalties': 'num',
            'penalties_saved': 'num',
            'penalties_rate': 'num'
        },
        'goals': {
            'xg': 'num',
            'xg_per_shot': 'num',
            'xg_per_goal': 'num',
            'xg_per_shot_saved': 'num',
            'xg_rate': 'num',
            'goals': 'num',
            'goals_per_shot': 'num',
            'goals_won': 'num',
            'goals_won_per_shot': 'num'
        },
        'attacks': {
            'attacks_sp': 'num',
            'attacks_sp_shot': 'num',
            'attacks_sp_rate': 'num',
            'attacks_free_kick': 'num',
            'attacks_free_kick_shot': 'num',
            'attacks_free_kick_rate': 'num',
            'attacks_corner': 'num',
            'attacks_corner_shot': 'num',
            'attacks_corner_rate': 'num',
            'attacks_throwin': 'num',
            'attacks_throwin_shot': 'num',
            'attacks_throwin_rate': 'num'
        }
    }

    def __init__(self):
        # Merge meta field descriptions into a single dictionary
        self.meta = {k: v for _, d in self.meta_sections.items() for k, v in d.items()}

        super().__init__()

    def set_metrics(self, data: pd.DataFrame) -> pd.DataFrame:
        df = to_pandas(data, pdtype='DataFrame')

        if 'passes_key_rate' not in df.columns:
            df['passes_key_rate'] = np.nan

        rate_cols = [col for col in df.columns if '_rate' in col]
        for col in rate_cols:
            base_name = col.replace('_rate', '')
            if base_name not in df.columns:
                continue

            ok_name = base_name + '_ok'
            if ok_name not in df.columns:
                ok_name = base_name + '_shot'
                if ok_name not in df.columns:
                    ok_name = base_name + '_goal'
                    if ok_name not in df.columns:
                        continue

            df[col] = np.where(df[base_name] > 0, 100 * df[ok_name] / df[base_name], np.nan).round(2)

        df['xg_per_shot'] = np.where(df['shots'] > 0, df['xg'] / df['shots'], np.nan).round(2)
        df['xg_per_goal'] = np.where(df['goals'] > 0, df['xg'] / df['goals'], np.nan).round(2)
        df['goals_per_shot'] = np.where(df['shots'] > 0, df['goals'] / df['shots'], np.nan).round(2)
        df['goals_won'] = (df['goals'] - df['xg']).round(2)
        df['goals_won_per_shot'] = (df['goals_per_shot'] - df['xg_per_shot']).round(2)

        return df


class CatapultSessions(Model):

    table = 'football.catapult_sessions'

    key = ['competition_id', 'day', 'game_id', 'team_id', 'split', 'player_id']
    sort = ['competition_id', 'day', 'game_id', 'team_id', 'split', 'player_id']

    meta_sections = {
        'keys': {
            'competition_id': ['int', 3],
            'day': ['int', 1],
            'game_id': ['int', 3],
            'team_id': ['int', 3],
            'split': ['int', 1],
            'player_id': ['int', 3, False]
        },
        'info': {
            'date': 'dtd',
            'session': 'cat',
            'player': 'cat'
        },
        'main': {
            'played': 'num',
            'time': 'num',
            'distance': 'num',
            'distance_sprint': 'num',
            'power_plays': 'num',
            'energy_kcal': 'num',
            'impacts': 'num',
            'player_load': 'num',
            'top_speed': 'num',
            'distance_per_min': 'num',
            'power_score': 'num',
            'work_ratio': 'num',
            'max_deceleration': 'num',
            'max_acceleration': 'num'
        },
        'distance_speed': {
            'distance_speed_1': 'num',
            'distance_speed_2': 'num',
            'distance_speed_3': 'num',
            'distance_speed_4': 'num',
            'distance_speed_5': 'num'
        },
        'time_speed': {
            'time_speed_1': 'num',
            'time_speed_2': 'num',
            'time_speed_3': 'num',
            'time_speed_4': 'num',
            'time_speed_5': 'num'
        },
        'impacts': {
            'impacts_1': 'num',
            'impacts_2': 'num',
            'impacts_3': 'num',
            'impacts_4': 'num',
            'impacts_5': 'num'
        },
        'power_plays': {
            'power_plays_1': 'num',
            'power_plays_2': 'num',
            'power_plays_3': 'num',
            'power_plays_4': 'num',
            'power_plays_5': 'num'
        },
        'distance_deceleration': {
            'distance_deceleration_1': 'num',
            'distance_deceleration_2': 'num',
            'distance_deceleration_3': 'num',
            'distance_deceleration_4': 'num',
            'distance_deceleration_5': 'num'
        },
        'time_deceleration': {
            'time_deceleration_1': 'num',
            'time_deceleration_2': 'num',
            'time_deceleration_3': 'num',
            'time_deceleration_4': 'num',
            'time_deceleration_5': 'num'
        },
        'distance_acceleration': {
            'distance_acceleration_1': 'num',
            'distance_acceleration_2': 'num',
            'distance_acceleration_3': 'num',
            'distance_acceleration_4': 'num',
            'distance_acceleration_5': 'num'
        },
        'time_acceleration': {
            'time_acceleration_1': 'num',
            'time_acceleration_2': 'num',
            'time_acceleration_3': 'num',
            'time_acceleration_4': 'num',
            'time_acceleration_5': 'num'
        },
        'distance_power_score': {
            'distance_power_score_1': 'num',
            'distance_power_score_2': 'num',
            'distance_power_score_3': 'num',
            'distance_power_score_4': 'num',
            'distance_power_score_5': 'num',
            'distance_power_score_6': 'num',
            'distance_power_score_7': 'num',
            'distance_power_score_8': 'num',
            'distance_power_score_9': 'num',
            'distance_power_score_10': 'num',
            'distance_power_score_11': 'num'
        },
        'time_power_score': {
            'time_power_score_1': 'num',
            'time_power_score_2': 'num',
            'time_power_score_3': 'num',
            'time_power_score_4': 'num',
            'time_power_score_5': 'num',
            'time_power_score_6': 'num',
            'time_power_score_7': 'num',
            'time_power_score_8': 'num',
            'time_power_score_9': 'num',
            'time_power_score_10': 'num',
            'time_power_score_11': 'num'
        },
        'accelerations': {
            'accelerations_1': 'num',
            'accelerations_2': 'num',
            'accelerations_3': 'num',
            'accelerations_4': 'num',
            'accelerations_5': 'num'
        },
        'decelerations': {
            'decelerations_1': 'num',
            'decelerations_2': 'num',
            'decelerations_3': 'num',
            'decelerations_4': 'num',
            'decelerations_5': 'num'
        }
    }

    def __init__(self):
        # Merge meta field descriptions into a single dictionary
        self.meta = {k: v for _, d in self.meta_sections.items() for k, v in d.items()}

        super().__init__()
