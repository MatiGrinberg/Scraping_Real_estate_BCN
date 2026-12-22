import unittest
from unittest.mock import Mock, patch
from selenium.common.exceptions import TimeoutException
from scripts import scrapers


class ImmediateWait:
    def __init__(self, driver, timeout):
        assert timeout == 60
        self.driver = driver

    def until(self, condition):
        result = condition(self.driver)
        if not result:
            raise TimeoutException('Elementos ausentes')
        return result


class SearchMetadataTests(unittest.TestCase):
    def driver(self, count='194 casas', pages=('1', '2', '7', 'Siguiente'), links=2):
        driver = Mock(title='Resultados', current_url='https://example.test/search')
        def find(by, selector):
            if selector == '#h1-container__text, h1':
                return [Mock(text=count)]
            if selector == 'div.pagination li':
                return [Mock(text=p) for p in pages]
            if selector == 'article.item':
                return [Mock()] * links
            return [Mock(get_attribute=Mock(return_value=f'https://example.test/inmueble/{i}')) for i in range(links)]
        driver.find_elements.side_effect = find
        return driver

    def run_metadata(self, driver):
        with patch.object(scrapers, 'initialize_driver', return_value=driver), patch.object(scrapers, 'WebDriverWait', ImmediateWait):
            return scrapers._get_search_metadata('https://example.test/search', Mock())

    def test_reads_numeric_pages_without_assuming_penultimate_item(self):
        driver = self.driver(pages=('1', '2', '7'))
        self.assertEqual(self.run_metadata(driver), (7, '194'))
        driver.set_page_load_timeout.assert_called_once_with(60)
        driver.quit.assert_called_once()

    def test_missing_heading_reports_context_and_closes(self):
        driver = self.driver(count='Verifica tu acceso')
        with self.assertRaises(scrapers.SearchMetadataError) as caught:
            self.run_metadata(driver)
        for text in ['Leer cantidad', 'TimeoutException', 'URL recibida', 'Resultados']:
            self.assertIn(text, str(caught.exception))
        driver.quit.assert_called_once()

    def test_missing_pagination_does_not_default_to_one(self):
        with self.assertRaises(scrapers.SearchMetadataError):
            self.run_metadata(self.driver(pages=()))

    def test_single_page_requires_all_results(self):
        self.assertEqual(self.run_metadata(self.driver(count='2 casas', pages=())), (1, '2'))

    def test_zero_results_stops(self):
        with self.assertRaisesRegex(scrapers.SearchMetadataError, '0 propiedades'):
            self.run_metadata(self.driver(count='0 casas', pages=(), links=0))

    def test_navigation_failure_closes_driver(self):
        driver = self.driver()
        driver.get.side_effect = RuntimeError('Sin conexión')
        with self.assertRaisesRegex(scrapers.SearchMetadataError, 'Cargar la URL'):
            self.run_metadata(driver)
        driver.quit.assert_called_once()

    def test_navigation_timeout_can_recover(self):
        driver = self.driver()
        driver.get.side_effect = TimeoutException()
        self.assertEqual(self.run_metadata(driver), (7, '194'))


if __name__ == '__main__':
    unittest.main()
