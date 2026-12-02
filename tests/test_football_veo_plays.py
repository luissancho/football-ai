from mtpy.lib import veo
from tests.veo_samples import make_game


def test_make_game_gives_actions_and_events_of_the_same_moments():
    """Cada fila es una acción, y las que traen event_type dan además un evento con el mismo action_id."""
    actions, events = make_game(
        {'action': 'pass', 'event_type': 'pass', 'success': 1},
        {'action': 'out_of_play', 'team_id': 2},
        {'action': 'throw_in', 'team_id': 2, 'tsec': 30.05},
    )
    assert actions['action'].tolist() == ['pass', 'out_of_play', 'throw_in']
    assert list(events.columns) == veo.EVENT_COLUMNS and len(events) == 1
    assert events.loc[0, ['action_id', 'event_type', 'event', 'success', 'sub_id']].tolist() == [1, 'pass', 'pass', 1, 1]
    assert 'event_type' not in actions.columns
