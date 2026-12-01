import pandas as pd

from ..core.worker import Job
from ..lib import reference
from ..models import football as models


class Reference(Job):
    """
    Load the reference data of a season (competition, teams, links and games) from ``data/reference``.

    Without ``apply`` it only shows the plan of missing rows; with it, it writes them.
    """

    def __init__(self):
        super().__init__()

        self.lines: list[str] = []

    def show(self, line: str) -> None:
        """
        Print a line, log it and keep it in ``lines``.

        Parameters
        ----------
        line : str
            Text to show.
        """
        print(line)
        self.log('info', line)
        self.lines.append(line)

    def write_frame(self, model: models.Model, frame: pd.DataFrame) -> None:
        """
        Upsert a frame into the table of ``model``, in the same sequence as ``Pipeline.upsert_task``.

        Parameters
        ----------
        model : Model
            Target model.
        frame : pd.DataFrame
            Rows to write, already complete.
        """
        data = model.format_data(frame, int_type='nullable', bin_type='nullable', obj_type='json', sort=True)

        if model.stage:
            model.stage_write(data)
            model.upsert()
            model.stage_clean()
        else:
            model.upsert(data)

    def run(self, key: str = None, apply: bool = False, **kwargs) -> None:
        """
        Show the plan of reference rows missing for a season and, with ``apply``, write it.

        Parameters
        ----------
        key : str
            Season key, ``<tournament>-<season>``, for example ``es-2627``.
        apply : bool
            Write the plan; without it nothing is written.
        """
        if not key:
            raise ValueError('Falta el parámetro "key" (<torneo>-<temporada>), por ejemplo es-2627')

        self.lines = []
        sheet = reference.read_competitions_teams(self.app.data, key)
        calendar = reference.read_teams_games(self.app.data, key)
        competitions, teams, links, games = (
            model.get_results(formatted=True) for model in
            (models.Competitions(), models.Teams(), models.CompetitionsTeams(), models.TeamsGames())
        )
        plan = reference.build_plan(sheet, calendar, competitions, teams, links, games)

        for line in reference.describe_plan(plan):
            self.show(line)

        names = ('competitions', 'teams', 'competitions_teams', 'teams_games')
        if all(len(plan[name]) == 0 for name in names):
            self.show('No hay nada que escribir')
            return
        if not apply:
            self.show('No se ha escrito nada. Para aplicar el plan, repite con "apply": true')
            return

        if len(plan['competitions']) > 0:
            self.write_frame(models.Competitions(), plan['competitions'])
        if len(plan['teams']) > 0:
            self.write_frame(models.Teams(), plan['teams'])
        if len(plan['competitions_teams']) > 0:
            model = models.CompetitionsTeams()
            values = ', '.join(f'({int(row.competition_id)}, {int(row.team_id)})'
                               for row in plan['competitions_teams'].itertuples())
            model.execute(f'INSERT INTO {model.table} ("competition_id", "team_id") VALUES {values} '
                          'ON CONFLICT DO NOTHING')
        if len(plan['teams_games']) > 0:
            self.write_frame(models.TeamsGames(), plan['teams_games'])

        for model in (models.Competitions(), models.Teams(), models.TeamsGames()):
            model.reset_autokey()

        self.show('Plan aplicado')
