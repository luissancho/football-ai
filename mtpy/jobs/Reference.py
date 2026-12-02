import pandas as pd

from ..core.worker import Job
from ..lib import reference
from ..models import football as models


class Reference(Job):
    """
    Load the reference data of a season (competition, teams, links and games) from ``data/reference``, and the
    labels of Veo's vocabulary from ``data/reference/veo-models.csv`` when that file exists.

    Without ``apply`` it only shows the plan of missing rows; with it, it writes them.
    """

    def __init__(self):
        """
        Build the job with no lines shown yet.
        """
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
        Upsert a frame into the table of ``model`` with one statement, never through the stage area.

        The frame is formatted as ``Pipeline.run`` formats a target and handed to ``model.upsert`` as data, which
        sends ``INSERT INTO <table> ("<columns>") VALUES … ON CONFLICT (<key>) DO UPDATE SET …`` on the model's
        key (``id`` for the season tables, ``model`` and ``pos`` for ``veo_models``) whether the adapter has a
        stage area or not: no ``COPY``, no clone of the table and no ``DELETE``. The table needs a unique index on
        that key.

        Parameters
        ----------
        model : Model
            Target model.
        frame : pd.DataFrame
            Rows to write, already complete.
        """
        data = model.format_data(frame, int_type='nullable', bin_type='nullable', obj_type='json', sort=True)

        model.upsert(data)

    def run(self, key: str = None, apply: bool = False, **kwargs) -> None:
        """
        Show the plan of reference rows missing for a season and, with ``apply``, write it.

        Whatever the ``key``, the labels of Veo's vocabulary in ``data/reference/veo-models.csv`` are read too, when
        that file exists: the plan adds the number of new or changed labels, and ``apply`` writes them to
        ``veo_models`` after the season, never deleting a stored label.

        With ``apply`` the sequences of ``competitions``, ``teams`` and ``teams_games`` are reset after writing,
        and also when there is nothing to write, so that a run that failed before resetting them is mended by the
        next one.

        Parameters
        ----------
        key : str
            Season key, ``<tournament>-<season>``, for example ``es-2627``.
        apply : bool
            ``True`` writes the plan; ``False`` (the default) only shows it.

        Raises
        ------
        ValueError
            If ``key`` is missing or ``apply`` is not a boolean, before anything is read.
        """
        if not key:
            raise ValueError('Falta el parámetro "key" (<torneo>-<temporada>), por ejemplo es-2627')
        if apply is not True and apply is not False:
            raise ValueError('El parámetro "apply" debe ser true o false')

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

        labels = reference.read_veo_models(self.app.data)
        if labels is not None:
            labels = reference.plan_veo_models(labels, models.VeoModels().get_results(formatted=True))
            self.show(f'Etiquetas de Veo nuevas o cambiadas: {len(labels)}')

        names = ('competitions', 'teams', 'competitions_teams', 'teams_games')
        if all(len(plan[name]) == 0 for name in names) and (labels is None or labels.empty):
            if apply:
                self.reset_sequences()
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
        if labels is not None and not labels.empty:
            self.write_frame(models.VeoModels(), labels)

        self.reset_sequences()

        self.show('Plan aplicado')

    def reset_sequences(self) -> None:
        """
        Reset the sequences of ``competitions``, ``teams`` and ``teams_games``, in that order, to their highest ``id``.
        """
        for model in (models.Competitions(), models.Teams(), models.TeamsGames()):
            model.reset_autokey()
