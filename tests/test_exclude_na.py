"""Pruebas aisladas: cargar solo funciones, nunca ejecutar celdas de la notebook."""
import ast
import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd


class ExcludeNaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / 'nb/Analytics.ipynb'
        notebook = json.loads(path.read_text())
        names = {'optional_numeric_mask', 'optional_choices_mask', 'filter_buy_rows'}
        definitions = []
        for cell in notebook['cells']:
            source = ''.join(cell.get('source', []))
            if cell['cell_type'] != 'code' or 'def filter_buy_rows' not in source:
                continue
            for node in ast.parse(source).body:
                if isinstance(node, ast.FunctionDef) and node.name in names:
                    assert not node.decorator_list
                    for default in node.args.defaults:
                        ast.literal_eval(default)
                    for part in ast.walk(node):
                        if isinstance(part, ast.ImportFrom):
                            assert part.module == 'IPython.display'
                        if isinstance(part, ast.Import):
                            assert all(alias.name == 'operator' for alias in part.names)
                        if isinstance(part, ast.Call):
                            name = getattr(part.func, 'id', getattr(part.func, 'attr', ''))
                            assert name not in {'open', 'exec', 'eval', 'system', 'Popen', 'run',
                                                'open_new', 'open_new_tab', 'startfile', '__import__'}
                    definitions.append(node)
        assert {node.name for node in definitions} == names
        env = {'pd': pd, 'np': np}
        # Se definen solo estas funciones; no se ejecuta ninguna celda ni llamada guardada.
        exec(compile(ast.Module(body=definitions, type_ignores=[]), '<isolated filter functions>', 'exec'), env)
        cls.filter = staticmethod(env['filter_buy_rows'])

    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        for target in ['webbrowser.open', 'webbrowser.open_new', 'webbrowser.open_new_tab',
                       'subprocess.Popen', 'os.system']:
            self.stack.enter_context(patch(target, side_effect=AssertionError('Efecto externo prohibido')))
        self.display = self.stack.enter_context(patch('IPython.display.display'))
        self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))

    def data(self):
        return pd.DataFrame({'Link': list('abcd'), 'Location': ['X'] * 4,
            'Price (€)': [200000] * 4, 'Area (m²)': [100] * 4,
            'Hab': [3] * 4, 'Price/SqM': [2000] * 4})

    def apply(self, df, **kwargs):
        options = dict(construction_year=None, construction_decade=None, max_price_useful_sqm=None)
        options.update(kwargs)
        return self.filter(df, **options)

    def test_all_optional_filters_keep_na_by_default_and_exclude_selectively(self):
        cases = [
            ('useful_area', 'Useful area (m²)', [90, 70, None, 'bad'], ('>=', 80)),
            ('construction_year', 'Construction year', [1990, 1989, None, 'bad'], ('>=', 1990)),
            ('construction_decade', 'Construction year', [1999, 2000, None, 'bad'], ('==', 1990)),
            ('energy_consumption', 'Energy consumption (kWh/m² year)', [79, 80, None, 'bad'], ('<', 80)),
            ('max_price_useful_sqm', 'Useful area (m²)', [100, 50, None, 0], 3000),
            ('min_floor', 'Floor', [2, 1, None, 'bad'], 2),
            ('orientation', 'Orientation', ['sur', 'norte', None, '  '], ['sur']),
            ('energy_rating', 'Energy rating', ['B', 'G', None, ''], ['A', 'B']),
            ('no_heating', 'No heating', [False, True, None, 'bad'], False),
        ]
        for parameter, column, values, criterion in cases:
            with self.subTest(parameter=parameter):
                df = self.data(); df[column] = values
                original = df.copy(deep=True)
                self.assertEqual(self.apply(df, **{parameter: criterion}).Link.tolist(), ['a', 'c', 'd'])
                self.assertEqual(self.apply(df, exclude_na=[parameter], **{parameter: criterion}).Link.tolist(), ['a'])
                self.assertIn('dato desconocido (NA)', self.display.call_args.args[0].data)
                pd.testing.assert_frame_equal(df, original)

    def test_nineties_boundaries(self):
        df = self.data()
        df['Construction year'] = [1989, 1990, 1999, 2000]
        result = self.apply(df, construction_decade=('==', 1990), exclude_na=['construction_decade'])
        self.assertEqual(result.Link.tolist(), ['b', 'c'])

    def test_missing_columns(self):
        for name in ['useful_area', 'construction_year', 'construction_decade', 'energy_consumption',
                     'max_price_useful_sqm', 'min_floor', 'orientation', 'energy_rating', 'no_heating']:
            with self.subTest(parameter=name):
                self.assertEqual(len(self.apply(self.data())), 4)
                self.assertTrue(self.apply(self.data(), exclude_na=[name]).empty)

    def test_selective_and_combined_exclusion_with_disabled_criteria(self):
        df = self.data()
        df['Construction year'] = [1991, 1992, None, None]
        df['Orientation'] = [None, 'sur', 'sur', None]
        self.assertEqual(self.apply(df, exclude_na=['construction_decade']).Link.tolist(), ['a', 'b'])
        self.assertEqual(self.apply(df, exclude_na=['construction_decade', 'orientation']).Link.tolist(), ['b'])
        self.assertEqual(len(self.apply(df, exclude_na=[])), 4)
        self.assertEqual(len(self.apply(df, exclude_na=None)), 4)

    def test_zero_and_false_are_known_values(self):
        df = self.data()
        df['Floor'] = ['bajo', 0, None, 2]
        df['No heating'] = [False, True, None, False]
        df['Energy consumption (kWh/m² year)'] = [0, 40, None, 50]
        self.assertEqual(self.apply(df, exclude_na=['min_floor', 'no_heating', 'energy_consumption']).Link.tolist(), ['a', 'b', 'd'])

    def test_invalid_configuration_is_not_silently_ignored(self):
        for config in [True, 1, ['typo'], [None]]:
            with self.subTest(config=config), self.assertRaises(ValueError):
                self.apply(self.data(), exclude_na=config)


if __name__ == '__main__':
    unittest.main()
