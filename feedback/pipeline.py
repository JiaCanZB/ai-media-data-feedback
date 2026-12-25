"""离线采集、存档、分析与方案生成。没有网络、凭据或发布路径。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from feedback import capture, handoff_zip, privacy, public_intake

VERSION = "0.0.10"
SCHEMA = 1
PLATFORMS = frozenset(public_intake.PLATFORMS)
DEFINITIONS = {
    "video_views_window": ("views", "次"),
    "video_likes_window": ("likes", "次"),
    "video_likes_snapshot": ("likes", "次"),
    "followers_snapshot": ("followers", "人"),
    "video_views_snapshot": ("views", "次"),
    "video_comments_snapshot": ("comments", "次"),
    "video_shares_snapshot": ("shares", "次"),
    "video_favorites_snapshot": ("favorites", "次"),
    "post_impressions_snapshot": ("impressions_non_unique", "次"),
    "post_reposts_snapshot": ("reposts", "次"),
    "post_quotes_snapshot": ("quotes", "次"),
    "post_reactions_snapshot": ("reactions", "次"),
    "x_media_views_snapshot": ("shared_media_views_not_additive", "次"),
    "unique_viewers_window": ("viewers", "人"),
    "new_follows_window": ("new_follows", "人"),
}
PUBLIC = {"video_views_window", "video_likes_window"} | {d for d in DEFINITIONS if d.endswith("_snapshot")}
MISSING = public_intake.REASONS
MAX = 2_000_000
FENCE = chr(96) * 3


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def small_read(path):
    with path.open("rb") as file:
        raw = file.read(MAX + 1)
    if len(raw) > MAX:
        raise ValueError("文件超过演示上限 2 MB")
    return raw


def ident(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value):
        raise ValueError("标识符格式无效")
    return value


def utc(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:Z|[+-]\d\d:\d\d)", value):
        raise ValueError("时间需含秒与明确时区")
    d = datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    return d.isoformat(timespec="seconds").replace("+00:00", "Z")


def fields(record, wanted, optional=()):
    required = set(wanted.split())
    if not isinstance(record, dict) or not required <= record.keys() <= required | set(optional):
        raise ValueError("只接受契约字段")


def artifact(root, name, project, rev, value, human):
    body = {"schema": SCHEMA, "project": project, "revision": rev, "kind": name, "data": value}
    data = (f"# {name} · {project}\n\n" + human + "\n\n" + FENCE + "json\n"
            + canonical(body) + "\n" + FENCE + "\n").encode("utf-8")
    path = root / (name + ".md")
    # 修订由内容确定，已有产物不得静默覆盖或吞掉损坏。
    if path.exists():
        if small_read(path) != data:
            raise ValueError("已有产物与预期摘要不符")
    else:
        with tempfile.NamedTemporaryFile(dir=root, delete=False) as f:
            tmp = Path(f.name)
            f.write(data)
        try:
            # 同目录原子发布且不覆盖已有文件。若有并发写，验证其内容相同。
            try:
                os.link(tmp, path)
            except FileExistsError:
                if small_read(path) != data:
                    raise ValueError("并发产物冲突")
        finally:
            tmp.unlink(missing_ok=True)
    return {"file": path.name, "sha256": digest(data)}


def read_artifact(root, ref, project, rev, kind):
    if ref["file"] != kind + ".md":
        raise ValueError("错误的产物引用")
    raw = small_read(root / ref["file"])
    if digest(raw) != ref["sha256"]:
        raise ValueError("产物摘要不匹配")
    text = raw.decode("utf-8")
    delimiter = "\n" + FENCE + "json\n"
    suffix = "\n" + FENCE + "\n"
    if text.count(delimiter) != 1 or not text.endswith(suffix):
        raise ValueError("Markdown 数据区无效")
    obj = json.loads(text.split(delimiter)[1][:-len(suffix)])
    if (obj["schema"], obj["project"], obj["revision"], obj["kind"]) != (SCHEMA, project, rev, kind):
        raise ValueError("项目或版本不匹配")
    return obj["data"]


def normalize(block, mode, *, csv_input=False, public_input=False):
    fields(block, "platform account role kind source_id records", ("capture_route",))
    platform, account, role, kind, source = (block[k] for k in
        ("platform", "account", "role", "kind", "source_id"))
    ident(account)
    ident(source)
    if platform not in PLATFORMS or role not in {"owned", "benchmark"}:
        raise ValueError("未知平台或账号角色")
    if kind != ("fixture" if mode == "sample" else
                "authorized_export" if role == "owned" else "public_observation"):
        raise ValueError("来源与账号权限不匹配")
    route = block.get("capture_route")
    routes = public_intake.ROUTES if public_input else capture.ROUTES
    if route is not None and (route not in routes or routes[route][0] != role):
        raise ValueError("采集路线和账号角色不匹配")
    if not isinstance(block["records"], list) or not block["records"]:
        raise ValueError("来源没有记录")
    result = []
    optional = ("content_id",) + (("csv_line",) if csv_input else ()) + (("public_detail",) if public_input else ())
    for index, row in enumerate(block["records"], 1):
        fields(row, "observed start end cohort definition value missing", optional)
        content = row.get("content_id")
        if content is not None:
            ident(content)
        observed, start, end = (utc(row[k]) for k in ("observed", "start", "end"))
        if not start < end <= observed:
            raise ValueError("窗口无效")
        cohort, definition, value, missing = (row[k] for k in ("cohort", "definition", "value", "missing"))
        if cohort not in {"organic", "paid", "public", "unknown"} or (role == "benchmark" and cohort != "public"):
            raise ValueError("样本分组或公开权限无效")
        if definition not in DEFINITIONS:
            raise ValueError("未定义指标")
        if role == "benchmark" and definition not in PUBLIC and (value is not None or missing != "not_public"):
            raise ValueError("对标不能导入内部指标")
        if ((value is None and missing not in MISSING) or
            (value is not None and (type(value) is not int or not 0 <= value <= 10**15 or missing is not None))):
            raise ValueError("计数和缺失原因无效")
        metric, unit = DEFINITIONS[definition]
        record = {"platform": platform, "account": account, "role": role,
                  "kind": kind, "observed": observed, "start": start, "end": end,
                  "cohort": cohort, "definition": definition, "metric": metric, "unit": unit,
                  "value": value, "missing": missing, "provenance": {"source": source, "row": index}}
        key = [platform, account, role, cohort, start, end, definition]
        if route is not None:
            record["provenance"]["capture_route"] = route
        if csv_input:
            record["provenance"]["csv_line"] = row["csv_line"]
        if content is not None:
            record["content_id"] = content
            key.append(content)
        if definition.endswith("_snapshot"):
            key.append(observed)
        elif role == "owned" and definition.endswith("_window"):
            # 窗口相同并不等于同一观测。保留同源同时点的完整比率证据，
            # 不能用稍后或另一来源的单项读数覆盖其分子或分母。
            key.extend([source, observed])
        if public_input:
            record["public_detail"] = row["public_detail"]
            if definition == "x_media_views_snapshot":
                # 媒体级互动可能同时出现在多个帖子，不得以帖子计数。
                key = [platform, "media", content, definition, observed]
            elif definition.endswith("_snapshot"):
                # 快照不是窗口增量，同一时点换个窗口标签不应重计。
                key = [platform, account, role, cohort, content, definition, observed]
        record["key"] = digest(canonical(key).encode())
        result.append(record)
    return result


def collect(raw, mode, *, csv_input=False, public_input=False, export_project=None):
    if csv_input and public_input:
        raise ValueError("一次只接一种输入格式")
    if csv_input:
        inp = capture.to_batch(raw, mode)
    else:
        hook = handoff_zip.unique_object if export_project is not None else None
        inp = json.loads(raw, object_pairs_hook=hook)
    if export_project is not None:
        # 检查所有来源，包括随后被隔离、去重或判为无效的记录。
        handoff_zip.check_project(export_project, inp)
    if public_input:
        blocks, holds, details = public_intake.parse(inp, mode, utc)
    else:
        fields(inp, "schema sources")
        if inp["schema"] != SCHEMA or not isinstance(inp["sources"], list) or not 1 <= len(inp["sources"]) <= 100:
            raise ValueError("输入 schema 或来源数量无效")
        blocks, holds, details = inp["sources"], [], None
    choices = {}
    for index, block in enumerate(blocks, 1):
        try:
            rows = normalize(block, mode, csv_input=csv_input, public_input=public_input)
            for row in rows:
                choices.setdefault(row["key"], []).append(row)
        except (ValueError, TypeError, OverflowError):
            # 不回显原单位、URL 或数据中的其他任意字符串。
            holds.append({"source_number": index, "reason": "invalid_schema_or_scope"})
    selected = []
    for key, rows in sorted(choices.items()):
        def stable_value(row):
            return row["value"], row["missing"]
        if len({stable_value(row) for row in rows}) != 1:
            holds.append({"key": key, "reason": "conflicting_observations"})
            continue
        chosen = sorted(rows, key=lambda r: (r["observed"], canonical(r)))[-1]
        record = {**chosen, "evidence": "metric-" + key}
        if public_input and len(rows) > 1:
            record["duplicate_count"] = len(rows) - 1
            if chosen["definition"] == "x_media_views_snapshot":
                record["references"] = sorted({r["public_detail"]["reference_post_id"] for r in rows
                                               if r["public_detail"]["reference_post_id"]})
        selected.append(record)
    output = {"mode": mode, "records": selected, "isolated": holds,
              "input_sha256": digest(raw), "dedup_ignored": sum(map(len, choices.values())) - len(selected)
              - sum(len(choices[h["key"]]) for h in holds if "key" in h)}
    if details is not None:
        output["public_batch"] = details
    return output


def analyses(snapshot, parent):
    groups = {}
    for row in snapshot["records"]:
        key = tuple(row[k] for k in ("platform", "account", "role", "cohort", "start", "end"))
        basis = (row.get("content_id", ""), row["kind"], row["provenance"]["source"], row["observed"])
        groups.setdefault((*key, *basis), {})[row["definition"]] = row
    rows = []
    for (platform, account, role, cohort, start, end, content, _, source, observed), data in sorted(groups.items()):
        for numerator, denominator, label in [
            ("new_follows_window", "unique_viewers_window", "follows_per_1000_unique_viewers"),
            ("video_likes_window", "video_views_window", "likes_per_1000_views"),
        ]:
            if numerator not in data and denominator not in data:
                continue
            a, b = data.get(numerator), data.get(denominator)
            valid = a and b and a["value"] is not None and b["value"] not in (None, 0)
            val = round(a["value"] * 1000 / b["value"], 4) if valid else None
            rows.append({"platform": platform, "account": account, "role": role, "cohort": cohort,
                         "start": start, "end": end, "content_id": content or None, "metric": label, "value": val,
                         "source": source, "observed": observed,
                         "numerator": a["value"] if a else None, "denominator": b["value"] if b else None,
                         "why_missing": None if valid else "分母为零、缺指标、观测时间或来源口径不同",
                         "evidence": [v["evidence"] for v in (a, b) if v]})
    return {"snapshot": parent, "ratios": rows,
            "coverage": {"rows": len(snapshot["records"]), "missing": sum(r["value"] is None for r in snapshot["records"]),
                         "isolated": snapshot["isolated"]}}


def make_plan(analysis, parent, quality):
    def scope(row):
        return tuple(row[k] for k in ("platform", "account", "cohort", "start", "end", "content_id", "metric"))

    eligible = [r for r in analysis["ratios"] if r["role"] == "owned" and r["value"] is not None
                and r["cohort"] in {"organic", "paid"}]
    ambiguous = any(count > 1 for count in Counter(map(scope, eligible)).values())
    actions = []
    for row in eligible:
        actions.append({"priority": "P1", "platform": row["platform"], "account": row["account"],
                        "metric": row["metric"], "value": row["value"], "cohort": row["cohort"],
                        "start": row["start"], "end": row["end"], "content_id": row["content_id"],
                        "evidence": row["evidence"],
                        "owner": "账号运营负责人", "action": "下个等长同口径窗口只调整开场一项，并复测本指标",
                        "stop": "口径不一致或缺分母则停止比较；单窗口不能归因"})
    held = bool(analysis["coverage"]["isolated"]) or ambiguous or not actions
    return {"analysis": parent, "status": "awaiting_evidence" if held else "plan_ready_for_review",
            "mode": quality, "actions": [] if held else actions,
            "followup": "在授权范围内补齐有效来源、分母或冲突证据，再重跑" if held else "方案可存档；外部操作另需授权，本入口不会执行",
            "limits": "自营与对标分开；不跨平台合算，不以公开互动推断关注或成交。不发布。"}


def render_snapshot(items):
    lines = ["| 平台 | 账号 | 作品 | 角色 | 窗口 UTC [开始, 结束) | 定义 | 数值 | 缺失原因 | 来源路线 / 编号 |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in items["records"]:
        value = "缺失" if r["value"] is None else f'{r["value"]} {r["unit"]}'
        provenance = r["provenance"]
        source = f'{provenance.get("capture_route", r["kind"])} / {provenance["source"]}'
        if "csv_line" in provenance:
            source += f' / CSV 第 {provenance["csv_line"]} 行'
        lines.append(f'| {r["platform"]} | {r["account"]} | {r.get("content_id", "—")} | {r["role"]} | {r["start"]}–{r["end"]} | '
                     f'{r["definition"]} | {value} | {r["missing"] or "—"} | '
                     f'{source} |')
    if "public_batch" in items:
        values = items["public_batch"]
        lines += ["", "## 六平台覆盖与失败登记", "",
                  "| 平台 | 来源个数 | 留存读数 | 缺失读数 |",
                  "|---|---:|---:|---:|"]
        for platform in public_intake.PLATFORMS:
            records = [r for r in items["records"] if r["platform"] == platform]
            sources = sum(v["platform"] == platform for v in values["sources"])
            lines.append(f"| {platform} | {sources} | {len(records)} | {sum(r['value'] is None for r in records)} |")
        lines += ["", f'隔离问题：{len(items["isolated"])}。以下页状态由输入提供；程序未访问网络。']
        for pg in values["pages"]:
            if pg["state"] != "ok":
                lines.append(f'- {pg["platform"]} / {pg["source"]} / {pg["page"]}：{pg["state"]}（输入重试提示：{pg["retry_after_seconds"]}）')
        detail_note = ("导入交接不保留原链接；账号、作品、来源和页均用项目代号。"
                       if items.get("privacy") else "机器区含合成示例作品链接。")
        lines += ["", detail_note + "另存发布时点、格式、来源字段和条目编号。"
                  "公开互动不是成交或转粉；共享媒体播放不是可相加的帖子播放。"]
    return "\n".join(lines)


def render_analysis(items):
    lines = ["| 平台 | 账号 | 角色 | 指标 | 来源 / 观察时点 UTC | 值/原因 |",
             "|---|---|---|---|---|---|"]
    for r in items["ratios"]:
        lines.append(f'| {r["platform"]} | {r["account"]} | {r["role"]} | {r["metric"]} | '
                     f'{r["source"]} / {r["observed"]} | {r["value"] if r["value"] is not None else r["why_missing"]} |')
    return "\n".join(lines)


def render_plan(plan):
    lines = [f'**{plan["status"]}**（{plan["mode"]}）', "", plan["followup"], "", plan["limits"]]
    for a in plan["actions"]:
        lines.append(f'- {a["priority"]} · {a["platform"]}/{a["account"]} · {a["metric"]} 基线 {a["value"]}；'
                     f'{a["owner"]}：{a["action"]}。{a["stop"]}。')
    return "\n".join(lines)


def preflight_summary(snapshot):
    """Return only bounded counts and numeric locators, never input identifiers."""
    records = snapshot["records"]
    holds = snapshot["isolated"]
    batch = snapshot.get("public_batch", {})
    sources = batch.get("sources", [])
    platforms = ({r["platform"] for r in records} | {s["platform"] for s in sources}
                 | {h["platform"] for h in holds if "platform" in h})
    coverage = {}
    for platform in sorted(platforms):
        counts = Counter(r["missing"] for r in records if r["platform"] == platform)
        coverage[platform] = {"retained": sum(counts.values()), "known": counts.pop(None, 0),
                              "missing": dict(sorted(counts.items())),
                              "isolated": sum(h.get("platform") == platform for h in holds)}
    known = sum(r["value"] is not None for r in records)
    status = ("blocked" if not records else "partial" if holds
              else "needs_evidence" if not known else "ready_to_collect")
    reasons = Counter(h["reason"] for h in holds)
    locators = [{k: h[k] for k in ("reason", "platform", "source_number", "page_number", "entry") if k in h}
                for h in holds[:25]]
    return {"status": status, "mode": snapshot["mode"], "retained": len(records), "known": known,
            "zero": sum(r["value"] == 0 for r in records), "missing": len(records) - known,
            "deduplicated": snapshot["dedup_ignored"], "platforms": coverage,
            "isolated_reasons": dict(sorted(reasons.items())), "issues": locators,
            "additional_issues": max(0, len(holds) - len(locators))}


def preflight(project, source, mode, *, csv_input=False, public_input=False):
    ident(project)
    snapshot = collect(small_read(source), mode, csv_input=csv_input, public_input=public_input)
    return preflight_summary(snapshot)


def run(project, source, output, mode, *, csv_input=False, collect_only=False, public_input=False,
        export_zip=False):
    if export_zip and (mode != "import" or not (collect_only or public_input)):
        raise ValueError("交接包只支持正式采集交接")
    ident(project)
    raw = small_read(source)
    snapshot = collect(raw, mode, csv_input=csv_input, public_input=public_input,
                       export_project=project if export_zip else None)
    if not snapshot["records"]:
        raise ValueError("没有可交接的记录")
    if mode != "sample":
        snapshot = privacy.protect(snapshot, project, privacy.local_key(output))
    rev = digest(canonical([VERSION, "capture-2", project, snapshot]).encode())
    root = output / project / rev
    root.mkdir(parents=True, exist_ok=True)
    ref = artifact(root, "01-snapshot", project, rev, snapshot, render_snapshot(snapshot))
    # L2 派发和 L3 分析的输入由落盘文件回读，不使用采集对象。
    persisted = read_artifact(root, ref, project, rev, "01-snapshot")
    if collect_only or public_input:
        handoff = {"status": "ready_for_ops", "snapshot": ref, "mode": mode,
                   "steps": ["collection.saved", "snapshot.read_verified", "L2.transfer.prepared"]}
        transfer = artifact(root, "02-transfer", project, rev, handoff,
                            "数据采集任务完成。此回执只证明快照可交接，不代表分析或发布。")
        if read_artifact(root, transfer, project, rev, "02-transfer") != handoff:
            raise ValueError("传输回执不匹配")
        result = {"project": project, "revision": rev, "directory": str(root), "transfer": transfer, **handoff}
        if export_zip:
            result["archive"] = handoff_zip.publish(root, persisted, ref, transfer)
        return result
    analysis = analyses(persisted, ref)
    analysis_ref = artifact(root, "02-analysis", project, rev, analysis, render_analysis(analysis))
    l2_receipt = read_artifact(root, analysis_ref, project, rev, "02-analysis")
    if l2_receipt["snapshot"] != ref:
        raise ValueError("分析回执的快照引用不匹配")
    plan = make_plan(l2_receipt, analysis_ref, persisted["mode"])
    plan_ref = artifact(root, "03-plan", project, rev, plan, render_plan(plan))
    final = read_artifact(root, plan_ref, project, rev, "03-plan")
    if final["analysis"] != analysis_ref:
        raise ValueError("方案的分析引用不匹配")
    receipt = {"status": final["status"], "mode": mode, "snapshot": ref, "analysis": analysis_ref,
               "plan": plan_ref, "steps": ["collection.saved", "L2.dispatch", "L3.snapshot.read_verified",
               "L3.analysis.saved", "L2.analysis.received_verified", "L1.plan.saved", "final.read_verified"]}
    verify = artifact(root, "04-receipt", project, rev, receipt, "\n".join("- " + s for s in receipt["steps"]))
    if read_artifact(root, verify, project, rev, "04-receipt") != receipt:
        raise ValueError("回执不匹配")
    return {"project": project, "revision": rev, "directory": str(root), **receipt}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"v{VERSION}")
    parser.add_argument("--project", required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--sample", action="store_true")
    group.add_argument("--import-file", type=Path)
    group.add_argument("--capture-csv", type=Path, help="两路采集的规范化录入表")
    group.add_argument("--capture-sample", action="store_true", help="合成双路样本，不调用平台")
    group.add_argument("--public-import", type=Path, help="已授权的六平台观测批次，本地只读")
    group.add_argument("--public-sample", choices=("mixed", "benchmark"), help="六平台合成项目")
    parser.add_argument("--authorized", action="store_true", help="确认输入有权使用且只有约定聚合指标")
    parser.add_argument("--out", type=Path, default=Path("output"))
    parser.add_argument("--collect-only", action="store_true", help="仅生成给 ai-media-ops 的快照和交接回执")
    parser.add_argument("--export-zip", action="store_true", help="只打包同一修订的两份脱敏交接 Markdown")
    parser.add_argument("--preflight", action="store_true", help="只输出脱敏预检概要，不生成密钥、文件或交接")
    args = parser.parse_args()
    if (args.import_file or args.capture_csv or args.public_import) and not args.authorized:
        parser.error("导入前须确认来源授权：--authorized")
    fixtures = Path(__file__).resolve().parent.parent / "fixtures"
    source = (fixtures / "two-platforms.json" if args.sample else
              fixtures / "two-route-capture.csv" if args.capture_sample else
              fixtures / f"six-{args.public_sample}.json" if args.public_sample else
              args.import_file or args.capture_csv or args.public_import)
    sample = bool(args.sample or args.capture_sample or args.public_sample)
    if args.export_zip and (args.preflight or sample or not (args.public_import or args.collect_only)):
        parser.error("--export-zip 仅支持正式授权交接，旧 CSV/JSON 须加 --collect-only；不可与样例或预检同时使用")
    mode = "sample" if sample else "import"
    opts = {"csv_input": bool(args.capture_sample or args.capture_csv),
            "public_input": bool(args.public_import or args.public_sample)}
    try:
        if args.preflight:
            r = preflight(args.project, source, mode, **opts)
        else:
            r = run(args.project, source, args.out, mode, collect_only=args.collect_only,
                    export_zip=args.export_zip, **opts)
    except handoff_zip.ExportError as exc:
        parser.exit(2, f"未导出交接包，{exc}。\n")
    except (ValueError, OSError, TypeError, KeyError, OverflowError, capture.csv.Error) as exc:
        if args.preflight:
            print(canonical({"status": "blocked", "mode": mode, "error": "input_unreadable_or_invalid"}))
            raise SystemExit(2) from None
        parser.exit(2, f"本项目未交付，文件或输入检查失败（{type(exc).__name__}）。\n")
    print(canonical(r))
    if args.preflight and r["status"] == "blocked":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
