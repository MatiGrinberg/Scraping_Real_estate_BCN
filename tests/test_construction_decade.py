import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd


class ConstructionDecadeTests(unittest.TestCase):
    def setUp(self):
        nb = json.loads((Path(__file__).resolve().parents[1] / 'nb/Analytics.ipynb').read_text())
        self.sources = [''.join(c.get('source', [])) for c in nb['cells']]
        self.env = {'pd': pd, 'np': np}
        exec(next(s for s in self.sources if 'def filter_buy_rows' in s), self.env)
        self.data = pd.DataFrame({'Link': list('abcdef'), 'Location': ['X'] * 6,
            'Price (€)': [200000] * 6, 'Area (m²)': [100] * 6, 'Hab': [3] * 6,
            'Price/SqM': [2000] * 6, 'Construction year': ['1989', '1990', '1999', '2000', None, 'desconocido']})

    def filtered(self, df=None, **kwargs):
        with patch('IPython.display.display'), contextlib.redirect_stdout(io.StringIO()):
            return self.env['filter_buy_rows'](self.data if df is None else df,
                construction_year=None, **kwargs)

    def test_decade_boundaries_and_unknowns(self):
        result = self.filtered(construction_decade=('==', 1990))
        self.assertEqual(result.Link.tolist(), ['b', 'c', 'e', 'f'])
        self.assertEqual(result['Construction decade'].dropna().tolist(), [1990, 1990])
        self.assertEqual(str(result['Construction decade'].dtype), 'Int64')
        self.assertEqual(self.filtered(construction_decade=('>=', 1990)).Link.tolist(), list('bcdef'))
        self.assertEqual(len(self.filtered()), 6)
        self.assertNotIn('Construction decade', self.data)

    def test_old_csv_and_invalid_years(self):
        self.assertEqual(len(self.filtered(self.data.drop(columns='Construction year'), construction_decade=('==', 1990))), 6)
        d = self.data.copy()
        d['Construction year'] = [0, -1, np.inf, -np.inf, None, 'bad']
        result = self.filtered(d, construction_decade=('>=', 2000))
        self.assertEqual(len(result), 6)
        self.assertTrue(result['Construction decade'].isna().all())

    def test_cleaning_and_value_counts(self):
        env = dict(self.env, df_csv=self.data.copy(), csv_land_mask=pd.Series(False, index=self.data.index),
                   modo='COMPRA', is_rent=False, display=lambda *a: None)
        with contextlib.redirect_stdout(io.StringIO()):
            exec(next(s for s in self.sources if '#  CARGAR Y LIMPIAR DATOS' in s), env)
        result = env['df']
        self.assertEqual(len(result), 6)
        self.assertEqual(result['Construction decade'].dropna().tolist(), [1980, 1990, 1990, 2000])
        counts = result['Construction decade'].value_counts(dropna=False).sort_index(na_position='last')
        self.assertEqual(counts.tolist(), [1, 2, 1, 2])
        self.assertTrue(result['Construction decade'].iloc[-2:].isna().all())


if __name__ == '__main__':
    unittest.main()
