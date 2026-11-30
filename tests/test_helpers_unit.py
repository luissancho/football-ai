"""Tests de las utilidades de formato de datos (`mtpy/core/utils/helpers.py`) sin base de datos."""
import warnings

import pandas as pd

from mtpy.core.utils.helpers import format_data


def test_format_data_with_extra_columns_raises_no_setting_with_copy_warning():
    """`format_data` recorta el frame a las columnas del modelo; con columnas de más el recorte no debe dar
    `SettingWithCopyWarning` al formatear, y el frame del llamador no cambia."""
    meta = {'team_id': ['int', 3], 'team': ['str', None, False], 'goals': ['int', 2]}
    frame = pd.DataFrame({'team_id': [1], 'team': ['A'], 'goals': [3], 'notes': [2]})
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        out = format_data(frame, meta=meta)
    assert [w for w in caught if type(w.message).__name__ == 'SettingWithCopyWarning'] == []
    assert list(out.columns) == ['team_id', 'team', 'goals'] and list(frame.columns)[-1] == 'notes'
