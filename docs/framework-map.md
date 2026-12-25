# 主框架 → v0.0.7 实现与边界

指导基线：当时的 ai-media-automation 固定版本（[当前公开仓](https://github.com/JiaCanZB/ai-media-automation-public)）。

| 主框架 | 本仓职责与入口 | 验证 |
|---|---|---|
| README、03 三层五组与交接 | 只实现数据组：L3 采集并归一成快照；L2 绑定同项目/修订/摘要，派发到 L3 分析；L2 验证分析回执后上报 L1；Super-Agent 输出并回读建议。保留创意、生产、审核、验收四组边界，不在此仓越权代做。 | 单项目回执记录派工、回读、接收、方案完成；核对父引用。 |
| 04 指标字典、复盘、固定窗口 | 记录平台、角色、自然/投流等口径、UTC 窗口、观察时点、来源、指标定义、单位和缺失。指标分组，不将公开热度当成成交或转粉。 | 缺值、分母为零、跨平台和同周期证据测试。 |
| 06 授权、隔离、禁止自行发布 | 自营只用已授权导出；对标只存合法可用的公开聚合指标。普通异常先隔离并由 L1 汇总，不在执行中打断用户。无 API、写入 Notion、发布或营销操作。 | 越权、冲突隔离、摘要篡改、未授权 CLI 检查。 |
| 10 数据采集与验收 | 可替换平台归一入口，先从本地导出跑合规闭环。下一阶段真实平台连接、审批、费用和 Notion 适配另验。原控制面和 Laya/Jev、三工具配置未改。 | 干净候选树运行一个真实 CLI 项目，独立进程核对四份文件和最终状态。 |

## 输入与证据

顶层 JSON `schema: 1`、`sources`。每来源包含 `platform`（`douyin`、`tiktok`）、`account`（内部匿名标识）、`role`（`owned` / `benchmark`）、`kind`、`source_id`、`records`。来源编号与授权/公开页面的对应关系由操作者在受控环境维护，不把账号隐私、签名 URL、令牌或评论者明细写进快照。自营按后台授权导出；对标只录合法可见的聚合计数，不猜内部播放、曝光、关注或成交。

记录字段：`observed`、`start`、`end`、`cohort`（`organic`、`paid`、`public`、`unknown`）、`definition`、`value`、`missing`。窗口用 `[start,end)` 并归一到 UTC；`observed` 不早于窗口结束。数值为非负整数，未知则 `null` 加 `not_public/not_exported/permission_denied/not_reported`，零不代缺。指标：区间播放 `video_views_window`、区间赞 `video_likes_window`、观测时点累计赞 `video_likes_snapshot`、区间独立观众 `unique_viewers_window`、区间新增粉丝 `new_follows_window`。累计数不能冒充区间增量；`public` 和 `unknown` 样本仅供分析，不从中发布自营优化方案。仅同平台、同账号、同窗口、同观测时点、同来源及来源类别和同口径配对计算比值。自营窗口指标的不同来源或时点分别交接，不能跨组拼接；多个完整候选不自动作为业务目标的基线。

快照记录源文件 SHA-256、来源编号及记录位置。相同业务键同值折叠，冲突隔离；不同项目互不混用。链路按文件 SHA-256 和修订验证。报告不能替代平台事实核查和因果验证。

## 实际权限

截至 2026-12-13（东京），[抖音视频数据权限](https://open.douyin.com/platform/resource/docs/openapi/video-management/douyin/search-video/video-data/)说明需要申请和用户授权；[TikTok Display API 视频查询](https://developers.tiktok.com/docs/en/tiktok-api-v2-video-query)面向已授权用户自己的作品。两者不等于任意竞品采集权限。本版程序没有联网，未测真实平台、账号权限或 Notion。来源没有相应权限时应保留缺失，不绕限制，不补造数据。Notion 仅保留未来扩展，未经批准不上传任何记录。
