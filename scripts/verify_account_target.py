"""Synthetic same-project acceptance of target selection and same-source evidence."""
from __future__ import annotations

import json
import re
from pathlib import Path

from verify_six_platform_loop import ROOT, check, command, read

PROJECT = "accept-v010-account-target"
START, END, OBSERVED = ("2026-12-15T00:00:00Z", "2026-12-16T00:00:00Z", "2026-12-16T01:00:00Z")
LATER = "2026-12-16T02:00:00Z"
OLD, OLD_END = ("2026-12-14T00:00:00Z", "2026-12-15T00:00:00Z")
METRIC = "follows_per_1000_unique_viewers"


def account_observation(viewers, follows, start=START, end=END):
    return {"scope": "account", "observed": OBSERVED, "start": start, "end": end,
            "cohort": "organic", "metrics": {"owner_unique_viewers_period": viewers,
                                              "owner_new_follows_period": follows}}


def source(label, entries):
    return {"platform": "douyin", "account": f"synthetic-account-{label}",
            "source_id": f"synthetic-source-{label}", "route": "official_authorized",
            "account_url": f"https://www.douyin.com/user/synthetic-account-{label}",
            "pages": [{"id": f"synthetic-page-{label}", "state": "ok", "entries": entries}]}


def build(follows):
    like = {"scope": "post", "id": "synthetic-like-post", "observed": OBSERVED,
            "start": START, "end": END, "cohort": "organic", "format": "video",
            "link": "https://www.douyin.com/video/synthetic-like-post",
            "metrics": {"owner_views_period": 200, "owner_likes_period": 10}}
    return {"schema": 1, "sources": [
        source("storefront", [account_observation(300, 12)]),
        source("main", [account_observation(400, follows), account_observation(400, 30, OLD, OLD_END), like]),
    ]}


