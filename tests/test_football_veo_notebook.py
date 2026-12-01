"""Tests de `notebooks/VeoEventsGame.ipynb` sin ejecutarlo: estructura, sintaxis, importaciones y funciones usadas."""
import ast
import importlib
import json
import os

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
NOTEBOOK = os.path.join(ROOT, 'notebooks', 'VeoEventsGame.ipynb')
SECTIONS = [
    '## Datos', '## Resumen', '## Mapas', '## Jugador', '## Pases', '## Pérdidas y recuperaciones', '## Tiros',
    '## Clips'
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


def test_notebook_has_the_eight_sections_in_order():
    """El cuaderno tiene las ocho secciones Markdown, en el orden del diseño."""
    headings = [
        line.strip()
        for cell in read_cells() if cell['cell_type'] == 'markdown'
        for line in ''.join(cell['source']).splitlines() if line.startswith('## ')
    ]
    assert headings == SECTIONS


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


def test_the_clip_casts_numbers_and_says_which_events_are_not_drawn():
    """El dibujo del clip pasa los dorsales a enteros, dice cuántos eventos con dst 0 no dibuja y el Markdown lo explica."""
    text = only_cell('utils.plot_pitch_clip(')
    assert "plot['num'] = plot['num'].astype('Int64')" in text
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
