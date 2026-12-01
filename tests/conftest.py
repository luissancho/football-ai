"""Configuración común de los tests.

Los tests unitarios no necesitan base de datos ni ficheros de `files/`: usan la fixture `fresh_app`, un `App`
vacío al que cada test registra los servicios que necesita (`fs`, `ps`, `logger`, `router`).
"""
import os
import sys
import types

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from mtpy.core.data import SQLAdapter  # noqa: E402  (importable once the root is in sys.path)
from mtpy.core.io import FileSystem  # noqa: E402


@pytest.fixture
def fresh_app():
    """`App` nuevo para el test; al terminar se restaura el anterior (si `mtpy.run()` ya había arrancado)."""
    from mtpy.core.app import App

    saved = App._app
    App._app = None
    app = App.get_()
    yield app
    App._app = saved


class RecordingAdapter(SQLAdapter):
    """Adaptador SQL que anota en `statements` las sentencias recibidas y no abre ninguna conexión."""

    def __init__(self):
        super().__init__({}, 'test')
        self.statements = []

    def _build_client(self):
        return self

    def connect(self, force=False):
        return self

    def disconnect(self):
        return self

    def execute(self, query, **kwargs):
        self.statements.append(' '.join(str(query).split()))


@pytest.fixture
def football_app(fresh_app, tmp_path):
    """`App` con la carpeta temporal como `files/`, un logger mudo y el adaptador que anota sentencias."""
    def quiet(*args, **kwargs):
        return None

    fresh_app.set('logger', types.SimpleNamespace(debug=quiet, info=quiet, error=quiet))
    fresh_app.set('fs', FileSystem(str(tmp_path)))
    fresh_app.set('fspath', str(tmp_path))
    fresh_app.set('db', RecordingAdapter())
    return fresh_app
