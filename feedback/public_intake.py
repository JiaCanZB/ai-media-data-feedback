"""Map evidence from six platforms, without fetching any network resource."""
from __future__ import annotations

import re
from urllib.parse import urlsplit

PLATFORMS = {
    "douyin": ("抖音", ("douyin.com", "iesdouyin.com")),
    "kuaishou": ("快手", ("kuaishou.com", "gifshow.com")),
    "xiaohongshu": ("小红书", ("xiaohongshu.com",)),
    "x": ("X", ("x.com", "twitter.com")),
    "facebook": ("Facebook", ("facebook.com", "fb.watch")),
    "tiktok": ("TikTok", ("tiktok.com",)),
}
ROUTES = {"manual_public": ("benchmark", "public_observation"),
          "official_public": ("benchmark", "public_observation"),
          "official_authorized": ("owned", "authorized_export")}
# 官方字段在本地平铺。手工路线仅填看得到的连续精确数字或缺失原因。
VISIBLE = {
    "visible_followers": ("account", "followers_snapshot"),
    "visible_plays": ("post", "video_views_snapshot"),
    "visible_impressions": ("post", "post_impressions_snapshot"),
    "visible_likes": ("post", "video_likes_snapshot"),
    "visible_comments": ("post", "video_comments_snapshot"),
    "visible_shares": ("post", "video_shares_snapshot"),
    "visible_favorites": ("post", "video_favorites_snapshot"),
    "visible_reposts": ("post", "post_reposts_snapshot"),
    "visible_quotes": ("post", "post_quotes_snapshot"),
    "visible_reactions": ("post", "post_reactions_snapshot"),
}
MANUAL_FIELDS = {
    "douyin": ("followers", "plays", "likes", "comments", "shares", "favorites"),
    "kuaishou": ("followers", "plays", "likes", "comments", "shares"),
    "xiaohongshu": ("followers", "likes", "comments", "shares", "favorites"),
    "x": ("followers", "impressions", "likes", "comments", "reposts", "quotes", "favorites"),
    "facebook": ("followers", "plays", "comments", "shares", "reactions"),
    "tiktok": ("followers", "plays", "likes", "comments", "shares", "favorites"),
}
OFFICIAL = {
    "douyin": {"play_count": "video_views_snapshot", "digg_count": "video_likes_snapshot",
               "comment_count": "video_comments_snapshot", "share_count": "video_shares_snapshot",
               "forward_count": "post_reposts_snapshot"},
    "kuaishou": {"view_count": "video_views_snapshot", "like_count": "video_likes_snapshot",
                 "comment_count": "video_comments_snapshot"},
    # 自营归一导出另用 owner_*；不声称有公开笔记 API。
    "xiaohongshu": {},
    "x": {"impression_count": "post_impressions_snapshot", "like_count": "video_likes_snapshot",
          "reply_count": "video_comments_snapshot", "retweet_count": "post_reposts_snapshot",
          "quote_count": "post_quotes_snapshot", "bookmark_count": "video_favorites_snapshot"},
    "facebook": {"reactions_total": "post_reactions_snapshot", "comments_total": "video_comments_snapshot",
                 "shares_count": "video_shares_snapshot"},
    "tiktok": {"view_count": "video_views_snapshot", "like_count": "video_likes_snapshot",
               "comment_count": "video_comments_snapshot", "share_count": "video_shares_snapshot"},
}
OWN_WINDOW = {"owner_unique_viewers_period": ("account", "unique_viewers_window"),
              "owner_new_follows_period": ("account", "new_follows_window"),
              "owner_views_period": ("post", "video_views_window"),
              "owner_likes_period": ("post", "video_likes_window")}
STATE = {"ok", "permission_denied", "rate_limited", "unavailable"}
REASONS = {"not_public", "not_exported", "permission_denied", "not_reported", "rounded_only",
           "not_applicable", "delayed", "unknown_definition"}
FORMATS = {"video", "live", "image", "carousel", "text", "unknown"}


