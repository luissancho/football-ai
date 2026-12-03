"""Tests de `notebooks/VeoEventsGame.ipynb` sin ejecutarlo: estructura, sintaxis, importaciones y funciones usadas."""
import ast
import importlib
import json
import os

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
NOTEBOOK = os.path.join(ROOT, 'notebooks', 'VeoEventsGame.ipynb')
SECTIONS = [
    '## Datos', '## Resumen', '## Mapas', '## Jugador', '## Pases', '## Posesión', '## Pérdidas y recuperaciones',
    '## Tiros', '## Clips', '## Revisión de jugadas'
]
FORBIDDEN = ['mtpy.lib.football', 'mtpy.helpers', 'mtpy.lib.instat']


def read_cells() -> list[dict]:
    """Celdas del cuaderno, leído como JSON."""
    with open(NOTEBOOK, encoding='utf-8') as handle:
        return json.load(handle)['cells']


def code_trees() -> list[ast.Module]:
    """Árbol de cada celda de código, sin las líneas que empiezan por `%`."""
    trees = []
    for cell in read_cells():
        if cell['cell_type'] != 'code':
            continue
        lines = [line for line in ''.join(cell['source']).splitlines() if not line.startswith('%')]
        trees.append(ast.parse('\n'.join(lines)))
    return trees


def test_notebook_has_the_ten_sections_in_order():
    """El cuaderno tiene las diez secciones Markdown, en el orden del diseño."""
    headings = [
        line.strip()
        for cell in read_cells() if cell['cell_type'] == 'markdown'
        for line in ''.join(cell['source']).splitlines() if line.startswith('## ')
    ]
    assert headings == SECTIONS


def section_markdown(heading: str) -> list[str]:
    """Texto de las celdas Markdown de una sección: desde la que abre `heading` hasta la siguiente sección."""
    cells, inside = [], False
    for cell in read_cells():
        text = ''.join(cell['source'])
        opens = [line.strip() for line in text.splitlines() if line.startswith('## ')]
        if opens:
            inside = opens[0] == heading
        if inside and cell['cell_type'] == 'markdown':
            cells.append(text)
    return cells


def test_deduced_plays_are_explained_in_the_notebook():
    """Una nota de Datos dice que las jugadas son deducidas y otra de Pérdidas y recuperaciones habla de jugadas."""
    assert any('deducid' in text for text in section_markdown('## Datos'))
    assert any('jugada' in text for text in section_markdown('## Pérdidas y recuperaciones'))


def test_notebook_is_stored_without_outputs_or_execution_counts():
    """Ninguna celda de código lleva salidas ni número de ejecución."""
    for cell in read_cells():
        if cell['cell_type'] == 'code':
            assert cell['outputs'] == []
            assert cell['execution_count'] is None


def test_every_code_cell_compiles():
    """Cada celda de código, sin sus líneas mágicas, es Python válido."""
    assert len(code_trees()) > 0


def test_imports_of_the_notebook_resolve():
    """Cada `from mtpy… import` del cuaderno importa y sus nombres existen."""
    checked = 0
    for tree in code_trees():
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.split('.')[0] == 'mtpy':
                module = importlib.import_module(node.module)
                for alias in node.names:
                    try:
                        importlib.import_module('{}.{}'.format(node.module, alias.name))
                    except ImportError:
                        assert hasattr(module, alias.name), '{}.{}'.format(node.module, alias.name)
                    checked += 1
    assert checked > 0


@pytest.mark.parametrize('alias, module', [('veo_game', 'mtpy.lib.veo_game'), ('utils', 'mtpy.lib.utils')])
def test_functions_called_through_a_module_exist(alias, module):
    """Cada `veo_game.<f>` y `utils.<f>` que llama el cuaderno existe en su módulo."""
    target = importlib.import_module(module)
    called = set()
    for tree in code_trees():
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == alias:
                called.add(node.attr)
    assert called
    for name in called:
        assert hasattr(target, name), '{}.{}'.format(module, name)


def test_notebook_does_not_use_the_modules_that_no_longer_exist():
    """El cuaderno no menciona `mtpy.lib.football`, `mtpy.helpers` ni `mtpy.lib.instat`."""
    text = ''.join(''.join(cell['source']) for cell in read_cells())
    for name in FORBIDDEN:
        assert name not in text


def test_shots_cell_uses_one_fixed_colour_per_outcome():
    """La celda de tiros fija un color por desenlace, igual para los dos equipos, sin el de «sin resultado» porque un tiro sin desenlace no es un tiro, y no ordena los desenlaces."""
    cells = [''.join(cell['source']) for cell in read_cells() if cell['cell_type'] == 'code']
    shots_cell = [text for text in cells if 'outcome_color' in text]
    assert len(shots_cell) == 1
    text = shots_cell[0]
    for outcome, color in [('goal', 'green'), ('saved', 'orange'), ('wide', 'red')]:
        assert "'{}': '{}'".format(outcome, color) in text
    assert "'-'" not in text and 'sin resultado' not in text
    assert 'sorted(' not in text
    assert 'verde: gol' in text


