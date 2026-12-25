import copy
import json
import tempfile
import unittest
from pathlib import Path

from feedback import pipeline as p

FIXTURE=Path(__file__).resolve().parents[1]/"fixtures/two-platforms.json"


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.input=json.loads(FIXTURE.read_bytes())

    def run_all(self, mode="sample"):
        f=self.root/"private.local.json"
        f.write_text(json.dumps(self.input))
        return p.run("test", f, self.root/"out", mode)

    def read(self, result, field, name):
        return p.read_artifact(Path(result["directory"]), result[field], "test", result["revision"],name)

    def test_end_to_end_includes_both_roles_on_both_platforms(self):
        r=self.run_all()
        self.assertEqual(r["status"],"plan_ready_for_review")
        s=self.read(r,"snapshot","01-snapshot")
        self.assertEqual({(row["platform"],row["role"]) for row in s["records"]},
                         {(x,y) for x in ("douyin","tiktok") for y in ("owned","benchmark")})
        a=self.read(r,"analysis","02-analysis")
        plan=self.read(r,"plan","03-plan")
        self.assertEqual(a["snapshot"],r["snapshot"])
        self.assertEqual(plan["analysis"],r["analysis"])
        self.assertEqual([x["value"] for x in a["ratios"] if x["metric"].startswith("follows") and x["role"]=="owned"], [10,15])
        evidence={x["evidence"] for x in s["records"]}
        self.assertTrue(all(set(x["evidence"])<=evidence for x in plan["actions"]))

    def test_duplicate_and_idle_rerun(self):
        self.input["sources"][0]["records"].append(copy.deepcopy(self.input["sources"][0]["records"][0]))
        r=self.run_all()
        self.assertEqual(self.read(r,"snapshot","01-snapshot")["dedup_ignored"],1)
        self.assertEqual(r,self.run_all())
        self.input["sources"][0]["records"][-1]["value"]=1010
        changed=self.run_all()
        self.assertNotEqual(changed["revision"],r["revision"])
        self.assertEqual(changed["status"],"awaiting_evidence")
        self.assertTrue(Path(r["directory"]).is_dir())

    def test_owned_window_keeps_later_partial_observation_in_legacy_analysis(self):
        source = self.input["sources"][0]
        duplicate_at_new_time = {**source["records"][0], "observed": "2026-12-12T04:00:00Z"}
        source["records"].append(duplicate_at_new_time)
        r = self.run_all()
        snapshot = self.read(r, "snapshot", "01-snapshot")
        viewers = [x for x in snapshot["records"] if x["platform"] == "douyin" and x["role"] == "owned"
                   and x["definition"] == "unique_viewers_window"]
        self.assertEqual({x["observed"] for x in viewers}, {"2026-12-12T03:00:00Z", "2026-12-12T04:00:00Z"})
        self.assertEqual(len({x["evidence"] for x in viewers}), 2)
        self.assertEqual(snapshot["dedup_ignored"], 0)
        ratio = self.read(r, "analysis", "02-analysis")
        self.assertEqual([(x["observed"], x["value"]) for x in ratio["ratios"]
                          if x["metric"].startswith("follows") and x["role"] == "owned" and x["platform"] == "douyin"],
                         [("2026-12-12T03:00:00Z", 10), ("2026-12-12T04:00:00Z", None)])
        self.assertEqual(r["status"], "plan_ready_for_review")
        source["records"].append({**source["records"][1], "observed": duplicate_at_new_time["observed"], "value": 30})
        r = self.run_all()
        self.assertEqual(r["status"], "awaiting_evidence")
        self.assertEqual(self.read(r, "plan", "03-plan")["actions"], [])

    def test_missing_and_zero_are_different(self):
        self.input["sources"][0]["records"][0]["value"]=0
        a=self.read(self.run_all(),"analysis","02-analysis")
        x=next(x for x in a["ratios"] if x["role"]=="owned" and x["platform"]=="douyin" and x["metric"].startswith("follows"))
        self.assertIsNone(x["value"])
        self.assertEqual(x["denominator"],0)

    def test_out_of_scope_source_isolated_and_no_plan_actions(self):
        self.input["sources"][1]["records"][-1].update(value=20,missing=None)
        r=self.run_all()
        self.assertEqual(r["status"],"awaiting_evidence")
        self.assertEqual(len(self.read(r,"snapshot","01-snapshot")["isolated"]),1)
        self.assertEqual(self.read(r,"plan","03-plan")["actions"],[])

    def test_only_allowed_import_roles_and_sources(self):
        for source in self.input["sources"]:
            source["kind"]="authorized_export" if source["role"]=="owned" else "public_observation"
        self.assertEqual(self.run_all("import")["status"],"plan_ready_for_review")
        self.input["sources"][0]["kind"]="fixture"
        self.assertEqual(self.run_all("import")["status"],"awaiting_evidence")

    def test_tamper_and_other_project_block_readback(self):
        r=self.run_all()
        d=Path(r["directory"])
        with self.assertRaises(ValueError):
            p.read_artifact(d,r["snapshot"],"other",r["revision"],"01-snapshot")
        (d/"01-snapshot.md").write_text("changed")
        with self.assertRaises(ValueError):
            self.run_all()

    def test_unsafe_project_id_rejected(self):
        with self.assertRaises(ValueError):
            p.run("../outside",FIXTURE,self.root,"sample")


if __name__ == "__main__":
    unittest.main()
