import os
import unittest
from unittest.mock import MagicMock, patch
import requests

from authentication_check import classify_http_400, run_auth_check


class TestAuthHTTP400(unittest.TestCase):
    def test_missing_credentials(self):
        with patch.dict(os.environ, {}, clear=True):
            res = run_auth_check()
            self.assertEqual(res["category"], "MISSING_ENV_CREDENTIALS")

    @patch.dict(os.environ, {"CDSE_USER": "u", "CDSE_PASSWORD": "p"})
    @patch("authentication_check.requests.post")
    def test_valid_auth(self, mock_post):
        m = MagicMock(status_code=200)
        m.json.return_value = {"access_token": "tok"}
        mock_post.return_value = m
        self.assertEqual(run_auth_check()["status"], "SUCCESS")

    @patch.dict(os.environ, {"CDSE_USER": "u", "CDSE_PASSWORD": "p"})
    @patch("authentication_check.requests.post")
    def test_invalid_grant_400(self, mock_post):
        m = MagicMock(status_code=400)
        m.json.return_value = {"error": "invalid_grant", "error_description": "Invalid user credentials"}
        mock_post.return_value = m
        res = run_auth_check()
        self.assertEqual(res["category"], "invalid_grant")

    def test_totp_classification(self):
        self.assertEqual(classify_http_400({"error": "invalid_grant", "error_description": "Invalid TOTP"}), "account_or_2fa_issue")

    @patch.dict(os.environ, {"CDSE_USER": "u", "CDSE_PASSWORD": "p"})
    @patch("authentication_check.requests.post", side_effect=requests.exceptions.Timeout())
    def test_timeout(self, _):
        self.assertEqual(run_auth_check()["category"], "network_timeout")


if __name__ == "__main__":
    unittest.main()
