import pandas as pd

from ..models.football import VeoGamesActions as mSource, VeoGamesEvents as mTarget

# The registry of this package resolves the name to the class, whichever way the submodule was imported before
from . import VeoGamesActions as ParentPipeline

from ..lib import veo


class VeoGamesEvents(ParentPipeline):
    """
    Translate the Veo actions of a game, already loaded in the database, into events.

    Setup, removal, chunk listing and failure handling are those of the pipeline of the actions; here the source is
    the actions table and the target is the events table.
    """

    source = mSource
    target = mTarget

    def read_task(self, **kwargs) -> 'VeoGamesEvents':
        """
        Read from the database the actions of the game found by `setup_task`.

        When the game has no actions loaded the run ends as failed, before anything is deleted.

        Parameters
        ----------
        kwargs : dict
            Task arguments passed by the pipeline run (`chunk`, `position`).

        Returns
        -------
        Self
            The pipeline, so that tasks can be chained.
        """
        filters = [
            'competition_id = {}'.format(self.cgame['competition_id']),
            'day = {}'.format(self.cgame['day']),
            'game_id = {}'.format(self.cgame['id'])
        ]

        self.data = self.source.get_results(query={'filters': filters}, formatted=True)

        if self.data is None or len(self.data) == 0:
            self.fail(
                'El partido no tiene acciones cargadas: ejecuta antes veo_games_actions para {}'.format(
                    kwargs.get('chunk', None)
                )
            )

        return self

    def transform_task(self, **kwargs) -> 'VeoGamesEvents':
        """
        Translate the actions into events and write the run summary.

        The summary (`self.line`) has the number of events by type, in alphabetical order, and, when there are any,
        the events whose success is unknown.

        Parameters
        ----------
        kwargs : dict
            Task arguments passed by the pipeline run (`chunk`, `position`).

        Returns
        -------
        Self
            The pipeline, so that tasks can be chained.
        """
        events = veo.build_events(self.data)

        if len(events) == 0:
            self.fail('De las acciones del partido no sale ningún evento')

        self.data = events

        def count(frame: pd.DataFrame) -> str:
            """Events of `frame` by type, as `<type> <n>, ...` in alphabetical order."""
            return ', '.join('{} {}'.format(name, n) for name, n in frame['event_type'].value_counts().sort_index().items())

        lines = ['{}: {} eventos de Veo ({})'.format(kwargs.get('chunk', None), len(events), count(events))]

        unknown = events[events['success'].isna()]
        if len(unknown) > 0:
            lines.append('Sin éxito conocido: {}'.format(count(unknown)))

        self.line = lines

        return self
