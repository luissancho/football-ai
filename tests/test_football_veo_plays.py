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


@pytest.mark.parametrize('marker_team', [2, 1])
def test_a_throw_in_noted_after_its_pass_from_beyond_the_touchline_starts_at_that_pass(marker_team):
    """Un saque de banda suelto apuntado hasta 1 s después de un pase desde fuera de la línea empieza en ese pase, y es del equipo del pase aunque Veo ponga otro."""
    plays, events = plays_of(
        {'event_type': 'pass', 'success': 1, 'tsec': 10},
        {'action': 'out_of_play', 'tsec': 20},
        {'team_id': 2, 'tsec': 30, 'cx': 80, 'cy': -1.5, 'event_type': 'pass', 'success': 1},
        {'action': 'throw_in', 'team_id': marker_team, 'tsec': 30.6},
        {'team_id': 2, 'tsec': 32, 'event_type': 'pass', 'success': 1},
    )
    assert plays['team_id'].tolist() == [1, 2]
    assert plays.loc[1, 'restart'] == 'throw_in' and plays.loc[1, 'tsec_start'] == 30
    assert plays.loc[1, 'play_type'] == 'throwin' and plays.loc[1, 'end'] == 'period_end'
    assert events['play_id'].tolist() == [1, 2, 2]


@pytest.mark.parametrize('change', [
    {'cy': 1.5},
    {'tsec': 29.5},
    {'between': True},
])
def test_a_throw_in_keeps_its_own_start_unless_its_pass_comes_from_beyond_the_line_just_before(change):
    """Un pase dentro del campo, uno de más de 1 s antes o uno con otra acción de balón en medio no es el del saque: el saque abre su jugada en su marca."""
    kick = {'team_id': 2, 'tsec': change.get('tsec', 30), 'cx': 80, 'cy': change.get('cy', -1.5),
            'event_type': 'pass', 'success': 1}
    rows = [{'event_type': 'pass', 'success': 1, 'tsec': 10}, {'action': 'out_of_play', 'tsec': 20}, kick]
    if change.get('between'):
        rows.append({'action': 'possession', 'team_id': 2, 'tsec': 30.3, 'event_type': 'pickup', 'success': 1})
    rows.append({'action': 'throw_in', 'team_id': 2, 'tsec': 30.6})
    plays, _ = plays_of(*rows)
    assert plays['tsec_start'].tolist() == [10, kick['tsec'], 30.6]
    assert plays['restart'].tolist()[1:] == [None, 'throw_in']


def test_a_foul_followed_by_the_pass_of_a_throw_in_noted_late_cuts_the_play():
    """Una falta seguida del pase de un saque de banda apuntado tarde corta la jugada, como si la siguiera el saque."""
    plays, _ = plays_of(
        {'event_type': 'pass', 'success': 1, 'tsec': 10},
        {'action': 'foul', 'tsec': 20, 'event_type': 'foul', 'success': 0, 'outcome': 'foul'},
        {'team_id': 2, 'tsec': 30, 'cx': 40, 'cy': 68.9, 'event_type': 'pass', 'success': 1},
        {'action': 'throw_in', 'team_id': 2, 'tsec': 30.5},
    )
    assert plays['end'].tolist() == ['foul', 'period_end']
    assert plays['tsec_end'].tolist()[0] == 20 and plays.loc[1, 'tsec_start'] == 30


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


@pytest.mark.parametrize('position, success, opens', [
    ('gk', None, True),
    ('gk', 1, True),
    ('gk', 0, False),
    ('fp', None, False),
])
def test_a_pickup_of_the_keeper_is_possession_even_with_empty_success(position, success, opens):
    """Una recogida del portero es de posesión aunque su success venga vacío, salvo con success 0; la de un jugador de campo con success vacío no lo es."""
    plays, events = plays_of(
        {'event_type': 'pass', 'success': 1, 'tsec': 10},
        {'action': 'possession', 'team_id': 2, 'num': 1, 'position': position, 'tsec': 12, 'event_type': 'pickup',
         'success': success},
    )
    assert plays['team_id'].tolist() == ([1, 2] if opens else [1])
    assert events['play_id'].tolist() == ([1, 2] if opens else [1, 1])