def targeted_scenarios(ops, output):
    work = output / "account-target"
    work.mkdir(parents=True)
    collection = work / "collection"
    results = []
    main_alias = None
    for variant, follows in (("complete", 8), ("missing", {"missing": "not_reported"}), ("zero", 0),
                             ("later-partial", 8), ("split-evidence", 8), ("ambiguous", 8)):
        fixture = work / (variant + ".local.json")
        raw = build(follows)
        if variant in {"later-partial", "split-evidence", "ambiguous"}:
            supplemental = {**account_observation(400, 12), "observed": LATER}
            if variant != "ambiguous":
                del supplemental["metrics"]["owner_new_follows_period"]
            if variant == "split-evidence":
                del raw["sources"][1]["pages"][0]["entries"][0]["metrics"]["owner_unique_viewers_period"]
            extra = source("supplement", [supplemental])
            extra.update({key: raw["sources"][1][key] for key in ("account", "account_url")})
            raw["sources"].append(extra)
        fixture.write_text(json.dumps(raw), encoding="utf-8")
        packet = command(ROOT, "feedback.pipeline", "--project", PROJECT, "--public-import", fixture,
                         "--authorized", "--collect-only", "--out", collection)
        revision, incoming = packet["revision"], Path(packet["directory"])
        snapshot, sr = read(incoming, "01-snapshot", PROJECT, revision)
        transfer, tr = read(incoming, "02-transfer", PROJECT, revision)
        check(transfer["snapshot"] == sr == packet["snapshot"] and tr == packet["transfer"],
              "目标项目的快照与传输回执不匹配")
        check(snapshot["privacy"] == "project_aliases_v1" and not snapshot["isolated"]
              and not snapshot["public_batch"]["network_called"], "未走离线脱敏导入")
        rows = snapshot["records"]
        historical = {r["account"] for r in rows if r["start"] == OLD}
        check(len(historical) == 1, "无法从合成旧窗定位唯一主号代号")
        account = historical.pop()
        check(account.startswith("acct-") and main_alias in (None, account),
              "同项目跨修订代号不稳定")
        main_alias = account
        check({r["role"] for r in rows} == {"owned"} and len({r["account"] for r in rows}) == 2,
              "目标复测必须包含两个同项目自营账号")
        original = [r for r in rows if r["account"] == account and r["start"] == START
                    and r["definition"] == "new_follows_window" and r["observed"] == OBSERVED]
        check(len(original) == 1 and original[0]["value"] == (None if variant == "missing" else follows),
              "采集阶段错误混淆了目标实值和缺失")
        if variant in {"later-partial", "split-evidence", "ambiguous"}:
            viewers = [r for r in rows if r["account"] == account and r["start"] == START
                       and r["definition"] == "unique_viewers_window"]
            expected_times = {LATER} if variant == "split-evidence" else {OBSERVED, LATER}
            check(len(viewers) == len(expected_times) and {r["observed"] for r in viewers} == expected_times
                  and len({r["provenance"]["source"] for r in viewers}) == len(viewers),
                  "补采未保留独立来源及观察时点")
        expected_growth = {"zero": 0, "later-partial": 20}.get(variant)
        goals = (("organic", 20), ("paid", None), ("unscoped", None)) if variant == "complete" else (
            ("organic", expected_growth),)
        for cohort, expected in goals:
            opts = () if cohort == "unscoped" else ("--target-platform", "douyin", "--target-account", account,
                    "--target-start", START, "--target-end", END, "--target-cohort", cohort)
            r = command(ops, "app.hub.feedback_ingest", "--transfer", incoming / tr["file"],
                        "--out", work / "ops" / (variant + "-" + cohort), *opts)
            dst = Path(r["directory"])
            analysis, ar = read(dst, "analysis", PROJECT, revision)
            feedback, fr = read(dst, "feedback", PROJECT, revision)
            check(analysis["snapshot"] == sr and feedback["analysis"] == ar == r["analysis"]
                  and fr == r["feedback"], "分析反馈未绑定目标快照")
            baselines = analysis["baselines"]
            check(any(b["metric"] == METRIC and b["account"] != account and b["value"] == 40 for b in baselines)
                  and any(b["metric"] == METRIC and b["account"] == account and b["start"] == OLD
                          and b["value"] == 75 for b in baselines)
                  and any(b["metric"] != METRIC and b["account"] == account for b in baselines),
                  "反例数据不足以证明拒绝店铺、旧窗或点赞回退")
            if expected is None:
                check(r["status"] == "awaiting_evidence" and r["brief"] is None and r["draft"] is None
                      and len(list(dst.glob("*.md"))) == 2, "缺目标证据时错误生成 Brief 或草稿")
                reason = {"ambiguous": "ambiguous_baseline", "split-evidence": "missing_baseline"}.get(variant)
                if reason:
                    check(feedback["hold_reason"] == reason, "多候选或不允许拼接的读数未正确拦截")
            else:
                brief, br = read(dst, "creative-brief", PROJECT, revision)
                draft, dr = read(dst, "creative-draft", PROJECT, revision)
                b = brief["baseline"]
                check(r["status"] == "brief_ready_for_review" and len(list(dst.glob("*.md"))) == 4
                      and brief["feedback"] == fr and draft["brief"] == br == r["brief"] and dr == r["draft"]
                      and draft["publish"] is False, "待审草稿链或发布闸门失效")
                check((b["platform"], b["account"], b["start"], b["end"], b["cohort"], b["metric"], b["value"])
                      == ("douyin", account, START, END, cohort, METRIC, expected), "Brief 使用了错误的增长基线")
                evidence = {x["evidence"]: x for x in rows}
                chosen = [evidence[e] for e in b["evidence"]]
                check({x["definition"] for x in chosen} == {"new_follows_window", "unique_viewers_window"}
                      and all((x["platform"], x["account"], x["start"], x["end"], x["cohort"], x["role"])
                              == ("douyin", account, START, END, cohort, "owned") for x in chosen)
                      and len({(x["provenance"]["source"], x["observed"]) for x in chosen}) == 1
                      and all(x["observed"] == OBSERVED for x in chosen),
                      "涨粉分子和分母未绑定目标证据")
            docs = list(incoming.glob("*.md")) + list(dst.glob("*.md"))
            check(len(list(incoming.glob("*.md"))) == 2, "采集仓不应生成分析或草稿")
            bodies = "\n".join(p.read_text(encoding="utf-8") for p in docs)
            tokens = set(re.findall(r"[A-Za-z0-9_-]+", bodies))
            raw_ids = {s[k] for s in raw["sources"] for k in ("account", "source_id")}
            raw_ids.update(p["id"] for s in raw["sources"] for p in s["pages"])
            raw_ids.add("synthetic-like-post")
            check("https://" not in bodies and not (raw_ids & tokens), "目标项目泄露原链接或标识")
            results.append({"variant": variant, "selector": cohort, "status": r["status"],
                            "baseline": expected, "records": len(rows), "markdown": len(docs)})
    return results
