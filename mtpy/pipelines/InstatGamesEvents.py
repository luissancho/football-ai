from ..models import football as models
from ..core.worker import Pipeline
from ..core.services import instat
from ..lib.utils import get_competition, get_competitions_teams, get_games_chunks


class InstatGamesEvents(Pipeline):

    def __init__(self):
        super().__init__()

        self.pipes = {
            'bulk': {
                'Setup': ['setup'],
                'Load': ['build', 'upsert']
            },
            'rebulk': {
                'Setup': ['setup'],
                'Load': ['build', 'upsert']
            },
            'remove': {
                'Setup': ['setup'],
                'Load': ['build', 'remove']
            }
        }

        self.ckey = None
        self.comp = None
        self.cteams = None
        self.cgame = None
        self.verbose = 0
        self.game = None

    def get_chunks(self):
        game_ids = models.InstatGamesActions().get_agg(query={
            'columns': 'game_id',
            'groupby': 'game_id'
        }).game_id.astype(str).tolist()

        return get_games_chunks(game_ids)

    def setup_task(self, **kwargs):
        self.verbose = kwargs.get('verbose', 0)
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

        self.game = instat.InstatGameEvents(verbose=self.verbose).setup_game(self.cgame['game_id'])

        return self

    def build_task(self, **kwargs):
        self.game.build_game(download_actions=True, build_events=True)

    def upsert_task(self, **kwargs):
        self.game.save_game()

        return self

    def remove_task(self, **kwargs):
        self.game.remove_game()

        return self
