import json
import tempfile
import unittest
from pathlib import Path
from feedback import pipeline as p

FIX=Path(__file__).resolve().parents[1]/"fixtures"


def fixture(name="mixed"):
    return json.loads((FIX/f"six-{name}.json").read_bytes())


def collect(data, mode="sample"):
    return p.collect(json.dumps(data,ensure_ascii=False).encode(), mode, public_input=True)


class SixPlatformsTests(unittest.TestCase):
    def test_full_six_with_public_owned_and_distinct_metrics(self):
        r=collect(fixture())
        self.assertEqual({s["platform"] for s in r["records"]},p.PLATFORMS)
        self.assertEqual({s["kind"] for s in r["records"]},{"fixture"})
        self.assertEqual({s["role"] for s in r["records"]},{"owned","benchmark"})
        self.assertFalse(r["isolated"])
        self.assertFalse(r["public_batch"]["network_called"])
        names={x["definition"] for x in r["records"]}
        self.assertTrue({"post_impressions_snapshot","post_reposts_snapshot",
                         "post_quotes_snapshot","post_reactions_snapshot"} <= names)
        self.assertTrue(any(x["value"]==0 for x in r["records"]))
        self.assertTrue(any(x["value"] is None and x["missing"]=="rounded_only" for x in r["records"]))

    def test_x_one_shared_media_with_two_posts_and_conflict(self):
        b=fixture()
        x=collect(b)
        [media]=[r for r in x["records"] if r["definition"]=="x_media_views_snapshot"]
        self.assertEqual((media["value"],media["references"],media["duplicate_count"]), (42,["post-a","post-b"],1))
        b["sources"][6]["pages"][1]["entries"][0]["metrics"]["media_view_count"]=43
        y=collect(b)
        self.assertFalse(any(r["definition"]=="x_media_views_snapshot" for r in y["records"]))
        self.assertTrue(any(r["reason"]=="conflicting_observations" for r in y["isolated"]))

    def test_partial_failure_and_backoff_metadata_no_network(self):
        b=fixture()
        b["sources"][0]["pages"].append({"id":"later","state":"rate_limited","entries":[],"retry_after_seconds":60})
        b["sources"][1]["pages"][0]["entries"][1]["link"]="https://www.kuaishou.com/video?id=unsupported"
        r=collect(b)
        self.assertEqual({s["platform"] for s in r["records"]},p.PLATFORMS)
        self.assertIn("rate_limited",{x["reason"] for x in r["isolated"]})
        self.assertIn("invalid_observation",{x["reason"] for x in r["isolated"]})
        self.assertEqual(r["public_batch"]["pages"][1]["retry_after_seconds"],60)
        self.assertTrue(all("?" not in str(x["public_detail"].get("content_url")) for x in r["records"]))

    def test_unsupported_private_metric_is_not_exported(self):
        b=fixture("benchmark")
        b["sources"][0]["pages"][0]["entries"][0]["metrics"]["owner_new_follows_period"]=999
        r=collect(b, "import")
        self.assertEqual({row["kind"] for row in r["records"]},{"public_observation"})
        self.assertIn("unsupported_fields",{x["reason"] for x in r["isolated"]})
        self.assertFalse(any(row["definition"]=="new_follows_window" for row in r["records"]))

    def test_readback_and_rerun_preserve_two_file_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=FIX/"six-mixed.json"
            args=("v008",f,Path(tmp),"sample")
            a=p.run(*args,public_input=True)
            self.assertEqual(a,p.run(*args,public_input=True))
            self.assertEqual(a["status"],"ready_for_ops")
            self.assertEqual({x.name for x in Path(a["directory"]).glob("*.md")},{"01-snapshot.md","02-transfer.md"})
