import unittest
from unittest.mock import MagicMock, patch
import requests

from acquire_cdl_cropscape_resilient import query_cropscape_resilient


class TestCropScapeResilient(unittest.TestCase):
    @patch("acquire_cdl_cropscape_resilient.time.sleep", return_value=None)
    @patch("acquire_cdl_cropscape_resilient.requests.get")
    def test_timeout_retries(self, mock_get, _):
        mock_get.side_effect = requests.exceptions.ReadTimeout("timed out")
        res = query_cropscape_resilient("https://example.com", max_retries=3)
        self.assertEqual(res["status"], "SERVICE_TIMEOUT")
        self.assertEqual(mock_get.call_count, 3)

    @patch("acquire_cdl_cropscape_resilient.requests.get")
    def test_malformed_xml(self, mock_get):
        m = MagicMock()
        m.text = "<bad"
        mock_get.return_value = m
        res = query_cropscape_resilient("https://example.com")
        self.assertEqual(res["status"], "INVALID_SERVICE_RESPONSE")

    @patch("acquire_cdl_cropscape_resilient.requests.get")
    def test_success(self, mock_get):
        m = MagicMock()
        m.text = "<r><returnURL>https://example.com/a.tif</returnURL></r>"
        mock_get.return_value = m
        res = query_cropscape_resilient("https://example.com")
        self.assertEqual(res["status"], "SERVICE_RESPONSIVE")


if __name__ == "__main__":
    unittest.main()
