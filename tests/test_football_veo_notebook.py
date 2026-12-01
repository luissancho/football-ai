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
