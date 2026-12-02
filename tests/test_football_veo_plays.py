import pandas as pd
import pytest

from mtpy.lib import veo, veo_plays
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


def plays_of(*rows: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build a synthetic game with ``make_game`` and cut it into plays.

    Parameters
    ----------
    *rows : dict
        Rows of ``make_game``.

    Returns
    -------
    tuple[pd.DataFrame, pd.DataFrame]
        The plays and the events with their play, as ``build_plays`` returns them.
    """
    return veo_plays.build_plays(*make_game(*rows))


def test_build_plays_returns_the_columns_of_plays_and_of_events():
    """Las jugadas llevan PLAY_COLUMNS y los eventos, todos y en su orden, EVENT_PLAY_COLUMNS al final."""
    actions, events = make_game({'event_type': 'pass', 'success': 1}, {'event_type': 'pass', 'success': 1})
    plays, played = veo_plays.build_plays(actions, events)
    assert list(plays.columns) == veo_plays.PLAY_COLUMNS
    assert plays['play_id'].tolist() == [1]
    assert list(played.columns) == [*veo.EVENT_COLUMNS, *veo_plays.EVENT_PLAY_COLUMNS]
    assert played['action_id'].tolist() == events['action_id'].tolist()
    assert str(played['play_id'].dtype) == 'Int64'


def test_a_loose_touch_of_the_rival_does_not_cut_the_play():
    """Un duelo del rival sin success entre dos pases completados no corta la jugada del equipo 1."""
    plays, events = plays_of(
        {'event_type': 'pass', 'success': 1},
        {'action': 'duel', 'team_id': 2, 'event_type': 'duel'},
        {'event_type': 'pass', 'success': 1},
    )
    assert len(plays) == 1 and plays.loc[0, 'team_id'] == 1
    assert events['play_id'].tolist() == [1, 1, 1]
    assert events['play_team_id'].tolist() == [1, 1, 1]


def test_a_possession_event_of_the_rival_starts_its_play():
    """Una intercepción con success 1 del rival abre su jugada y cierra la anterior en ese instante, con end rival."""
    plays, events = plays_of(
        {'event_type': 'pass', 'success': 1},
        {'action': 'interception', 'team_id': 2, 'event_type': 'interception', 'success': 1,
         'outcome': 'recovery'},
    )
    assert plays['team_id'].tolist() == [1, 2]
    assert plays.loc[0, 'end'] == 'rival'
    assert plays.loc[0, 'tsec_end'] == events.loc[1, 'tsec'] == plays.loc[1, 'tsec_start']
    assert events['play_id'].tolist() == [1, 2]


def test_an_event_with_empty_success_is_not_possession_and_a_won_tackle_is():
    """Un pickup con success vacío no abre jugada, y una entrada ganada (outcome recovery) sí."""
    actions, events = make_game(
        {'event_type': 'pass', 'success': 1},
        {'action': 'possession', 'team_id': 2, 'event_type': 'pickup'},
        {'action': 'tackle', 'team_id': 2, 'event_type': 'duel', 'event': 'tackle', 'success': 1,
         'outcome': 'recovery'},
    )
    assert veo_plays.is_possession(events).tolist() == [True, False, True]
    plays, played = veo_plays.build_plays(actions, events)
    assert plays['team_id'].tolist() == [1, 2]
    assert plays['tsec_start'].tolist() == [10, 30]
    assert played['play_id'].tolist() == [1, 1, 2]


def test_a_restart_starts_a_play_even_if_lost_at_once():
    """Un saque abre una jugada del equipo que saca aunque pierda el balón enseguida."""
    plays, events = plays_of(
        {'event_type': 'pass', 'success': 1, 'tsec': 10},
        {'action': 'out_of_play', 'tsec': 20},
        {'action': 'throw_in', 'team_id': 2, 'tsec': 30},
        {'team_id': 2, 'tsec': 30.05, 'event_type': 'pass', 'event': 'throwin', 'success': 0},
        {'action': 'interception', 'tsec': 32, 'event_type': 'interception', 'success': 1, 'outcome': 'recovery'},
    )
    assert plays['team_id'].tolist() == [1, 2, 1]
    assert plays['end'].tolist()[:2] == ['out_of_play', 'rival']
    assert plays.loc[0, 'tsec_end'] == 20
    assert plays.loc[1, 'restart'] == 'throw_in' and plays['restart'].drop(index=1).isna().all()
    assert events['play_id'].tolist() == [1, 2, 3]


def test_a_lone_restart_starts_its_play_at_the_restart():
    """Un saque suelto abre la jugada de su equipo en el tsec del saque, no en el del pase que lo ejecuta."""
    plays, events = plays_of(
        {'event_type': 'pass', 'success': 1, 'tsec': 10},
        {'action': 'out_of_play', 'tsec': 20},
        {'action': 'goal_kick', 'team_id': 2, 'tsec': 30},
        {'team_id': 2, 'tsec': 32, 'event_type': 'pass', 'event': 'goal_kick', 'success': 1},
    )
    assert plays['team_id'].tolist() == [1, 2]
    assert plays.loc[1, 'restart'] == 'goal_kick' and plays.loc[1, 'tsec_start'] == 30
    assert events['play_id'].tolist() == [1, 2]


def test_a_pass_noted_before_its_restart_does_not_make_a_play_of_its_own():
    """Un pase apuntado justo antes de su saque, en el mismo event_id, va en la jugada del saque y no hace otra."""
    plays, events = plays_of(
        {'event_type': 'pass', 'success': 1, 'tsec': 10},
        {'action': 'out_of_play', 'tsec': 20},
        {'team_id': 2, 'tsec': 30, 'event_type': 'pass', 'event': 'throwin', 'success': 1},
        {'action': 'throw_in', 'team_id': 2, 'tsec': 30.1},
    )
    assert plays['team_id'].tolist() == [1, 2]
    assert plays.loc[1, 'restart'] == 'throw_in' and plays.loc[1, 'tsec_start'] == 30
    assert events['play_id'].tolist() == [1, 2]


@pytest.mark.parametrize('kick_first', [False, True])
def test_a_foul_cuts_the_play_only_when_a_restart_follows(kick_first):
    """Una falta corta la jugada si lo siguiente con el balón es un saque, y no si el juego sigue (ventaja)."""
    restart = [{'action': 'free_kick', 'tsec': 30}, {'tsec': 30.05, 'event_type': 'pass', 'success': 1}]
    if kick_first:
        restart = [{'tsec': 30, 'event_type': 'pass', 'success': 1}, {'action': 'free_kick', 'tsec': 30.05}]
    foul = {'action': 'foul', 'team_id': 2, 'tsec': 20, 'event_type': 'foul', 'success': 0, 'outcome': 'foul'}
    plays, events = plays_of({'event_type': 'pass', 'success': 1, 'tsec': 10}, foul, *restart)
    assert plays['team_id'].tolist() == [1, 1]
    assert plays['end'].tolist()[0] == 'foul' and plays.loc[0, 'tsec_end'] == 20
    assert plays.loc[1, 'restart'] == 'free_kick'
    assert events['play_id'].tolist() == [1, 1, 2]

    plays, events = plays_of({'event_type': 'pass', 'success': 1, 'tsec': 10}, foul,
                             {'tsec': 30, 'event_type': 'pass', 'success': 1})
    assert len(plays) == 1 and plays.loc[0, 'end'] == 'period_end'
    assert events['play_id'].tolist() == [1, 1, 1]


def test_a_long_gap_ends_the_play_at_its_last_event():
    """Más de MAX_GAP_S sin acciones cierra la jugada en su último evento, con end gap."""
    plays, events = plays_of(
        {'event_type': 'pass', 'success': 1, 'tsec': 10},
        {'event_type': 'pass', 'success': 1, 'tsec': 10 + veo_plays.MAX_GAP_S + 1},
    )
    assert plays['team_id'].tolist() == [1, 1]
    assert plays.loc[0, 'end'] == 'gap' and plays.loc[0, 'tsec_end'] == 10
    assert events['play_id'].tolist() == [1, 2]


def test_no_play_crosses_half_time():
    """Ninguna jugada cruza el descanso: la de la primera parte termina con end period_end."""
    plays, events = plays_of(
        {'event_type': 'pass', 'success': 1, 'tsec': 10},
        {'event_type': 'pass', 'success': 1, 'tsec': 15, 'split': 1},
    )
    assert plays['split'].tolist() == [0, 1]
    assert plays['end'].tolist() == ['period_end', 'period_end']
    assert plays.loc[0, 'tsec_end'] == 10
    assert events['play_id'].tolist() == [1, 2]


def test_events_between_a_stoppage_and_the_next_play_have_no_play():
    """Un evento entre una parada y la jugada siguiente queda sin play_id ni play_team_id."""
    plays, events = plays_of(
        {'event_type': 'pass', 'success': 1, 'tsec': 10},
        {'action': 'out_of_play', 'tsec': 20},
        {'action': 'duel', 'tsec': 25, 'event_type': 'duel'},
        {'action': 'throw_in', 'team_id': 2, 'tsec': 30},
        {'team_id': 2, 'tsec': 30.05, 'event_type': 'pass', 'event': 'throwin', 'success': 1},
    )
    assert len(plays) == 2
    assert pd.isna(events.loc[1, 'play_id']) and pd.isna(events.loc[1, 'play_team_id'])
    assert events['play_id'].tolist()[::2] == [1, 2]


@pytest.mark.parametrize('winner_first', [True, False])
def test_the_loser_of_a_dispute_stays_in_its_own_play_whatever_the_order(winner_first):
    """En la disputa que cambia la posesión, el evento del que pierde va a su jugada en cualquier orden."""
    tackle = {'action': 'tackle', 'team_id': 1, 'event_type': 'duel', 'event': 'tackle', 'success': 1,
              'outcome': 'recovery'}
    dribble = {'action': 'dribble', 'team_id': 2, 'event_type': 'duel', 'event': 'dribble', 'success': 0,
               'outcome': 'loss'}
    first, second = (tackle, dribble) if winner_first else (dribble, tackle)
    plays, events = plays_of(
        {'team_id': 2, 'event_type': 'pass', 'success': 1, 'tsec': 10},
        {**first, 'tsec': 20}, {**second, 'tsec': 20.1},
    )
    assert plays['team_id'].tolist() == [2, 1]
    assert events.loc[1, 'event_id'] == events.loc[2, 'event_id']
    by_team = events.set_index('team_id')
    assert by_team.loc[2, 'play_id'].tolist() == [1, 1]
    assert by_team.loc[1, 'play_id'] == 2
    assert plays.loc[1, 'tsec_start'] == by_team.loc[1, 'tsec']
    assert plays.loc[1, 'event_start'] == plays.loc[1, 'event_end'] == events.loc[1, 'event_id']


def test_times_of_a_play():
    """Los tiempos de una jugada salen de la fila que la abre y de su duración en el vídeo."""
    plays, events = plays_of(
        {'action': 'throw_in', 'team_id': 2, 'tsec': 90.4},
        {'team_id': 2, 'tsec': 90.45, 'event_type': 'pass', 'event': 'throwin', 'success': 1},
        {'team_id': 2, 'tsec': 95.2, 'event_type': 'pass', 'success': 1},
        {'action': 'out_of_play', 'tsec': 101.7},
    )
    assert len(plays) == 1
    play = plays.loc[0]
    assert play['tsec_start'] == 90.4 and play['tsec_end'] == 101.7
    assert play['duration'] == pytest.approx(101.7 - 90.4)
    assert play['second_start'] == 90 and play['minute'] == 1
    assert play['second_end'] == 90 + round(101.7 - 90.4) == 101
    assert play['split'] == 0 and play['team'] == 'CD Bezana' and play['end'] == 'out_of_play'
    assert play['event_start'] == events.loc[0, 'event_id'] and play['event_end'] == events.loc[1, 'event_id']


def test_build_plays_names_the_missing_columns():
    """Si a los eventos les falta success, build_plays lanza VeoPlaysError y el mensaje la nombra."""
    actions, events = make_game({'event_type': 'pass', 'success': 1})
    with pytest.raises(veo_plays.VeoPlaysError, match='success'):
        veo_plays.build_plays(actions, events.drop(columns='success'))


def test_a_goal_with_its_own_shot_opens_the_play_of_its_team():
    """El tiro que Veo pone en la propia fila del gol abre la jugada de su equipo, que termina en goal."""
    plays, events = plays_of(
        {'team_id': 2, 'event_type': 'pass', 'success': 1, 'tsec': 10},
        {'action': 'goal', 'team_id': 1, 'tsec': 15, 'event_type': 'shot', 'event': 'goal', 'success': 1,
         'outcome': 'goal'},
    )
    assert plays['team_id'].tolist() == [2, 1]
    assert plays['end'].tolist() == ['rival', 'goal']
    assert plays.loc[1, 'tsec_start'] == plays.loc[1, 'tsec_end'] == 15
    assert events['play_id'].tolist() == [1, 2]


@pytest.mark.parametrize('rival_event', [
    {'action': 'interception', 'event_type': 'interception', 'success': 1, 'outcome': 'posession'},
    {'action': 'shot', 'event_type': 'shot', 'success': 0, 'outcome': 'wide'},
    {'action': 'possession', 'event_type': 'pickup', 'success': 1, 'outcome': 'posession'},
    {'action': 'dribble', 'event_type': 'duel', 'event': 'dribble', 'success': 1},
])
def test_each_possession_event_opens_the_play_of_its_team(rival_event):
    """Cada clase de evento de posesión del rival, por sí sola, abre su jugada tras la del otro equipo."""
    plays, events = plays_of(
        {'event_type': 'pass', 'success': 1},
        {**rival_event, 'team_id': 2},
    )
    assert plays['team_id'].tolist() == [1, 2]
    assert plays.loc[0, 'end'] == 'rival'
    assert events['play_id'].tolist() == [1, 2]
