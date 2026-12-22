"""Pruebas con HTML sintético y runners simulados, sin navegador ni CSV reales."""
import ast
import contextlib
import io
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import pandas as pd
from scripts.property_details import OPTIONAL_COLUMNS, parse_used_details

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = '''<div class="details-property"><ul>
<li>160 m² construidos, 130 m² útiles</li><li>2 plantas</li>
<li>Orientación sur</li><li>Construido en 1995</li>
<li>Calefacción individual: Eléctrica</li>
<li><span>Consumo: </span><span class="icon-energy-c-g">382,6 kWh/m² año</span></li>
</ul></div>'''


class ChaletDetailsTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        for name in ['webbrowser.open', 'webbrowser.open_new', 'webbrowser.open_new_tab',
                     'subprocess.Popen', 'os.system']:
            self.stack.enter_context(patch(name, side_effect=AssertionError('Efecto externo prohibido')))
        source = ast.parse((ROOT / 'scripts/scrapers.py').read_text())
        # Solo cargar funciones inspeccionadas; no importar el módulo ni Selenium.
        functions = [n for n in source.body if isinstance(n, ast.FunctionDef)
                     and n.name in {'run_scraper', '_scrape_old_runner'}]
        self.env = {'pd': pd, 'OPTIONAL_COLUMNS': OPTIONAL_COLUMNS,
                    'extract_shape_from_url': lambda url: 'zona-prueba',
                    'initialize_driver': Mock(side_effect=AssertionError('Navegador prohibido'))}
        exec(compile(ast.Module(body=functions, type_ignores=[]), '<isolated chalet runners>', 'exec'), self.env)

    def test_routing_preserves_chalet_filters(self):
        old = Mock(); new = Mock()
        self.env.update(_scrape_old_runner=old, _scrape_new_runner=new)
        for kind in ['Used', 'Chalet', 'Reform', 'Land']:
            self.env['run_scraper']('Buy', kind, 100000, 240000, 80, 200, 'mapa', 'test', log_callback=Mock())
            self.assertEqual(old.call_args.kwargs['collect_used_details'], kind in ('Used', 'Chalet'))
            if kind == 'Chalet':
                url = old.call_args.args[0]
                for token in ['venta-viviendas', 'chalets,', 'precio-hasta_240000', 'precio-desde_100000',
                              'metros-cuadrados-mas-de_80', 'metros-cuadrados-menos-de_200', 'shape=zona-prueba']:
                    self.assertIn(token, url)
                for token in ['ascensor,', 'exterior,', 'ultimas-plantas', 'plantas-intermedias']:
                    self.assertNotIn(token, url)
        self.env['run_scraper']('Rent', 'Used', 1000, 1200, 80, 200, '', 'test', log_callback=Mock())
        self.assertFalse(old.call_args.kwargs.get('collect_used_details', False))

    def test_chalet_features_and_missing_data(self):
        record = parse_used_details(SAMPLE)
        self.assertEqual(record['Useful area (m²)'], 130)
        self.assertEqual(record['Construction year'], 1995)
        self.assertEqual(record['Orientation'], 'sur')
        self.assertEqual(record['Energy rating'], 'G')
        self.assertAlmostEqual(record['Energy consumption (kWh/m² year)'], 382.6)
        self.assertIs(record['No heating'], False)
        # Número de plantas de la casa no es la planta del apartamento.
        self.assertIsNone(record['Floor'])
        self.assertTrue(all(v is None for v in parse_used_details('<li>3 habitaciones</li>').values()))

    def test_chalet_csv_contains_optional_fields_and_keeps_missing_rows(self):
        def listing(data, url):
            data.extend([{'Link': 'A', 'Price (€)': 200000, 'Area (m²)': 160, 'Hab': 3},
                         {'Link': 'B', 'Price (€)': 190000, 'Area (m²)': 150, 'Hab': 3}])
            return True
        records = [{'Location': 'X', **parse_used_details(SAMPLE)},
                   {'Location': 'Y', **dict.fromkeys(OPTIONAL_COLUMNS)}]
        details = Mock(return_value=(records, 2))
        self.env.update(_get_search_metadata=Mock(return_value=(1, '2')),
                        scrape_list_page_details=listing, get_used_details_for_links=details,
                        get_location_for_links=Mock(side_effect=AssertionError('Ruta incorrecta')))
        captured = []
        def capture(frame, *args, **kwargs):
            captured.append(frame.copy())
        with patch('os.makedirs'), patch.object(pd.DataFrame, 'to_csv', capture):
            self.env['run_scraper']('Buy', 'Chalet', 100000, 240000, 80, 200,
                                   'mapa', 'chalet_test', log_callback=Mock())
        frame = captured[0]
        self.assertEqual(frame.Link.tolist(), ['A', 'B'])
        self.assertTrue(set(OPTIONAL_COLUMNS).issubset(frame.columns))
        self.assertEqual(frame.loc[0, 'Useful area (m²)'], 130)
        self.assertTrue(frame.loc[1, list(OPTIONAL_COLUMNS)].isna().all())
        details.assert_called_once()


if __name__ == '__main__':
    unittest.main()