def identifier(v):
    if not isinstance(v, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", v):
        raise ValueError("invalid identifier")
    return v


def shape(obj, required, optional=()):
    if not isinstance(obj, dict) or not set(required) <= obj.keys() <= set(required) | set(optional):
        raise ValueError("invalid fields")


def clean_url(v, platform):
    if v is None:
        return None
    # Only canonical links supplied by the operator; no requests or redirect follows.
    if not isinstance(v, str) or len(v) > 240 or not re.fullmatch(r"https://[A-Za-z0-9.-]+/[A-Za-z0-9_./@%~-]+/?", v):
        raise ValueError("invalid canonical URL")
    u = urlsplit(v)
    if not any(u.hostname == h or u.hostname.endswith("." + h) for h in PLATFORMS[platform][1]):
        raise ValueError("foreign host")
    return v


def mapping(platform, route):
    if route == "manual_public":
        return {f"visible_{k}": VISIBLE[f"visible_{k}"] for k in MANUAL_FIELDS[platform]}
    table = {f: ("post", d) for f, d in OFFICIAL[platform].items()}
    if platform == "x":
        table.update(followers_count=("account", "followers_snapshot"),
                     media_view_count=("media", "x_media_views_snapshot"))
    if platform == "facebook":
        table["followers_count"] = ("account", "followers_snapshot")
    if route == "official_authorized":
        table.update(OWN_WINDOW)
        if platform == "xiaohongshu":
            table.update({"owner_" + k.removeprefix("visible_"): v
                          for k, v in VISIBLE.items() if k.removeprefix("visible_") in MANUAL_FIELDS[platform]})
    return table


def count(raw):
    if type(raw) is int and 0 <= raw <= 10**15:
        return raw, None
    if raw is None:
        return None, "not_reported"
    if isinstance(raw, str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?[万千KkMm]", raw):
        return None, "rounded_only"
    if isinstance(raw, dict) and set(raw) == {"missing"} and raw["missing"] in REASONS:
        return None, raw["missing"]
    raise ValueError("invalid count")


def normalize_entry(entry, platform, source, route, page, number, utc):
    shape(entry, ("scope", "observed", "start", "end", "metrics"),
          ("id", "link", "published", "format", "cohort", "post_id"))
    scope = entry["scope"]
    if scope not in {"account", "post", "media"} or (scope == "media" and platform != "x"):
        raise ValueError("unknown scope")
    content = None if scope == "account" else identifier(entry.get("id"))
    if scope == "account" and "id" in entry:
        raise ValueError("account rows use the source account ID")
    if "post_id" in entry and scope != "media":
        raise ValueError("post reference belongs to a shared-media observation")
    post_id = identifier(entry["post_id"]) if "post_id" in entry else None
    link = clean_url(entry.get("link"), platform)
    if scope == "media" and link is not None:
        raise ValueError("shared-media metric does not have a single canonical post URL")
    if scope == "account" and ("published" in entry or "format" in entry):
        raise ValueError("account rows have no post metadata")
    published = utc(entry["published"]) if entry.get("published") else None
    fmt = entry.get("format", "unknown")
    if fmt not in FORMATS:
        raise ValueError("unsupported format")
    time = {k: utc(entry[k]) for k in ("observed", "start", "end")}
    if not time["start"] < time["end"] <= time["observed"] or (published and published > time["observed"]):
        raise ValueError("invalid observation window")
    cohort = entry.get("cohort", "public" if route != "official_authorized" else "unknown")
    if cohort not in {"organic", "paid", "unknown", "public"} or (route != "official_authorized" and cohort != "public"):
        raise ValueError("invalid cohort")
    fields = mapping(platform, route)
    if not isinstance(entry["metrics"], dict) or not entry["metrics"]:
        raise ValueError("empty metrics")
    rows, unknown = [], 0
    for key, raw in sorted(entry["metrics"].items()):
        if key not in fields or fields[key][0] != scope:
            unknown += 1
            continue
        _, definition = fields[key]
        value, missing = count(raw)
        detail = {"scope": scope, "page": page, "entry": number, "source_field": key,
                  "account_url": source.get("account_url"), "content_url": link, "published": published,
                  "format": fmt, "reference_post_id": post_id}
        row = {**time, "cohort": cohort, "definition": definition, "value": value, "missing": missing,
               "public_detail": detail}
        if content is not None:
            row["content_id"] = content
        rows.append(row)
    return rows, unknown


def parse(batch, mode, utc):
    shape(batch, ("schema", "sources"))
    if type(batch["schema"]) is not int or batch["schema"] != 1 or not isinstance(batch["sources"], list):
        raise ValueError("expected schema 1 sources")
    if not 1 <= len(batch["sources"]) <= 100:
        raise ValueError("sources bound")
    blocks, holds, inventory, page_log = [], [], [], []
    total = 0
    seen_sources = set()
    for idx, source in enumerate(batch["sources"], 1):
        try:
            shape(source, ("platform", "account", "source_id", "route", "pages"), ("account_url",))
            platform, role_route = source["platform"], source["route"]
            if platform not in PLATFORMS or role_route not in ROUTES:
                raise ValueError("unknown platform or route")
            if role_route == "official_public" and platform not in {"x", "facebook"}:
                raise ValueError("public API access not mapped")
            account, sid = identifier(source["account"]), identifier(source["source_id"])
            role, kind = ROUTES[role_route]
            if sid in seen_sources:
                raise ValueError("duplicated source configuration")
            account_url = clean_url(source.get("account_url"), platform)
            if not isinstance(source["pages"], list) or not 1 <= len(source["pages"]) <= 30:
                raise ValueError("invalid page list")
            seen_sources.add(sid)
            inventory.append({"platform": platform, "account": account, "role": role, "route": role_route,
                              "source_id": sid, "account_url": account_url})
        except (ValueError, TypeError, KeyError):
            holds.append({"source_number": idx, "reason": "invalid_source_config"})
            continue
        seen_pages = set()
        for pg_num, page in enumerate(source["pages"], 1):
            location = {"platform": platform, "source": sid, "page_number": pg_num}
            issue_location = {**location, "source_number": idx}
            try:
                shape(page, ("id", "state", "entries"), ("retry_after_seconds",))
                page_id = identifier(page["id"])
                state = page["state"]
                if page_id in seen_pages or state not in STATE or not isinstance(page["entries"], list):
                    raise ValueError("invalid page")
                retry = page.get("retry_after_seconds")
                if retry is not None and (state != "rate_limited" or type(retry) is not int or not 0 <= retry <= 604800):
                    raise ValueError("invalid retry hint")
                if state != "ok" and page["entries"]:
                    raise ValueError("blocked page cannot include entries")
                seen_pages.add(page_id)
                page_log.append({**location, "page": page_id, "state": state, "retry_after_seconds": retry})
                if state != "ok":
                    holds.append({**issue_location, "page": page_id, "reason": state})
                    continue
                if not page["entries"]:
                    holds.append({**issue_location, "page": page_id, "reason": "no_observations"})
                for no, ent in enumerate(page["entries"], 1):
                    entry_location = {**issue_location, "page": page_id, "entry": no}
                    try:
                        rows, unknown = normalize_entry(ent, platform, {"account_url": account_url}, role_route,
                                                        page_id, no, utc)
                        total += len(rows)
                        if total > 1200:
                            raise OverflowError("too many observations")
                        if unknown:
                            holds.append({**entry_location, "reason": "unsupported_fields", "count": unknown})
                        if rows:
                            blocks.append({"platform": platform, "account": account, "role": role,
                                           "source_id": sid, "kind": "fixture" if mode == "sample" else kind,
                                           "capture_route": role_route, "records": rows})
                    except (ValueError, TypeError, KeyError):
                        holds.append({**entry_location, "reason": "invalid_observation"})
            except (ValueError, TypeError, KeyError):
                holds.append({**issue_location, "reason": "invalid_page"})
    return blocks, holds, {"sources": inventory, "pages": page_log, "network_called": False}
