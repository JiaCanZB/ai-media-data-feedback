# v0.0.7 补充：双路采集与 Markdown 传输

本仓的重心是**多平台数据进入同一份可验收、可传输的 Markdown**。采集入口区分数据如何取得，L2 只接收已核对的快照和证据；ai-media-ops 负责实际接收、分析、反馈和创意 Brief。既有单仓 L3 分析和 Super-Agent 回路仅作兼容演示。

| 路线 | 取得方式 | 本版已经实现 | 不在本版 |
|---|---|---|---|
| `official_authorized` | 自营账号，可使用平台授权 API 或官方账号后台导出；工具命令仅在能核验官方来源和授权范围时使用 | 已取得的合规聚合结果映射到 CSV 或现有 JSON，再生成 Markdown | 不发真实 API 请求；不保存 token、Cookie、原始后台文件；未把“抖音 CLI”视为已接入或已认证工具 |
| `manual_public` | 人员在平台允许的正常界面观察对标账号和公开作品，人工填写读数。可用平台允许的观察账号，不以注册小号为要求 | CSV 导入与逐批校验；不公开或无法确认的数值标缺 | 不创建或批量控制账号，不伪装真人、不自动浏览采集，不绕访问限制、限流或验证码 |

官方参考：[抖音开放平台：授权用户作品数据](https://open.douyin.com/platform/resource/docs/openapi/video-management/douyin/search-video/video-data/)；[TikTok Display API 查询视频](https://developers.tiktok.com/docs/en/tiktok-api-v2-video-query)。已授权用户的数据能力不等于可任意抓竞品。


可复制使用：[采集记录与交接模板](templates/collection-record.md) · [双路采集合成快照](examples/01-snapshot.sample.md)。

## 一行一个指标：取什么、怎样描述

| 维度 | 字段或写法 |
|---|---|
| 来源与权限 | `route, platform, account, source_id`。账号及来源用内部 ID；原始导出、合法公开页面或截图只在受控位置维护来源索引，不把账号凭据和含令牌链接写入表。 |
| 账号／作品 | 账号累计粉丝 `followers_snapshot`；作品在有明确编号时填 `content_id`。公开作品可见且精确才录累计播放、赞、评论数、分享、收藏（`video_*_snapshot`）；评论只取总数，不取发言者或正文。素材、发布时间、形式、页面引用如需保留，写在受控来源索引，本版 CSV 不接收任意文本或 URL。 |
| 统计与口径 | `observed, start, end, cohort, definition`。保留带时区时间（入库统一 UTC），区间为 [开始, 结束)。累计快照按观察时间区分；窗口新增和累计量不用同一指标。自营区分自然/付费/未知，公开对标为 `public`；内部独立观看、新增粉丝，仅对自营授权数据计算同口径比率。 |
| 数值和缺失 | `value` 为非负整数；缺失留空并填 `missing`，如 `not_public`、`permission_denied`、`rounded_only`（如页面只显示“1.2万”而无法取得精确值）、`not_exported`、`not_reported`、`not_applicable`。零不等于缺失。对标不得填写后台曝光、成交、独立观众、新增关注等内部数据。 |
| 证据与去重 | 以原始 CSV 的 SHA-256、来源 ID、路线和 `provenance.csv_line` 追溯。原表行号从表头第 1 行起算，计入空行。Markdown 表格也显示该行号，原有 `provenance.row` 保留为来源批次内序号。按平台、账号、角色、作品、窗口、指标及快照时点去重；自营窗口指标还区分来源与 UTC 观察时点，同一观测的重复读数只留一份，冲突读数隔离。不同作品、平台、来源或观察时点的数据不凑比率。 |

## 从模板到 Markdown

```bash
# 合成双路示例，不联网
python3 -m feedback.pipeline --project intake-demo --capture-sample --collect-only --out output
# 实际读数：按样例列名整理，确认来源及用途有权使用后导入
python3 -m feedback.pipeline --project intake-001 --capture-csv approved.local.csv --authorized --collect-only --out output
```

[双路 CSV 样例](../fixtures/two-route-capture.csv)是合成数据，不能当真实导入。将同目录的 `01-snapshot.md` 和 `02-transfer.md` 一起交给 ai-media-ops 的 L2 接收入口；不直接传后台原文件。下游验证项目、修订号及快照 SHA-256 后才写分析、方案和创意 Brief。与之前的 JSON 入口兼容；新增格式和字段改变产物格式，使用新修订，不覆盖旧档。
