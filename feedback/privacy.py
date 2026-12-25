"""Project-local pseudonyms for imported handoff records."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import stat
import tempfile

KEY_NAME = ".handoff-alias.key"


def local_key(output):
    """Keep the key out of both the project directory and its two handoff files."""
    output.mkdir(parents=True, exist_ok=True)
    target = output / KEY_NAME
    if not target.exists():
        with tempfile.NamedTemporaryFile(dir=output, prefix=KEY_NAME + ".", delete=False) as new:
            name = new.name
            try:
                new.write(os.urandom(32))
                new.flush()
                try:
                    os.link(name, target)
                except FileExistsError:
                    pass
            finally:
                os.unlink(name)
    with os.fdopen(os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.getuid():
            raise ValueError("invalid private alias key permissions")
        key = f.read(33)
    if len(key) != 32:
        raise ValueError("invalid private alias key length")
    return key


def protect(snapshot, project, key):
    """Remove raw identifiers and URL fields before writing any artifact."""
    def alias(kind, *values):
        payload = json.dumps([project, kind, *values], ensure_ascii=True, separators=(",", ":")).encode()
        value = hmac.new(key, payload, hashlib.sha256).hexdigest()
        return value if kind in {"obs", "input"} else kind + "-" + value[:40]

    def swap(item, field, kind, *scope):
        if item.get(field) is not None:
            item[field] = alias(kind, *scope, item[field])

    for record in snapshot["records"]:
        platform = record["platform"]
        swap(record, "account", "acct", platform)
        detail = record.get("public_detail")
        swap(record, "content_id", "media" if detail and detail["scope"] == "media" else "post", platform)
        source = record["provenance"]["source"]
        swap(record["provenance"], "source", "src", platform)
        swap(record, "key", "obs")
        record["evidence"] = "metric-" + record["key"]
        if detail:
            detail.pop("account_url", None)
            detail.pop("content_url", None)
            swap(detail, "page", "page", platform, source)
            swap(detail, "reference_post_id", "post", platform)
        if "references" in record:
            record["references"] = sorted(alias("post", platform, value) for value in record["references"])

    for source in snapshot.get("public_batch", {}).get("sources", []):
        platform = source["platform"]
        swap(source, "account", "acct", platform)
        swap(source, "source_id", "src", platform)
        source.pop("account_url", None)
    pages = snapshot.get("public_batch", {}).get("pages", [])
    for item in [*pages, *snapshot["isolated"]]:
        if "source" in item:
            platform = item["platform"]
            swap(item, "page", "page", platform, item["source"])
            swap(item, "source", "src", platform)
        swap(item, "key", "obs")

    # Preserve a revision binding without emitting the raw source-file hash.
    swap(snapshot, "input_sha256", "input")
    snapshot["privacy"] = "project_aliases_v1"
    return snapshot
