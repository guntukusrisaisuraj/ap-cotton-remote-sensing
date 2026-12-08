import sys, unittest
from pathlib import Path
from streamlit.testing.v1 import AppTest

APP=Path(__file__).resolve().parents[2]/"dashboard"/"app.py"

class DashboardSmokeTests(unittest.TestCase):
    def test_dashboard_renders_candidate_map_exports_and_research_status(self):
        at=AppTest.from_file(str(APP),default_timeout=45).run()
        self.assertEqual(len(at.exception),0,[x.message for x in at.exception])
        labels=[tab.label for tab in at.tabs]
        self.assertIn("Candidate map",labels);self.assertIn("Candidate data",labels);self.assertIn("Exports",labels)
        self.assertTrue(any("128" in m.value for m in at.metric))
        self.assertGreaterEqual(len(at.get("download_button")),7)

    def test_existing_model_load_button_uses_preserved_artifact(self):
        at=AppTest.from_file(str(APP),default_timeout=45).run()
        button=next(x for x in at.button if x.label=="Load model metadata")
        button.click().run()
        self.assertEqual(len(at.exception),0,[x.message for x in at.exception])
        self.assertTrue(any("Loaded local model" in x.value for x in at.success))

if __name__=="__main__":unittest.main()
