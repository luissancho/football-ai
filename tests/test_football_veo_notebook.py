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
    """La celda de tiros fija un color por desenlace, igual para los dos equipos, y no ordena los desenlaces."""
    cells = [''.join(cell['source']) for cell in read_cells() if cell['cell_type'] == 'code']
    shots_cell = [text for text in cells if 'outcome_color' in text]
    assert len(shots_cell) == 1
    text = shots_cell[0]
    for outcome, color in [('goal', 'green'), ('saved', 'orange'), ('wide', 'red'), ('-', 'grey')]:
        assert "'{}': '{}'".format(outcome, color) in text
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
