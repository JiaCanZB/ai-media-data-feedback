import csv
import io
import tempfile
import unittest
from pathlib import Path
from feedback import pipeline as p

FIXTURE=Path(__file__).resolve().parents[1]/"fixtures/two-route-capture.csv"


class CaptureTests(unittest.TestCase):
    def test_two_routes_in_same_sample_and_raw_checksum(self):
        with tempfile.TemporaryDirectory() as t:
            r=p.run("both",FIXTURE,Path(t),"sample",csv_input=True)
            self.assertEqual(r["status"],"plan_ready_for_review")
            s=p.read_artifact(Path(r["directory"]),r["snapshot"],"both",r["revision"],"01-snapshot")
            self.assertEqual(s["input_sha256"],p.digest(FIXTURE.read_bytes()))
            self.assertEqual({x["provenance"]["capture_route"] for x in s["records"]},
                             {"official_authorized","manual_public"})
            self.assertEqual({x["kind"] for x in s["records"]},{"fixture"})
            self.assertTrue(any(x.get("content_id")=="demo-video-017" and x["value"]==18 for x in s["records"]))

    def test_actual_format_has_distinct_roles_and_refuses_rounded_value(self):
        raw=FIXTURE.read_bytes()
        actual=p.collect(raw,"import",csv_input=True)
        self.assertEqual({x["kind"] for x in actual["records"]},{"authorized_export","public_observation"})
        with self.assertRaises(ValueError):
            p.collect(raw.replace(b",2000,",b",1.2w,",1),"import",csv_input=True)

    def test_different_works_never_share_denominator(self):
        raw=FIXTURE.read_bytes()
        # Denominator assigned to a different work; account-level numerator has none.
        raw=raw.replace(b"douyin-owned-fixture,,",b"douyin-owned-fixture,other-work,",1)
        result=p.analyses(p.collect(raw,"sample",csv_input=True),{})
        follows=[x for x in result["ratios"] if x["platform"]=="douyin" and x["role"]=="owned" and
                 x["metric"]=="follows_per_1000_unique_viewers"]
        self.assertTrue(follows and all(x["value"] is None for x in follows))

    def test_csv_provenance_points_back_to_the_original_line(self):
        lines = FIXTURE.read_text(encoding="utf-8").splitlines()
        raw = "\r\n".join([lines[0], lines[5], "", lines[1], lines[2], lines[6]])
        snapshot = p.collect(raw.encode("utf-8-sig"), "sample", csv_input=True)
        source_lines = raw.splitlines()
        self.assertEqual(len(snapshot["records"]), 4)
        for record in snapshot["records"]:
            provenance = record["provenance"]
            line = provenance["csv_line"]
            row = next(csv.DictReader(io.StringIO(lines[0] + "\n" + source_lines[line - 1])))
            self.assertEqual(row["source_id"], provenance["source"])
            self.assertEqual(row["definition"], record["definition"])
            self.assertIn(f"CSV 第 {line} 行", p.render_snapshot(snapshot))
