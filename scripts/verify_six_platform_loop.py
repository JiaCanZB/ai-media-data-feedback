"""Offline acceptance from the real collector and the Ops consumer."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

PLATFORMS = {"douyin", "kuaishou", "xiaohongshu", "x", "facebook", "tiktok"}
ROOT = Path(__file__).resolve().parents[1]
ENV = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1", "OPS_TOOL": "mock",
       "OPS_FALLBACK_TOOL": "mock"}
FENCE = chr(96) * 3


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def command(repo, module, *args):
    out = subprocess.check_output([sys.executable, "-m", module, *map(str, args)], cwd=repo, env=ENV)
    return json.loads(out)


def read(directory, name, project, revision):
    file = directory / (name + ".md")
    raw = file.read_bytes()
    block = raw.decode().split("\n" + FENCE + "json\n", 1)[1].rsplit("\n" + FENCE + "\n", 1)[0]
    envelope = json.loads(block)
    check((envelope["kind"], envelope["project"], envelope["revision"]) == (name, project, revision),
          "跨项目、跨修订或数据区未绑定")
    return envelope["data"], {"file": file.name, "sha256": hashlib.sha256(raw).hexdigest()}


def scenario(ops, output, mode, private_import=False):
    project = "accept-v008-" + mode + ("-private" if private_import else "")
    delivery_mode = "import" if private_import else "sample"
    fixture = ROOT / "fixtures" / f"six-{mode}.json"
    choice = ("--public-import", fixture, "--authorized") if private_import else ("--public-sample", mode)
    args = ("--project", project, *choice, "--collect-only", "--out", output / "collection")
    c = command(ROOT, "feedback.pipeline", *args)
    check(c == command(ROOT, "feedback.pipeline", *args), "相同输入重跑不应增加记录或修订")
    revision, src = c["revision"], Path(c["directory"])
    s, sr = read(src, "01-snapshot", project, revision)
    t, tr = read(src, "02-transfer", project, revision)
    check(c["mode"] == s["mode"] == t["mode"] == delivery_mode and t["status"] == "ready_for_ops"
          and t["snapshot"] == sr == c["snapshot"] and tr == c["transfer"], "交接文件核验失败")
    check({x["platform"] for x in s["records"]} == PLATFORMS and not s["isolated"]
          and not s["public_batch"]["network_called"], "六平台覆盖不完整或有隔离")
    media = [r for r in s["records"] if r["definition"] == "x_media_views_snapshot"]
    check(len(media) == 1 and media[0]["value"] == 42 and len(media[0]["references"]) == 2
          and all(x.startswith("post-") for x in media[0]["references"]),
          "同一 X 媒体重复计数")
    check(any(x["value"] == 0 for x in s["records"]) and
          any(x["value"] is None and x["missing"] == "rounded_only" for x in s["records"]),
          "真实零与缺失或舍入数未区分")
    r = command(ops, "app.hub.feedback_ingest", "--transfer", src / tr["file"], "--out", output / "ops")
    check((r["project"],r["revision"],r["mode"]) == (project,revision,delivery_mode), "中枢接收上下文有误")
    dst = Path(r["directory"])
    a, ar = read(dst, "analysis", project, revision)
    f, fr = read(dst, "feedback", project, revision)
    check(a["snapshot"] == sr and f["analysis"] == ar == r["analysis"] and r["feedback"] == fr,
          "中枢分析/反馈不能追溯")
    if mode == "mixed":
        b, br = read(dst, "creative-brief", project, revision)
        draft, dr = read(dst, "creative-draft", project, revision)
        ids = {x["evidence"]: x for x in s["records"]}
        check(b["feedback"] == fr and draft["brief"] == br == r["brief"] and dr == r["draft"]
              and not draft["publish"] and b["baseline"]["value"] == 10
              and all(ids[k]["role"]=="owned" for k in b["baseline"]["evidence"]),
              "草稿无正确基线证据或错误放行")
        check(r["status"] == "brief_ready_for_review" and len(list(dst.glob("*.md"))) == 4,
              "有证据的项目未到待审")
    else:
        check(r["status"] == "awaiting_evidence" and r["brief"] is None and r["draft"] is None
              and len(list(dst.glob("*.md"))) == 2 and not a["baselines"],
              "纯对标项目不能有创作基线或出稿")
    check(len(list(src.glob("*.md"))) == 2, "采集仓不应产分析或草稿")
    if private_import:
        files = sorted(src.glob("*.md")) + sorted(dst.glob("*.md"))
        text = "\n".join(p.read_text() for p in files)
        raw_sources = json.loads(fixture.read_text())["sources"]
        raw_ids = {s[k] for s in raw_sources for k in ("account", "source_id")}
        raw_ids.update({"sample-post", "post-a", "post-b"})
        tokens = set(re.findall(r"[A-Za-z0-9_-]+", text))
        check("https://" not in text and not (raw_ids & tokens)
              and s["privacy"] == "project_aliases_v1"
              and all(x["account"].startswith("acct-") for x in s["records"]), "实际导入路径泄露原标识或链接")
        snap = src / sr["file"]
        before = snap.read_bytes()
        try:
            snap.write_bytes(before + b"\nchanged\n")
            subprocess.run([sys.executable, "-m", "app.hub.feedback_ingest", "--transfer",
                            str(src / tr["file"]), "--out", str(output / "tamper")], cwd=ops,
                           env=ENV, check=True, capture_output=True)
        except subprocess.CalledProcessError:
            pass
        else:
            raise ValueError("篡改快照未被拒收")
        finally:
            snap.write_bytes(before)
    return {"project": project, "private_import": private_import, "revision": revision, "status": r["status"], "mode": mode, "input": c,
            "output": r, "records": len(s["records"]),
            "missing": {p: dict(Counter(x["missing"] for x in s["records"]
                                       if x["platform"]==p and x["value"] is None))
                        for p in sorted(PLATFORMS)}}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ops", required=True, type=Path, help="已验证的 ai-media-ops 检出")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--six-only", action="store_true", help="仅跑既有六平台场景")
    args=parser.parse_args()
    output=args.out.resolve()
    check(not output.exists() or not any(output.iterdir()), "请使用空验收目录")
    result = [scenario(args.ops.resolve(), output, mode, private_import)
              for private_import in (False, True) for mode in ("mixed", "benchmark")]
    from verify_account_target import targeted_scenarios
    targeted = [] if args.six_only else targeted_scenarios(args.ops.resolve(), output)
    print(json.dumps({"status":"passed_offline","live_verified":False,"projects":result,
                      "targeted":targeted},ensure_ascii=False))


if __name__=="__main__":
    main()
