import unittest
from unittest.mock import Mock, patch
from scripts import scrapers


class NewFloorTests(unittest.TestCase):
    def run_rows(self, is_rent=False):
        labels = ['Bajo ext.', 'Entreplanta', 'Entrepiso', '1ª planta ext.', '2ª planta ext.', '12ª planta int.', '', 'Exterior', 'missing']
        rows = []
        for index, label in enumerate(labels):
            row = Mock()
            row.get_attribute.side_effect = lambda name, i=index: 'table__row' if name == 'class' else f'https://example.test/{i}'
            cells = [Mock(text='200000 €'), Mock(text='3 dorm'), Mock(text='101 m²')]
            if label != 'missing':
                cells.append(Mock(text=label))
            row.find_elements.return_value = cells
            row.find_element.return_value = Mock(text='200.000 €')
            rows.append(row)
        table = Mock(); table.find_elements.return_value = rows
        wait = Mock(); wait.until.side_effect = [Mock(text='Valencia'), table]
        driver = Mock()
        with patch.object(scrapers, 'initialize_driver', return_value=driver), patch.object(scrapers, 'WebDriverWait', return_value=wait):
            result = scrapers.scrape_new_property_details('https://example.test/promotion', is_rent=is_rent)
        driver.quit.assert_called_once()
        return rows, result

    def test_buy_checks_floor_before_price_and_keeps_unknown(self):
        rows, result = self.run_rows()
        self.assertEqual([r['Floor'] for r in result], [2, 12, None, None, None])
        for row in rows[:4]:
            row.find_element.assert_not_called()
        self.assertTrue(all(r['Area (m²)'] == '101 ' for r in result))
        self.assertTrue(all(r['Price (€)'] == '200000 ' for r in result))

    def test_rent_does_not_apply_buy_floor_exclusion(self):
        _, result = self.run_rows(is_rent=True)
        self.assertEqual(len(result), 9)


if __name__ == '__main__':
    unittest.main()
