import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from feedback import pipeline


ROOT = Path(__file__).resolve().parents[1]


class PreflightTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.source = self.folder / "synthetic-input.local.json"
        self.output = self.folder / "output"
        self.fixture = json.loads((ROOT / "fixtures/six-mixed.json").read_text())

    def cli(self, flags, *, preflight=True, authorized=True):
        return subprocess.run(
            [sys.executable, "-B", "-m", "feedback.pipeline", "--project", "local-demo-marker",
             *flags, *(["--authorized"] if authorized else []),
             "--out", str(self.output), *(["--preflight"] if preflight else [])],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )

    def test_preflight_ready_counts_and_is_read_only(self):
        self.source.write_text(json.dumps(self.fixture))
        r = self.cli(["--public-import", str(self.source)])
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual(data["status"], "ready_to_collect")
        self.assertEqual(data["retained"], 31)
        self.assertEqual(len(data["platforms"]), 6)
        self.assertEqual(data["retained"], data["known"] + data["missing"])
        self.assertGreater(data["zero"], 0)
        self.assertFalse(self.output.exists())
        for identifier in ("local-demo-marker", "sample-post", "https://", "douyin-public-fixture"):
            self.assertNotIn(identifier, r.stdout)

    def test_partial_locates_only_blocked_page_and_does_not_drop_valid_rows(self):
        self.fixture["sources"][0]["pages"].append(
            {"id": "private-page-code", "state": "rate_limited", "entries": [], "retry_after_seconds": 60})
        self.source.write_text(json.dumps(self.fixture))
        r = self.cli(["--public-import", str(self.source)])
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual(data["status"], "partial")
        self.assertEqual(data["retained"], 31)
        self.assertEqual(data["isolated_reasons"], {"rate_limited": 1})
        self.assertEqual(data["issues"], [{"platform": "douyin", "source_number": 1, "page_number": 2,
                                           "reason": "rate_limited"}])
        self.assertNotIn("private-page-code", r.stdout)
        self.assertFalse(self.output.exists())
        r = self.cli(["--public-import", str(self.source)], preflight=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        folder = Path(json.loads(r.stdout)["directory"])
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["01-snapshot.md", "02-transfer.md"])
        self.assertNotIn("private-page-code", (folder / "01-snapshot.md").read_text())

    def test_empty_batch_is_blocked_in_both_paths_before_key_creation(self):
        s = copy.deepcopy(self.fixture["sources"][0])
        s["pages"] = [{"id": "blocked", "state": "permission_denied", "entries": []}]
        self.source.write_text(json.dumps({"schema": 1, "sources": [s]}))
        r = self.cli(["--public-import", str(self.source)])
        self.assertEqual(r.returncode, 2)
        self.assertEqual(json.loads(r.stdout)["status"], "blocked")
        self.assertEqual(json.loads(r.stdout)["retained"], 0)
        self.assertEqual(self.cli(["--public-import", str(self.source)], preflight=False).returncode, 2)
        self.assertFalse(self.output.exists())

    def test_all_missing_versus_valid_exact_zero(self):
        s = copy.deepcopy(self.fixture["sources"][0])
        a = s["pages"][0]["entries"][0]
        s["pages"] = [{"id": "page", "state": "ok", "entries": [a]}]
        for value, status, zero in ((None, "needs_evidence", 0), (0, "ready_to_collect", 1)):
            a["metrics"] = {"visible_followers": value}
            self.source.write_text(json.dumps({"schema": 1, "sources": [s]}))
            data = pipeline.preflight("demo", self.source, "import", public_input=True)
            self.assertEqual((data["status"], data["zero"]), (status, zero))

    def test_bad_input_and_missing_authorization_do_not_leak(self):
        self.source.write_text('{"private-marker":')
        flags = ["--public-import", str(self.source)]
        r = self.cli(flags)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(json.loads(r.stdout)["error"], "input_unreadable_or_invalid")
        self.assertNotIn("private-marker", r.stdout + r.stderr)
        r = self.cli(flags, authorized=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("--authorized", r.stderr)
        self.assertFalse(self.output.exists())

    def test_legacy_csv_and_json_use_the_same_preflight(self):
        for flag, name in (("--capture-csv", "two-route-capture.csv"), ("--import-file", "two-platforms.json")):
            source = ROOT / "fixtures" / name
            if flag == "--import-file":
                payload = json.loads(source.read_text())
                for block in payload["sources"]:
                    block["kind"] = "authorized_export" if block["role"] == "owned" else "public_observation"
                self.source.write_text(json.dumps(payload))
                source = self.source
            r = self.cli([flag, str(source)])
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(r.stdout)
            self.assertEqual(data["status"], "ready_to_collect")
            self.assertGreater(data["retained"], 0)
            self.assertFalse(self.output.exists())
        for flag, source in (("--capture-csv", ROOT / "fixtures/two-route-capture.csv"),
                             ("--import-file", self.source)):
            r = self.cli([flag, str(source), "--collect-only"], preflight=False)
            self.assertEqual(r.returncode, 0, r.stderr)
            result = json.loads(r.stdout)
            self.assertEqual(result["status"], "ready_for_ops")
            folder = Path(result["directory"])
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ["01-snapshot.md", "02-transfer.md"])
            snapshot = pipeline.read_artifact(folder, result["snapshot"], result["project"], result["revision"],
                                              "01-snapshot")
            self.assertEqual(snapshot["privacy"], "project_aliases_v1")
            self.assertEqual(pipeline.read_artifact(folder, result["transfer"], result["project"], result["revision"],
                                                   "02-transfer")["snapshot"], result["snapshot"])
