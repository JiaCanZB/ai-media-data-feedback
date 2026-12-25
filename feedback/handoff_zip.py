"""Publish only the two verified, pseudonymized Markdown files of one import."""
from __future__ import annotations

import hashlib
import io
import os
import re
import tempfile
import zipfile
from pathlib import Path


_ALIASES = {
    "account": "acct", "source": "src", "source_id": "src", "page": "page",
    "content_id": "(?:post|media)", "reference_post_id": "post",
}


class ExportError(ValueError):
    """Static diagnostics safe for CLI output."""


def _identifiers(item):
    if isinstance(item, list):
        for child in item:
            yield from _identifiers(child)
    elif isinstance(item, dict):
        for name, value in item.items():
            if name in {"account_url", "content_url"}:
                raise ExportError("交接包不能包含原始链接")
            if name == "references":
                for post in value:
                    yield "post", post
            elif name in _ALIASES and value is not None:
                yield _ALIASES[name], value
            elif isinstance(value, (list, dict)):
                yield from _identifiers(value)


def unique_object(pairs):
    # JSON 默认保留最后一个同名字段，可能把最初的账号或整组来源隐去。
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ExportError("导入 JSON 不能有重名字段")
    return obj


def check_project(project, batch):
    # 传输中的项目名是明文。此处检查三种原始输入，字段名和匿名快照不同。
    if re.search(r"[0-9]{11}", project):
        raise ExportError("请改用不含长数字的项目代号")
    identifier_fields = {"account", "source_id", "content_id", "id", "post_id"}
    normalized = project.casefold()
    pending = [batch]
    while pending:
        item = pending.pop()
        if isinstance(item, list):
            pending.extend(item)
        elif isinstance(item, dict):
            for name, value in item.items():
                if isinstance(value, (list, dict)):
                    pending.append(value)
                elif name in identifier_fields and value is not None:
                    if str(value).strip().casefold() == normalized:
                        raise ExportError("请使用独立的项目代号")


def publish(root: Path, snapshot: dict, snapshot_ref: dict, transfer_ref: dict) -> dict:
    """Called after pipeline read-back. Both refs come from this run, never from user input."""
    if snapshot.get("mode") != "import" or snapshot.get("privacy") != "project_aliases_v1":
        raise ExportError("仅导出已脱敏导入")
    for prefix, value in _identifiers(snapshot):
        if not re.fullmatch(prefix + r"-[0-9a-f]{40}", value):
            raise ExportError("标识未脱敏")
    archive = root.with_suffix(".handoff.zip")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as package:
        for name, ref in (("01-snapshot.md", snapshot_ref), ("02-transfer.md", transfer_ref)):
            path = root / name
            if path.is_symlink() or not path.is_file() or ref["file"] != name:
                raise ExportError("交接文件无效")
            with path.open("rb") as f:
                raw = f.read(2_000_001)
            if len(raw) > 2_000_000 or hashlib.sha256(raw).hexdigest() != ref["sha256"]:
                raise ExportError("回读后交接文件发生变化")
            # Fixed names and timestamps only. Never copy filesystem metadata or scan a directory.
            package.writestr(zipfile.ZipInfo(name), raw)
    data = buffer.getvalue()
    tmp = tempfile.NamedTemporaryFile(dir=archive.parent, delete=False)
    temp_path = Path(tmp.name)
    try:
        with tmp:
            tmp.write(data)
        try:
            os.link(temp_path, archive)
        except FileExistsError:
            pass  # A previous or concurrent run may have published the same bytes.
        if archive.is_symlink() or not archive.is_file() or archive.stat().st_mode & 0o077:
            raise ExportError("交接包路径或权限无效")
        with archive.open("rb") as f:
            if f.read(len(data) + 1) != data:
                raise ExportError("交接包内容不一致，未覆盖已有文件")
    finally:
        temp_path.unlink(missing_ok=True)
    return {"file": archive.name, "sha256": hashlib.sha256(data).hexdigest()}
