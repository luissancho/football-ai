"""Tests de `mtpy/core/utils/dataviz.py` y del análisis de variables de `learning.py`, sin base de datos ni ficheros."""
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

from mtpy.core.io import FileSystem
from mtpy.core.utils import dataviz, learning

FEATURES = ['pace', 'load', 'rest']


@pytest.fixture
def ax():
    """Ejes de una figura sin ventana, que se cierra al terminar el test."""
    plt.switch_backend('Agg')
    fig, ax = plt.subplots()
    yield ax
    plt.close(fig)


@pytest.fixture
def groups():
    """Tabla con tres variables numéricas y un objetivo binario `target`; solo `pace` cambia con el grupo."""
    rng = np.random.default_rng(7)
    target = np.repeat([0, 1], 30)

    return pd.DataFrame({
        'pace': rng.normal(10, 1, 60) + target,
        'load': rng.normal(50, 5, 60),
        'rest': rng.normal(3, 1, 60),
        'target': target
    })


def test_categorical_color_map_keeps_the_given_colors():
    """`build_color_cat_map` devuelve un mapa cuyos colores son, en orden, los de la lista recibida."""
    names = ['blue', 'green', 'red', 'orange']

    cmap = dataviz.build_color_cat_map(names)

    assert [mcolors.to_hex(cmap(i)) for i in range(len(names))] == [dataviz.get_color(name) for name in names]


@pytest.mark.parametrize('values', [[-20.0, -10.0, -1.0], [-5.0, 0.5, 8.0], [1.0, 10.0, 100.0]])
def test_scatter_default_limits_contain_the_data(ax, values):
    """Sin `xlim` ni `ylim`, los límites de `plot_scatter` dejan dentro todos los puntos, también los negativos."""
    dataviz.plot_scatter(values, values, ax=ax, show=False)

    for low, high in (ax.get_xlim(), ax.get_ylim()):
        assert low < min(values) and high > max(values)


def test_scatter_default_limits_keep_their_margin_when_they_are_positive(ax):
    """Con límites automáticos positivos el margen no cambia: 5 % menos en el inferior y 5 % más en el superior."""
    values = [100.0, 110.0, 120.0]
    reference = plt.figure().gca()
    reference.scatter(values, values)
    low, high = reference.get_xlim()

    dataviz.plot_scatter(values, values, ax=ax, show=False)

    assert ax.get_xlim() == pytest.approx((low * 0.95, high * 1.05))


def test_feature_stat_test_accepts_the_target_as_a_column_name(groups):
    """`feature_stat_test` da lo mismo con el objetivo como nombre de columna que como serie aparte."""
    by_name = learning.feature_stat_test(groups, 'target')

    pd.testing.assert_series_equal(by_name, learning.feature_stat_test(groups[FEATURES], groups.target))
    assert list(by_name.index) == FEATURES and by_name['pace'] < 0.05


def test_feature_regression_accepts_the_target_as_a_column_name(groups):
    """`feature_regression` da lo mismo con el objetivo como nombre de columna que como serie aparte."""
    by_name = learning.feature_regression(groups, 'target')

    pd.testing.assert_frame_equal(by_name, learning.feature_regression(groups[FEATURES], groups.target))
    assert list(by_name.index) == FEATURES


def test_plot_feature_rank_accepts_the_target_as_a_column_name(groups, ax):
    """`plot_feature_rank` ordena las mismas variables con el objetivo como nombre de columna que como serie."""
    by_name = dataviz.plot_feature_rank(groups, 'target', return_df=True, ax=ax, show=False)
    by_series = dataviz.plot_feature_rank(groups[FEATURES], groups.target, return_df=True, ax=ax, show=False)

    pd.testing.assert_frame_equal(by_name, by_series)


def test_print_feature_split_accepts_the_target_as_a_column_name(groups, fresh_app, tmp_path):
    """`print_feature_split` resume las mismas variables con el objetivo como nombre de columna que como serie."""
    fresh_app.set('fs', FileSystem(str(tmp_path)))

    by_name = dataviz.print_feature_split(groups, 'target', return_df=True, show=False)
    by_series = dataviz.print_feature_split(groups[FEATURES], groups.target, return_df=True, show=False)

    pd.testing.assert_frame_equal(by_name, by_series)
