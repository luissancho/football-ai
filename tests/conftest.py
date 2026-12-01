"""Configuración común de los tests.

Los tests unitarios no necesitan base de datos ni ficheros de `files/`: usan la fixture `fresh_app`, un `App`
vacío al que cada test registra los servicios que necesita (`fs`, `ps`, `logger`, `router`).
"""
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


@pytest.fixture
def fresh_app():
    """`App` nuevo para el test; al terminar se restaura el anterior (si `mtpy.run()` ya había arrancado)."""
    from mtpy.core.app import App

    saved = App._app
    App._app = None
    app = App.get_()
    yield app
    App._app = saved
