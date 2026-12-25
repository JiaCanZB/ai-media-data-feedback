import json
import tempfile
import unittest
from pathlib import Path

from feedback import pipeline, privacy


ROOT = Path(__file__).resolve().parents[1]


class PrivacyTests(unittest.TestCase):
    def test_project_scoped_stable_private_key(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output"
            key = privacy.local_key(output)
            self.assertEqual(privacy.local_key(output), key)
            self.assertEqual((output / privacy.KEY_NAME).stat().st_mode & 0o777, 0o600)
            seed = (ROOT / "fixtures" / "six-mixed.json").read_bytes()
            a = privacy.protect(pipeline.collect(seed, "import", public_input=True), "alpha", key)
            b = privacy.protect(pipeline.collect(seed, "import", public_input=True), "beta", key)
            self.assertFalse({r["account"] for r in a["records"]} & {r["account"] for r in b["records"]})
            self.assertFalse({r["evidence"] for r in a["records"]} & {r["evidence"] for r in b["records"]})
            self.assertNotEqual(a["input_sha256"], pipeline.digest(seed))
            self.assertEqual(a, privacy.protect(pipeline.collect(seed, "import", public_input=True), "alpha", key))

    def test_reject_nonprivate_key(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            path = output / privacy.KEY_NAME
            path.write_bytes(bytes(32))
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                privacy.local_key(output)

    def test_failed_page_and_x_reference_aliases(self):
        key = bytes(32)
        snapshot = {"input_sha256": "raw-input", "records": [{
            "platform": "x", "account": "test-account", "provenance": {"source": "test-source"},
            "key": "raw-observation", "evidence": "old-evidence", "content_id": "test-media",
            "public_detail": {"scope": "media", "page": "test-page", "reference_post_id": "test-post",
                              "account_url": "placeholder", "content_url": None},
            "references": ["test-post"],
        }], "isolated": [{"platform": "x", "source": "test-source", "page": "test-page"}],
            "public_batch": {"sources": [{"platform": "x", "account": "test-account",
                                        "source_id": "test-source", "account_url": "placeholder"}], "pages": []}}
        data = privacy.protect(snapshot, "alpha", key)
        row, hold, source = data["records"][0], data["isolated"][0], data["public_batch"]["sources"][0]
        self.assertEqual(row["public_detail"]["reference_post_id"], row["references"][0])
        self.assertEqual(row["public_detail"]["page"], hold["page"])
        self.assertEqual(row["provenance"]["source"], hold["source"])
        self.assertEqual(row["provenance"]["source"], source["source_id"])
        self.assertEqual(row["account"], source["account"])
        self.assertRegex(row["evidence"], r"^metric-[0-9a-f]{64}$")
        self.assertNotIn("test-", str(data))
        self.assertNotIn("placeholder", str(data))

    def test_legacy_json_and_csv_handoffs_use_aliases(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            for name, csv in (("two-platforms.json", False), ("two-route-capture.csv", True)):
                source = ROOT / "fixtures" / name
                if not csv:
                    payload = json.loads(source.read_text())
                    for block in payload["sources"]:
                        block["kind"] = "authorized_export" if block["role"] == "owned" else "public_observation"
                    source = output / "synthetic-import.json"
                    source.write_text(json.dumps(payload))
                receipt = pipeline.run("alpha", source, output, "import", csv_input=csv, collect_only=True)
                folder = Path(receipt["directory"])
                snapshot = (folder / "01-snapshot.md").read_text()
                self.assertIn("project_aliases_v1", snapshot)
                self.assertIn("acct-", snapshot)
                self.assertIn("src-", snapshot)
                self.assertNotIn("douyin-owned-fixture", snapshot)
                self.assertEqual(sorted(p.name for p in folder.iterdir()), ["01-snapshot.md", "02-transfer.md"])
