"""Tests de `mtpy/lib/utils.py` sin base de datos: importación, recorte de vídeo y gráficos de campo."""
import os
import subprocess
import sys
import types

import pandas as pd
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


def test_lib_utils_imports_without_the_plot_and_video_packages():
    """Importar `mtpy.lib.utils` no exige `mplsoccer` ni `moviepy`: los pipelines solo usan sus consultas."""
    code = '\n'.join([
        'import sys',
        'class Block:',
        '    def find_spec(self, name, path=None, target=None):',
        "        if name.split('.')[0] in ('mplsoccer', 'moviepy'):",
        "            raise ImportError('blocked: ' + name)",
        'sys.meta_path.insert(0, Block())',
        'import mtpy.lib.utils',
    ])
    result = subprocess.run([sys.executable, '-c', code], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr[-600:]


@pytest.fixture
def sample_video(tmp_path):
    """Vídeo de 3 segundos y 64×48 píxeles, generado con moviepy en la carpeta temporal del test."""
    moviepy = pytest.importorskip('moviepy')
    path = str(tmp_path / 'game.mp4')
    moviepy.ColorClip(size=(64, 48), color=(200, 30, 30), duration=3).write_videofile(path, fps=10, logger=None)
    return path


def test_video_extract_event_cuts_the_requested_seconds(sample_video):
    """`video_extract_event` guarda junto al vídeo un recorte que dura lo que va de `t1` a `t2`."""
    from moviepy import VideoFileClip

    from mtpy.lib import utils

    clip_path = utils.video_extract_event(sample_video, 1, 2)
    assert clip_path == sample_video.replace('.mp4', '__1_2.mp4') and os.path.exists(clip_path)
    with VideoFileClip(clip_path) as clip:
        assert clip.duration == pytest.approx(1, abs=0.15)


def test_video_extract_frame_saves_the_frame_as_an_image(sample_video):
    """`video_extract_frame` guarda junto al vídeo el fotograma del instante pedido, con el tamaño del vídeo."""
    from PIL import Image

    from mtpy.lib import utils

    frame_path = utils.video_extract_frame(sample_video, 1.5)
    assert frame_path == sample_video.replace('.mp4', '__1_s.png')
    with Image.open(frame_path) as image:
        assert image.size == (64, 48)


def test_build_pitch_follows_the_orientation(monkeypatch):
    """`build_pitch` construye con los parámetros recibidos el campo vertical u horizontal de mplsoccer."""
    from mtpy.lib import utils

    class Horizontal:
        def __init__(self, **params):
            self.params = params

    class Vertical(Horizontal):
        pass

    monkeypatch.setitem(sys.modules, 'mplsoccer', types.SimpleNamespace(Pitch=Horizontal, VerticalPitch=Vertical))

    vertical, horizontal = utils.build_pitch('vertical', pitch_length=105), utils.build_pitch('horizontal')

    assert type(vertical) is Vertical and vertical.params == {'pitch_length': 105}
    assert type(horizontal) is Horizontal


@pytest.mark.parametrize('orientation, expected', [('horizontal', 'Pitch'), ('vertical', 'VerticalPitch')])
def test_pitch_plots_draw_on_a_pitch_with_the_requested_orientation(orientation, expected):
    """Los tres gráficos de campo dibujan sus marcas sobre un campo de mplsoccer con la orientación pedida."""
    pytest.importorskip('mplsoccer')
    import matplotlib.pyplot as plt

    from mtpy.lib import utils

    plt.switch_backend('Agg')
    fig, axes = plt.subplots(1, 3)
    play = pd.DataFrame([{
        'team': 'CDL', 'num': 9, 'position': 'fw', 'event_type': 'pass', 'event': 'pass', 'success': 1,
        'cx': 40.0, 'cy': 30.0, 'dx': 60.0, 'dy': 34.0, 'dst': 20.4
    }])

    pitches = [
        utils.plot_pitch_scatter([10, 50], [20, 40], ax=axes[0], show=False, orientation=orientation),
        utils.plot_pitch_heatmap([10, 50], [20, 40], ax=axes[1], show=False, orientation=orientation),
        utils.plot_pitch_clip(play, 'CDL', ax=axes[2], show=False, orientation=orientation),
    ]
    marks = [len(ax.collections) for ax in axes]
    plt.close(fig)

    assert [type(pitch).__name__ for pitch in pitches] == [expected] * 3 and min(marks) > 0
