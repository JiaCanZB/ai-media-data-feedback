import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from feedback import handoff_zip, pipeline, privacy


ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "fixtures/six-mixed.json"
CSV = ROOT / "fixtures/two-route-capture.csv"


class HandoffZipTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name) / "local-private-marker"

    def collect(self, *, export=True):
        return pipeline.run("group-a", PUBLIC, self.out, "import", public_input=True, export_zip=export)

    def cli(self, *args, project="demo"):
        return subprocess.run(
            [sys.executable, "-B", "-m", "feedback.pipeline", "--project", project,
             "--out", str(self.out), "--export-zip", *map(str, args)],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )

    def test_only_the_verified_pair_no_extra_data(self):
        original = self.collect(export=False)
        self.assertNotIn("archive", original)
        folder = Path(original["directory"])
        (folder / "private.csv").write_bytes(b"private-marker")
        (folder / "01-snapshot.md.bak").write_bytes(b"private-marker")
        result = self.collect()
        ref = result.pop("archive")
        self.assertEqual(result, original)
        path = folder.parent / ref["file"]
        self.assertEqual(path.name, original["revision"] + ".handoff.zip")
        data = path.read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), ref["sha256"])
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        with zipfile.ZipFile(path) as z:
            self.assertEqual(z.namelist(), ["01-snapshot.md", "02-transfer.md"])
            for name in z.namelist():
                self.assertEqual(z.read(name), (folder / name).read_bytes())
            body = z.read("01-snapshot.md")
            self.assertIn(b"project_aliases_v1", body)
            for marker in (b"https://", b"douyin-public-fixture", b"sample-post", b"private-marker"):
                self.assertNotIn(marker, body)
        self.assertNotIn((self.out / privacy.KEY_NAME).read_bytes(), data)
        self.assertEqual(self.collect()["archive"], ref)
        path.write_bytes(b"conflict")
        with self.assertRaises(ValueError):
            self.collect()
        self.assertEqual(path.read_bytes(), b"conflict")

    def test_cli_supports_all_import_routes(self):
        payload = json.loads((ROOT / "fixtures/two-platforms.json").read_text())
        for block in payload["sources"]:
            block["kind"] = "authorized_export" if block["role"] == "owned" else "public_observation"
        source = self.out.parent / "synthetic.local.json"
        source.write_text(json.dumps(payload))
        for flags in (("--public-import", PUBLIC), ("--capture-csv", CSV, "--collect-only"),
                      ("--import-file", source, "--collect-only")):
            p = self.cli("--authorized", *flags)
            self.assertEqual(p.returncode, 0, p.stderr)
            r = json.loads(p.stdout)
            self.assertTrue((Path(r["directory"]).parent / r["archive"]["file"]).is_file())

    def test_rejects_samples_preflight_and_unapproved_exports(self):
        for flags in (("--public-sample", "mixed"), ("--authorized", "--capture-csv", CSV),
                      ("--public-import", PUBLIC), ("--authorized", "--public-import", PUBLIC, "--preflight")):
            self.assertEqual(self.cli(*flags).returncode, 2)
            self.assertFalse(self.out.exists())

    def test_plain_project_must_not_repeat_account_or_long_number(self):
        for project in ("Douyin-Owned-Fixture", "test-12345678901"):
            with self.assertRaises(ValueError):
                pipeline.run(project, CSV, self.out, "import", csv_input=True, collect_only=True, export_zip=True)
        self.assertFalse(self.out.exists())

    def test_project_rejects_conflicting_csv_rows_before_writing(self):
        text = CSV.read_text().rstrip()
        row = text.splitlines()[1].replace("douyin-owned-fixture,douyin-owned-fixture,",
                                           "heldAccount,heldSource,")
        source = self.out.parent / "held.local.csv"
        source.write_text(text + "\n" + row + "\n" + row.replace(",2000,", ",1999,") + "\n")
        for project in ("heldaccount", "heldSource"):
            p = self.cli("--capture-csv", source, "--collect-only", "--authorized", project=project)
            self.assertEqual(p.returncode, 2)
            self.assertIn("独立的项目代号", p.stderr)
            self.assertNotIn(project.lower(), (p.stdout + p.stderr).lower())
            self.assertFalse(self.out.exists())
        # 不打包时，旧交接仍保留原有的冲突隔离行为。
        r = pipeline.run("heldAccount", source, self.out, "import", csv_input=True, collect_only=True)
        self.assertNotIn("archive", r)

    def test_project_rejects_discarded_ids_in_both_json_formats(self):
        legacy = json.loads((ROOT / "fixtures/two-platforms.json").read_text())
        for source in legacy["sources"]:
            source["kind"] = "authorized_export" if source["role"] == "owned" else "public_observation"
        legacy["sources"][0]["records"][0].update(content_id="hiddenContent", value=-1)
        public = json.loads(PUBLIC.read_text())
        page = public["sources"][0]["pages"][0]
        page.update(id="hiddenPage", state="invalid")
        page["entries"][1].update(id="hiddenEntry", post_id="hiddenPost")
        path = self.out.parent / "input.local.json"
        for payload, flags, projects in (
            (legacy, ("--import-file", path, "--collect-only"), ("hiddenContent",)),
            (public, ("--public-import", path), ("hiddenPage", "hiddenEntry", "hiddenPost")),
        ):
            path.write_text(json.dumps(payload))
            for project in projects:
                p = self.cli("--authorized", *flags, project=project)
                self.assertEqual(p.returncode, 2)
                self.assertIn("独立的项目代号", p.stderr)
                self.assertFalse(self.out.exists())

    def test_duplicate_json_key_cannot_hide_identifier(self):
        source = self.out.parent / "duplicate.local.json"
        source.write_text(PUBLIC.read_text().replace('"account":', '"account":"demo","account":', 1))
        p = self.cli("--authorized", "--public-import", source)
        self.assertEqual(p.returncode, 2)
        self.assertIn("重名字段", p.stderr)
        self.assertFalse(self.out.exists())

    def test_detects_post_verification_edits_and_symlinks(self):
        r = self.collect(export=False)
        folder = Path(r["directory"])
        snapshot = pipeline.read_artifact(folder, r["snapshot"], r["project"], r["revision"], "01-snapshot")
        transfer = folder / "02-transfer.md"
        saved = self.out / "saved"
        transfer.rename(saved)
        transfer.symlink_to(saved)
        with self.assertRaises(ValueError):
            handoff_zip.publish(folder, snapshot, r["snapshot"], r["transfer"])
        transfer.unlink()
        transfer.write_bytes(saved.read_bytes() + b"private-marker")
        with self.assertRaises(ValueError):
            handoff_zip.publish(folder, snapshot, r["snapshot"], r["transfer"])
        self.assertFalse(list(folder.parent.glob("*.zip")))

    def test_privacy_marker_alone_is_not_sufficient(self):
        for field in ({"account": "raw"}, {"account_url": None}, {"references": ["raw"]}):
            snapshot = {"mode": "import", "privacy": "project_aliases_v1", "records": [field]}
            with self.assertRaises(ValueError):
                handoff_zip.publish(self.out, snapshot, {}, {})
