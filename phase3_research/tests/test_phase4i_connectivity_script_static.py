"""Static-only checks for the manual connectivity diagnostic; no request is made."""
import ast
from datetime import datetime
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "phase4f2_earth_search_metadata_test.py"
SOURCE = SCRIPT.read_text(encoding="utf-8")
TREE = ast.parse(SOURCE, filename=str(SCRIPT))


def resolve_static(node, names):
    if isinstance(node, ast.Name):
        return names[node.id]
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.List):
        return [resolve_static(value, names) for value in node.elts]
    if isinstance(node, ast.Tuple):
        return tuple(resolve_static(value, names) for value in node.elts)
    if isinstance(node, ast.Dict):
        return {
            resolve_static(key, names): resolve_static(value, names)
            for key, value in zip(node.keys, node.values)
        }
    return ast.literal_eval(node)


class ManualConnectivityScriptStaticTests(unittest.TestCase):
    def test_syntax_compiles_without_executing_script(self):
        compile(SOURCE, str(SCRIPT), "exec")

    def test_endpoint_and_request_configuration(self):
        assignment_nodes = {
            node.targets[0].id: node.value
            for node in TREE.body
            if isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in {"ENDPOINT", "EXPECTED_COLLECTION", "TIMEOUT", "REQUEST_JSON"}
        }
        names = {
            "ENDPOINT": resolve_static(assignment_nodes["ENDPOINT"], {}),
            "EXPECTED_COLLECTION": resolve_static(assignment_nodes["EXPECTED_COLLECTION"], {}),
            "TIMEOUT": resolve_static(assignment_nodes["TIMEOUT"], {}),
        }
        request_json = resolve_static(assignment_nodes["REQUEST_JSON"], names)
        self.assertEqual(names["ENDPOINT"], "https://earth-search.aws.element84.com/v1/search")
        self.assertEqual(names["EXPECTED_COLLECTION"], "sentinel-2-l2a")
        self.assertEqual(names["TIMEOUT"], (10, 30))
        self.assertEqual(request_json["collections"], ["sentinel-2-l2a"])
        self.assertEqual(request_json["bbox"], [76.7, 12.6, 84.8, 19.2])
        self.assertEqual(request_json["datetime"], "2026-06-01T00:00:00Z/2026-11-04T23:59:59Z")
        self.assertEqual(request_json["query"], {"eo:cloud_cover": {"lt": 30}})
        self.assertEqual(request_json["limit"], 100)
        self.assertNotIn("sortby", request_json)
        self.assertFalse({"page", "token"}.intersection(request_json))

    def test_bbox_and_datetime_are_well_formed(self):
        request_node = next(
            node.value for node in TREE.body
            if isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "REQUEST_JSON"
        )
        request_json = resolve_static(request_node, {"EXPECTED_COLLECTION": "sentinel-2-l2a"})
        west, south, east, north = request_json["bbox"]
        self.assertTrue(-180 <= west < east <= 180)
        self.assertTrue(-90 <= south < north <= 90)
        start, end = request_json["datetime"].split("/")
        parsed_start = datetime.fromisoformat(start.replace("Z", "+00:00"))
        parsed_end = datetime.fromisoformat(end.replace("Z", "+00:00"))
        self.assertLess(parsed_start, parsed_end)

    def test_exactly_one_requests_post_call_and_no_other_http_verb(self):
        calls = [node for node in ast.walk(TREE) if isinstance(node, ast.Call)]
        post_calls = [
            node for node in calls
            if isinstance(node.func, ast.Attribute) and node.func.attr == "post"
        ]
        network_calls = [
            node for node in calls
            if isinstance(node.func, ast.Attribute)
            and node.func.attr.lower() in {"get", "put", "patch", "delete", "request", "urlopen"}
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id in {"session", "requests"}
        ]
        self.assertEqual(len(post_calls), 1)
        self.assertEqual(network_calls, [])

    def test_request_has_finite_timeouts_tls_and_no_redirects(self):
        post = next(
            node for node in ast.walk(TREE)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "post"
        )
        kwargs = {kw.arg: kw.value for kw in post.keywords}
        self.assertEqual(kwargs["timeout"].id, "TIMEOUT")
        self.assertIs(ast.literal_eval(kwargs["verify"]), True)
        self.assertIs(ast.literal_eval(kwargs["allow_redirects"]), False)
        self.assertEqual(kwargs["json"].id, "REQUEST_JSON")
        self.assertEqual(kwargs["headers"].id, "REQUEST_HEADERS")

    def test_headers_and_bounded_http_error_body_capture(self):
        assignments = {
            node.targets[0].id: node.value
            for node in TREE.body
            if isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in {"REQUEST_HEADERS", "MAX_ERROR_BODY_CHARS"}
        }
        headers = resolve_static(assignments["REQUEST_HEADERS"], {})
        self.assertEqual(headers["Accept"], "application/geo+json")
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertEqual(resolve_static(assignments["MAX_ERROR_BODY_CHARS"], {}), 2000)
        self.assertIn('response.text[:MAX_ERROR_BODY_CHARS]', SOURCE)
        self.assertIn('"http_error_body_truncated"', SOURCE)

    def test_zero_retry_adapter_and_standalone_separation(self):
        self.assertIn("HTTPAdapter(max_retries=0)", SOURCE)
        imports = [
            alias.name.split(".")[0]
            for node in TREE.body if isinstance(node, (ast.Import, ast.ImportFrom))
            for alias in node.names
        ]
        self.assertNotIn("phase4_acquisition", imports)
        self.assertNotIn("rasterio", imports)
        self.assertNotIn("cog_window_decoder", imports)
        self.assertNotIn("assets", SOURCE.lower())
        self.assertNotIn("href", SOURCE.lower())


if __name__ == "__main__":
    unittest.main()
