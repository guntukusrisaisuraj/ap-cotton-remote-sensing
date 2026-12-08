import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from recover_usda_cdl_download import recover_download, validate_206_headers


class TestRecovery(unittest.TestCase):
    def test_http_200_rejected(self):
        with self.assertRaises(RuntimeError):
            validate_206_headers(200, None, 100)

    def test_invalid_content_range_rejected(self):
        with self.assertRaises(RuntimeError):
            validate_206_headers(206, "bytes 0-10/20", 100)

    @patch("recover_usda_cdl_download.requests.get")
    def test_http_206_resume_and_rename(self, mock_get):
        with tempfile.TemporaryDirectory() as tmp:
            z_src = Path(tmp) / "src.zip"
            with zipfile.ZipFile(z_src, "w") as zf:
                zf.writestr("a.txt", "hello world")
            full_bytes = z_src.read_bytes()
            split = len(full_bytes) // 2

            part = Path(tmp) / "test.zip.part"
            part.write_bytes(full_bytes[:split])

            mock_resp = MagicMock()
            mock_resp.__enter__.return_value = mock_resp
            mock_resp.status_code = 206
            mock_resp.headers = {"Content-Range": f"bytes {split}-{len(full_bytes)-1}/{len(full_bytes)}"}
            mock_resp.iter_content.return_value = [full_bytes[split:]]
            mock_get.return_value = mock_resp

            res = recover_download(part, expected_total=len(full_bytes))
            self.assertEqual(res["status"], "RECOVERED_AND_VERIFIED")
            self.assertTrue((Path(tmp) / "test.zip").exists())


if __name__ == "__main__":
    unittest.main()