@pytest.mark.parametrize('outcome', [None, ''])
def test_a_shot_without_outcome_is_no_shot(outcome):
    """Un tiro sin desenlace (ni gol, ni parada, ni fuera) no es de posesión, no decide la jugada y no cuenta en shots."""
    plays, events = plays_of(
        {'event_type': 'pass', 'success': 1, 'tsec': 10},
        {'action': 'shot', 'team_id': 2, 'tsec': 12, 'event_type': 'shot', 'outcome': outcome},
        {'event_type': 'pass', 'success': 1, 'outcome': 'posession', 'tsec': 14},
        {'action': 'shot', 'tsec': 16, 'event_type': 'shot', 'outcome': outcome},
    )
    assert plays['team_id'].tolist() == [1] and events['play_id'].tolist() == [1] * 4
    assert plays.loc[0, ['event_type', 'outcome', 'shots']].tolist() == ['pass', 'posession', 0]
    assert veo_plays.is_shot(events).tolist() == [False] * 4


def test_the_deciding_event_is_the_last_shot_then_the_last_foul_then_the_last_event_of_the_team():
    """El evento que decide es el último tiro; si no hay, la última falta; si no, el último evento del equipo."""
    plays, events = plays_of(
        {'event_type': 'pass', 'success': 1, 'tsec': 10},
        {'action': 'shot', 'tsec': 20, 'event_type': 'shot', 'success': 0, 'outcome': 'wide'},
        {'action': 'shot', 'tsec': 30, 'event_type': 'shot', 'success': 0, 'outcome': 'saved'},
        {'event_type': 'pass', 'success': 1, 'outcome': 'posession', 'tsec': 35},
        {'action': 'out_of_play', 'tsec': 40},
        {'action': 'throw_in', 'team_id': 2, 'tsec': 50},
        {'team_id': 2, 'tsec': 50.05, 'event_type': 'pass', 'event': 'throwin', 'success': 1, 'outcome': 'posession'},
        {'action': 'foul', 'tsec': 55, 'event_type': 'foul', 'success': 0, 'outcome': 'foul'},
        {'action': 'free_kick', 'team_id': 2, 'tsec': 60},
        {'team_id': 2, 'tsec': 60.05, 'event_type': 'pass', 'event': 'free_kick_pass', 'success': 1,
         'outcome': 'posession'},
        {'team_id': 2, 'tsec': 65, 'event_type': 'pass', 'success': 0, 'outcome': 'out'},
        {'action': 'duel', 'tsec': 66, 'event_type': 'duel'},
    )
    assert plays['team_id'].tolist() == [1, 2, 2]
    assert plays['event_type'].tolist() == ['shot', 'foul', 'pass']
    assert plays['outcome'].tolist() == ['saved', 'foul', 'out']
    assert plays['event'].tolist() == ['shot', 'foul', 'pass']
    deciding = [events.loc[2, 'event_id'], events.loc[5, 'event_id'], events.loc[7, 'event_id']]
    assert plays['event_id'].tolist() == deciding
    assert events['play_id'].tolist() == [1, 1, 1, 1, 2, 2, 3, 3, 3]
    assert events['play_outcome'].tolist() == ['saved'] * 4 + ['foul'] * 2 + ['out'] * 3


def test_a_play_without_events_has_no_deciding_event():
    """Una jugada sin eventos, la de un saque suelto, deja vacío el evento que decide y los recuentos a cero."""
    plays, events = plays_of(
        {'event_type': 'pass', 'success': 1, 'tsec': 10},
        {'action': 'out_of_play', 'tsec': 20},
        {'action': 'throw_in', 'team_id': 2, 'tsec': 30},
    )
    assert plays['team_id'].tolist() == [1, 2] and events['play_id'].tolist() == [1]
    assert plays.loc[1, ['event_id', 'event_type', 'event', 'outcome']].isna().all()
    assert plays.loc[1, ['events', 'passes', 'shots']].tolist() == [0, 0, 0]
    assert plays.loc[1, 'play_type'] == 'positional' and pd.isna(plays.loc[1, 'start_cx'])