def code_cells() -> list[str]:
    """Texto de cada celda de código del cuaderno."""
    return [''.join(cell['source']) for cell in read_cells() if cell['cell_type'] == 'code']


def only_cell(word: str) -> str:
    """La única celda de código que contiene `word`."""
    cells = [text for text in code_cells() if word in text]
    assert len(cells) == 1, word
    return cells[0]


@pytest.mark.parametrize('word, message', [('outcome_color', 'tiros sin posición no se dibujan'),
                                               ('veo_game.losses(', 'pérdidas sin posición no se dibujan'),
                                               ('veo_game.recoveries(', 'recuperaciones sin posición no se dibujan')])
def test_maps_say_how_many_events_have_no_position(word, message):
    """Las celdas de tiros, pérdidas y recuperaciones dicen cuántos eventos de cada equipo no se dibujan por no tener posición."""
    text = only_cell(word)
    assert message in text and 'for tid, name in team_names.items()' in text


def test_the_clip_says_which_events_are_not_drawn():
    """El dibujo del clip dice cuántos eventos con dst 0 no dibuja y el Markdown de la sección lo explica."""
    text = only_cell('utils.plot_pitch_clip(')
    assert 'plot.dst == 0' in text and 'no se dibujan porque su destino es su origen (dst = 0)' in text
    clips = [''.join(cell['source']) for cell in read_cells()
             if cell['cell_type'] == 'markdown' and ''.join(cell['source']).startswith('## Clips')]
    assert '`dst`' in clips[0]


def test_the_default_moment_of_the_clip_is_the_earliest_shot():
    """Sin `sel_tsec`, el momento del clip es el tiro del equipo de menor `tsec`, no el primero de la tabla."""
    text = only_cell('sel_tsec = None')
    assert 'shot_times.min()' in text and '.iloc[0]' not in text


def test_the_pass_network_draws_only_players_with_passes():
    """La red de pases dibuja solo jugadores con algún pase dado o recibido, y aristas solo entre ellos."""
    text = only_cell('veo_game.pass_network(')
    assert 'nodes = nodes[nodes.passes > 0]' in text
    assert 'edges[edges.num.isin(nodes.index) & edges.dnum.isin(nodes.index)]' in text


def test_the_clip_cell_draws_a_moment_with_an_event_without_number(fresh_app, monkeypatch):
    """La celda del clip dibuja un momento en el que un evento sin dorsal sigue a otro de su equipo con dorsal, y rotula los dorsales sin decimales."""
    pytest.importorskip('mplsoccer')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import pandas as pd

    from mtpy.lib import utils, veo, veo_game
    from tests.veo_samples import make_actions

    events = veo.build_events(make_actions(
        {'tsec': 100.0, 'num': 9, 'dnum': 10, 'dx': 60, 'dy': 30},
        {'tsec': 102.0, 'num': None, 'dnum': 11, 'dx': 70, 'dy': 40},
        {'tsec': 104.0, 'team_id': 2, 'num': 4, 'dnum': 5, 'dx': 55, 'dy': 20},
    ))
    # Como lo devuelve la base de datos (`get_results(formatted=True)`): los enteros con vacíos, como float
    moment = events.astype({c: 'float64' for c in events.columns if str(events[c].dtype) == 'Int64'})
    labels = []
    original = utils.plot_pitch_clip

    def recording(data, sel_team, **kwargs):
        """Dibuja de verdad y guarda los rótulos que el campo pone en los jugadores."""
        original(data, sel_team, show=False, **kwargs)
        labels.extend(text.get_text() for text in plt.gcf().axes[0].texts)
        plt.close('all')

    monkeypatch.setattr(utils, 'plot_figure', lambda **kwargs: None)    # que no cierre la figura antes de leerla
    monkeypatch.setattr(utils, 'plot_pitch_clip', recording)
    namespace = {'moment': moment, 'rival_id': 2, 'sel_play': None, 'sel_tsec': 102.0, 'veo_game': veo_game,
                 'utils': utils, 'info': {'team': 'CD Laredo', 'rival': 'CD Bezana'}, 'pd': pd}
    exec(only_cell('utils.plot_pitch_clip('), namespace)

    assert '9' in labels and '4' in labels
    assert not any(label.endswith('.0') or label in ('nan', '<NA>', 'None') for label in labels)


def test_the_clip_cell_says_so_when_no_event_of_the_moment_can_be_drawn(fresh_app, monkeypatch, capsys):
    """Si todos los eventos con posición del momento tienen el destino en su origen, la celda lo dice y no llama al dibujo."""
    import pandas as pd

    from mtpy.lib import utils, veo, veo_game
    from tests.veo_samples import make_actions

    events = veo.build_events(make_actions({'tsec': 100.0, 'num': 9}, {'tsec': 102.0, 'team_id': 2, 'num': 4}))
    moment = events.astype({c: 'float64' for c in events.columns if str(events[c].dtype) == 'Int64'})
    moment['dst'] = 0.0                                   # como un duelo: destino = origen
    calls = []
    monkeypatch.setattr(utils, 'plot_pitch_clip', lambda *args, **kwargs: calls.append(args))
    namespace = {'moment': moment, 'rival_id': 2, 'sel_play': None, 'sel_tsec': 101.0, 'veo_game': veo_game,
                 'utils': utils, 'info': {'team': 'CD Laredo', 'rival': 'CD Bezana'}, 'pd': pd}
    exec(only_cell('utils.plot_pitch_clip('), namespace)

    assert calls == []
    assert 'Ningún evento del momento se puede dibujar' in capsys.readouterr().out


