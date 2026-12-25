"""离线 CSV 录入。不会做浏览器操作、网络采集或登录。"""
import csv
import io
import re

HEADER = ("route", "platform", "account", "source_id", "content_id", "observed", "start",
          "end", "cohort", "definition", "value", "missing")
ROUTES = {"official_authorized": ("owned", "authorized_export"),
          "manual_public": ("benchmark", "public_observation")}


def to_batch(raw, mode):
    """将已获得的读数转成批次；同一项目可同时验收两条路线。"""
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if tuple(next(reader, ())) != HEADER:
        raise ValueError("CSV 列名不符合模板")
    batches = {}
    for values in reader:
        if not values:
            continue
        if len(values) != len(HEADER) or values[0] not in ROUTES:
            raise ValueError("CSV 行格式或路线无效")
        row = dict(zip(HEADER, values))
        route, platform, account, source_id = (row[x] for x in HEADER[:4])
        role, kind = ROUTES[route]
        batch = batches.setdefault((route, platform, account, source_id), {
            "platform": platform, "account": account, "role": role, "source_id": source_id,
            "kind": "fixture" if mode == "sample" else kind, "capture_route": route, "records": [],
        })
        val = row["value"]
        if val and not re.fullmatch(r"[0-9]{1,16}", val):
            raise ValueError("计数必须为非负整数，不接收缩写读数")
        item = {k: row[k] for k in ("observed", "start", "end", "cohort", "definition")}
        item.update(value=int(val) if val else None, missing=row["missing"] or None)
        item["csv_line"] = reader.line_num
        if row["content_id"]:
            item["content_id"] = row["content_id"]
        batch["records"].append(item)
    return {"schema": 1, "sources": list(batches.values())}