@pytest.mark.parametrize('restart, cx, expected', [
    ('corner_kick', 10, 'corner'),
    ('corner_kick', 104, 'corner'),
    ('penalty_kick', 20, 'penalty'),
    ('free_kick', 52.5, 'free_kick'),
    ('free_kick', 52.4, 'positional'),
    ('throw_in', 70, 'throwin'),
    ('throw_in', 69.9, 'positional'),
    ('goal_kick', 90, 'positional'),
    ('kick_off', 52.5, 'positional'),
])
def test_set_piece_types_follow_the_restart_and_where_it_is_taken(restart, cx, expected):
    """El tipo de una jugada que abre un saque sale del saque y del cx de su propia acción, no del de su pase."""
    plays, events = plays_of(
        {'action': restart, 'cx': cx, 'tsec': 10},
        {'tsec': 10.05, 'cx': 50, 'event_type': 'pass', 'success': 1},
    )
    assert len(plays) == 1 and plays.loc[0, 'restart'] == restart
    assert plays.loc[0, 'play_type'] == expected
    assert events['play_type'].tolist() == [expected]


@pytest.mark.parametrize('rows, expected', [
    ([{'action': 'corner_kick', 'cx': None, 'tsec': 10},
      {'tsec': 10.05, 'cx': 10, 'event_type': 'pass', 'success': 1}], 'corner'),
    ([{'action': 'free_kick', 'cx': None, 'tsec': 10},
      {'tsec': 10.05, 'cx': 60, 'event_type': 'pass', 'success': 1}], 'free_kick'),
    ([{'action': 'free_kick', 'cx': None, 'tsec': 10},
      {'tsec': 11, 'cx': 60, 'event_type': 'pass', 'success': 1}], 'free_kick'),
    ([{'action': 'throw_in', 'cx': None, 'tsec': 10}], 'positional'),
])
def test_a_restart_without_coordinates_uses_its_kick_or_stays_positional(rows, expected):
    """Un saque sin cx toma el de su pase, junto a él o suelto, y sin pase queda positional (salvo el córner)."""
    plays, _ = plays_of({'team_id': 2, 'event_type': 'pass', 'success': 1, 'tsec': 1},
                        {'action': 'out_of_play', 'team_id': 2, 'tsec': 2}, *rows)
    assert plays['team_id'].tolist() == [2, 1]
    assert plays.loc[1, 'restart'] == rows[0]['action'] and plays.loc[1, 'play_type'] == expected


def counter_rows(previous_end: str | None = None, start_cx: float = 40, arrival: float = 32,
                 passes: int = 4, first_dx: float | None = 50) -> list[dict]:
    """Build the rows of a recovery of team 1 after a play of team 2, that reaches the final third with a pass.

    The play of team 2 starts at 10 s; team 1 recovers the ball at 20 s at ``start_cx``, gives ``passes - 1``
    completed passes from 21 s, two seconds apart, from ``cx`` 45 (the first to ``first_dx``, the others to ``dx`` 50),
    and at 30 s one more, from ``cx`` 60, completed, to ``dx`` 75, that arrives at
    ``arrival``; two more completed passes, at 34 and 37 s, come after it, and an ``out_of_play`` at 40 s ends the
    play.

    Parameters
    ----------
    previous_end : str | None
        A stoppage of team 2 at 15 s that ends its play (e.g. ``'out_of_play'``), or ``None`` for none.
    start_cx : float
        ``cx`` of the recovery, the first event of the play.
    arrival : float
        ``tsec_end`` of the pass into the final third.
    passes : int
        Passes of team 1 until it reaches the final third, that one included.
    first_dx : float | None
        ``dx`` of the first of them when there are two or more; ``None`` for a pass without destination.

    Returns
    -------
    list[dict]
        Rows for ``make_game``.
    """
    rows = [{'team_id': 2, 'tsec': 10, 'event_type': 'pass', 'success': 1}]
    if previous_end is not None:
        rows.append({'action': previous_end, 'team_id': 2, 'tsec': 15})
    rows.append({'action': 'interception', 'tsec': 20, 'cx': start_cx, 'event_type': 'interception',
                 'success': 1, 'outcome': 'recovery'})
    rows += [{'tsec': 21 + 2 * k, 'cx': 45, 'dx': first_dx if k == 0 else 50, 'event_type': 'pass', 'success': 1}
             for k in range(passes - 1)]
    rows.append({'tsec': 30, 'tsec_end': arrival, 'cx': 60, 'dx': 75, 'event_type': 'pass', 'success': 1})
    rows += [{'tsec': tsec, 'cx': 50, 'event_type': 'pass', 'success': 1} for tsec in [34, 37]]
    rows.append({'action': 'out_of_play', 'tsec': 40})
    return rows