def grid_context() -> dict:
    """A context like those of `veo_game.loss_contexts`: a pass, the highlighted tackle (dst 0) and a rival pickup (dst 0)."""
    import pandas as pd

    events = pd.DataFrame({
        'team': ['CD Laredo', 'CD Laredo', 'CD Bezana'], 'num': [9.0, 4.0, None], 'position': ['m', 'd', 'm'],
        'event_type': ['pass', 'duel', 'pickup'], 'event': ['pass', 'tackle', 'pickup'], 'success': [1.0, 1.0, 1.0],
        'cx': [30.0, 40.0, 60.0], 'cy': [20.0, 30.0, 40.0], 'dx': [40.0, 40.0, 60.0], 'dy': [30.0, 30.0, 40.0],
        'dst': [14.1, 0.0, 0.0],
    })
    return {'play_id': 1, 'events': events, 'highlight': [False, True, False]}


def test_the_context_grid_draws_the_highlighted_event_without_displacement(monkeypatch):
    """La celda de las rejillas de contexto quita el destino (dst = 0) al evento resaltado, para que se dibuje con su borde negro, y deja igual el resto."""
    import types

    import numpy as np
    import pandas as pd

    from mtpy.lib import utils

    context = grid_context()
    asked, drawn = [], []
    fake_veo_game = types.SimpleNamespace(
        loss_contexts=lambda *args, **kwargs: asked.append(kwargs) or {"10' | #4 | Entrada -> Fuera": context}
    )
    monkeypatch.setattr(utils, 'plot_pitch_clip_grid', lambda data, sel_team, **kwargs: drawn.append((data, kwargs)))
    namespace = {'team_names': {1: 'CD Laredo'}, 'dfe': None, 'plays': None, 'veo_game': fake_veo_game,
                 'utils': utils, 'pd': pd, 'np': np, 'game': types.SimpleNamespace(labels={'Events': {}})}
    exec(only_cell('veo_game.loss_contexts('), namespace)

    assert asked == [{'own_half': True, 'labels': {'Events': {}}}]
    xy = drawn[0][0]["10' | #4 | Entrada -> Fuera"]
    assert xy['dst'].iloc[0] == 14.1 and pd.isna(xy['dst'].iloc[1]) and xy['dst'].iloc[2] == 0
    assert xy['num'].tolist() == ['9', '4', '']
    assert drawn[0][1]['ecm'] == {"10' | #4 | Entrada -> Fuera": [None, 'black', None]}
    assert context['events']['dst'].tolist() == [14.1, 0.0, 0.0]


def test_the_highlighted_event_without_displacement_is_drawn_with_a_black_edge(monkeypatch):
    """Dibujado de verdad, el evento resaltado sin desplazamiento sale en el campo con borde negro, sin avisos."""
    pytest.importorskip('mplsoccer')
    import types
    import warnings

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.colors as mcolors
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd

    from mtpy.lib import utils

    context = grid_context()
    drawn = []

    def recording(data, sel_team, **kwargs):
        """Draw each context of the grid for real and keep how many points it has and their edge colours."""
        for title, frame in data.items():
            utils.plot_pitch_clip(frame, sel_team, show=False, ecm=kwargs['ecm'][title])
            points = [child for child in plt.gcf().axes[0].collections if len(child.get_offsets()) > 0][0]
            drawn.append((len(points.get_offsets()), [mcolors.to_hex(color) for color in points.get_edgecolors()]))
            plt.close('all')

    monkeypatch.setattr(utils, 'plot_figure', lambda **kwargs: None)
    monkeypatch.setattr(utils, 'plot_pitch_clip_grid', recording)
    fake_veo_game = types.SimpleNamespace(loss_contexts=lambda *args, **kwargs: {'t': context})
    namespace = {'team_names': {1: 'CD Laredo'}, 'dfe': None, 'plays': None, 'veo_game': fake_veo_game,
                 'utils': utils, 'pd': pd, 'np': np, 'game': types.SimpleNamespace(labels={})}
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        exec(only_cell('veo_game.loss_contexts('), namespace)

    # The pass and the highlighted tackle; the rival pickup, not highlighted, keeps its dst 0 and is left out
    assert len(drawn) == 1
    count, colors = drawn[0]
    assert count == 2 and '#000000' in colors


@pytest.mark.parametrize('call', ['veo_game.loss_contexts(', 'veo_game.recovery_contexts(', 'veo_game.shot_attacks('])
def test_the_titles_of_contexts_and_attacks_use_the_labels_of_the_game(call):
    """Las celdas de contextos y ataques con tiro pasan las etiquetas del partido, para que los títulos no lleven nombres internos."""
    text = only_cell(call)
    assert call + 'dfe, plays, tid' in text and 'labels=game.labels' in text