def test_a_quick_recovery_that_reaches_the_final_third_is_a_counter():
    """Una recuperación en campo propio tras el rival que llega al último tercio en 12 s con 4 pases es counter."""
    plays, events = plays_of(*counter_rows())
    assert plays['team_id'].tolist() == [2, 1]
    assert plays.loc[0, 'end'] == 'rival'
    play = plays.loc[1]
    assert play['passes'] == 6
    assert play['play_type'] == 'counter'
    assert play['start_cx'] == 40 and play['third_seconds'] == pytest.approx(12)
    assert events.loc[events['play_id'] == 2, 'play_type'].eq('counter').all()
    assert plays.loc[0, 'play_type'] == 'positional'


@pytest.mark.parametrize('change', [
    {'previous_end': 'out_of_play'},
    {'start_cx': 52.5},
    {'arrival': 32.1},
    {'passes': 5},
    {'first_dx': 44},
    {'first_dx': 45},
    {'first_dx': None},
])
def test_each_condition_of_the_counter_is_needed(change):
    """Si falla una sola condición del contraataque (tras el rival, campo propio, tiempo, pases o primer pase hacia delante), es positional."""
    plays, _ = plays_of(*counter_rows(**change))
    play = plays[plays['team_id'] == 1].iloc[0]
    assert play['play_type'] == 'positional'


def test_a_counter_without_passes_until_the_final_third_needs_no_forward_pass():
    """Una recuperación que llega al último tercio sin ningún pase es counter: la condición del primer pase no se aplica."""
    plays, _ = plays_of(
        {'team_id': 2, 'tsec': 10, 'event_type': 'pass', 'success': 1},
        {'action': 'interception', 'tsec': 20, 'cx': 40, 'event_type': 'interception', 'success': 1,
         'outcome': 'recovery'},
        {'action': 'possession', 'tsec': 25, 'cx': 75, 'event_type': 'pickup', 'success': 1},
        {'tsec': 27, 'cx': 75, 'dx': 60, 'event_type': 'pass', 'success': 1},
        {'action': 'out_of_play', 'tsec': 30},
    )
    assert plays['play_type'].tolist() == ['positional', 'counter']


@pytest.mark.parametrize('second, expected', [
    ({'tsec': 15, 'tsec_end': 16, 'dx': 80, 'event_type': 'pass', 'success': 0}, None),
    ({'tsec': 15, 'tsec_end': 17, 'dx': 70, 'event_type': 'pass', 'success': 1}, 7),
    ({'tsec': 15, 'tsec_end': None, 'dx': 75, 'event_type': 'pass', 'success': 1}, 5),
    ({'action': 'possession', 'tsec': 15, 'cx': 70, 'event_type': 'pickup'}, 5),
    ({'tsec': 15, 'dx': 69.9, 'event_type': 'pass', 'success': 1}, None),
])
def test_reaching_the_final_third_counts_an_event_there_or_a_completed_pass_into_it(second, expected):
    """Llega al último tercio un evento del equipo con cx 70 o un pase completado con dx 70, no un pase fallado."""
    plays, _ = plays_of(
        {'tsec': 10, 'cx': 40, 'event_type': 'pass', 'success': 1},
        {'action': 'duel', 'team_id': 2, 'tsec': 12, 'cx': 90, 'event_type': 'duel'},
        second,
    )
    assert len(plays) == 1
    if expected is None:
        assert pd.isna(plays.loc[0, 'third_seconds'])
    else:
        assert plays.loc[0, 'third_seconds'] == pytest.approx(expected)


def test_counts_of_a_play_are_of_its_team():
    """events, passes y shots cuentan solo los eventos del equipo de la jugada, no los del rival que caen en ella."""
    plays, events = plays_of(
        {'tsec': 10, 'event_type': 'pass', 'success': 1},
        {'action': 'duel', 'team_id': 2, 'tsec': 15, 'event_type': 'duel'},
        {'tsec': 20, 'event_type': 'pass', 'success': 0},
        {'team_id': 2, 'tsec': 25, 'event_type': 'pass', 'success': 0},
        {'action': 'shot', 'tsec': 30, 'event_type': 'shot', 'success': 0, 'outcome': 'wide'},
    )
    assert len(plays) == 1 and events['play_id'].tolist() == [1] * 5
    assert plays.loc[0, ['events', 'passes', 'shots']].tolist() == [3, 2, 1]
