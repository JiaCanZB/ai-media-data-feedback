# v0.0.8｜六平台公开数据采集与交接

只升级采集仓；主框架 [04 指标与反馈](https://github.com/JiaCanZB/ai-media-automation-public/blob/main/04-data-and-feedback-loop.md) 定义职责：[运营中枢](https://github.com/JiaCanZB/ai-media-ops-public) 接收、分析、反馈和创作。采集仓不另建下游流程。

## 能力与边界（2026-12-14 东京复核）

下列是**获得数据的候选来源**，不是线上接入清单。v0.0.8 只导入本地已授权归一档或人工已观察的公开汇总，不调用 API、不开账号、不模拟真人、不绕权限、验证码或限流，也不写 Notion。公开可见或可读的字段，仍以平台、账号、权限、地区及具体页面为准；表中字段名是本地映射接受的内容。

| 平台 | 已实现本地映射 | 官方入口与实际访问限制 |
|---|---|---|
| 抖音 | 平铺 `play_count/digg_count/comment_count/share_count/forward_count`；手工可录当时公开的点赞等数字 | [视频数据 video.data](https://open.douyin.com/platform/resource/docs/openapi/video-management/douyin/search-video/video-data/) 要申请权限和用户授权。官方 [douyin-open-cli 指南](https://lf-aihub.douyinpic.com/obj/developer/douyin-open-cli/douyin-open-cli-installation-guide.md) 可作候选，登录可能申请该版默认权限，本版不安装、不承诺只读，也不用于竞品。 |
| 快手 | `view_count`（观看，不是独立观众）、`like_count/comment_count` | [查询用户视频](https://open.kuaishou.com/platformDocs/openAbility/contentManagement/searchForVideos) 需 OAuth `user_video_info`；`photo_id` 可识别作品，播放地址不能当永久证据链接，不导入带凭据地址。 |
| 小红书 | 人工观察点赞、评论总数、收藏、分享等可见聚合数；自营合法导出用 `owner_*`，不是通用 API 字段 | [账号授权范围](https://openaccount.xiaohongshu.com/docs/scope) 与[蒲公英官方文档](https://pgy.xiaohongshu.com/docs)不证明开放通用竞品笔记接口；未验证的字段保留缺失，不猜播放或后台曝光。 |
| X | `impression_count` 非唯一展示，与 `media_view_count` 区分；转发 `retweet_count`、引用 `quote_count` 分开 | [指标定义](https://docs.x.com/x-api/fundamentals/metrics)、[计费规则](https://docs.x.com/x-api/getting-started/pricing)。本地 `media_view_count` 对应媒体层公开 `view_count`，要求单独填 `scope: media` 和媒体 ID；同观察时点同媒体只保留一次，不跨帖求和；冲突隔离。官方公开路线仅导入已有访问权的结果。 |
| Facebook | 对 Pages 使用经允许的公开聚合：`reactions_total/comments_total/shares_count` 是本地平铺键；反应总数不写成点赞 | [Page 对象](https://developers.facebook.com/docs/graph-api/reference/page/)、[应用审核说明](https://developers.facebook.com/docs/resp-plat-initiatives/appreview/tutorial/rejection-guide)。他人 Page 的公开内容访问可能需审核，Page Insights 是另一权限，不采任意个人资料或猜测私有经营指标。 |
| TikTok | `view_count/like_count/comment_count/share_count`；收藏若公开可见才人工录入，不假定 Display API 可取 | [Display API 视频查询](https://developers.tiktok.com/docs/en/tiktok-api-v2-video-query)要求用户授权并核验作品归属。[Research Tools FAQ](https://developers.tiktok.com/docs/en/research-api-faq)公开研究资格不能当商业账号路由。 |

## 本地观测批次

先用[账号采集模板](templates/account-capture.md)登记账号概览；程序仍只接下述观测批次，模板不作机器输入。

模板：[纯公开对标示例](../fixtures/six-benchmark.json) · [混合示例](../fixtures/six-mixed.json)。两份都是合成数据，不可当实采。顶层 `schema: 1`, `sources`；各源填 `platform/account/source_id/route/pages`。账号/作品用指定标识，不猜 ID。可填 `account_url`；作品可填 `link/published/format`。链接仅使用已确认的无参数平台规范地址，不跟随跳转，不接受凭据、签名参数、外域或个人/评论者信息。

- `manual_public`：人体正常界面观察，手工录确实可见的数字，使用映射允许的 `visible_*`。不可见、只显示约数（如 1.2 万）时写缺失，而非猜精确值。
- `official_authorized`：只接已有账号授权的导出，平台原始响应须先平铺成契约。自营归一指标 `owner_unique_viewers_period` / `owner_new_follows_period` 只用于同账号同窗口同口径，不能套到公开对标。
- `official_public`：本版只接受已经合法取得的 X／Facebook 公共汇总导出；不代表账户资质、接口调用、费用已经批准。其余公开对标用人工录入。
- 分页：每页记录 `id/state/entries`；`permission_denied/rate_limited/unavailable` 页不得带数据。可保存 `retry_after_seconds` 作为重试提示，没有网络重试器或调度器；只有取得合法数据才导入下一批。程序隔离失败页、异常行和冲突，其余留存。重复提交同一文件不会增加记录；修订由输入和内容摘要确定。
- 每项观察有 `scope(account/post/media), observed/start/end, metrics`；作品和媒体须提供 ID，X 媒体可附来源帖子 ID。UTC 存档，使用半开窗口；快照是时点累计，另用窗口指标做增量或比率。自营窗口指标按来源和 UTC 观察时点分别保留，跨组不配对；X 共享媒体快照的去重规则不变。缺失为 `null` 加原因，零为实际记录。机器区保留指标原字段名、时间、证据号及条目序号。实采导入落盘前会移除原链接；账号、作品、媒体、来源、分页与帖子引用都改用项目代号，输入摘要也使用本地密钥计算。合成示例可以保留占位链接。

## 交接隐私

所有实采导入入口（六平台、旧 JSON、CSV）都在生成任何 Markdown 前替换原始标识。用不含个人信息的 `--project`，只传对应修订目录里的 `01-snapshot.md` 与 `02-transfer.md`。同一输出根目录与项目复用本地随机密钥，保证复跑代号稳定；换项目或重新生成密钥不可沿用旧代号。不要传整个输出根目录，也不要提交密钥、原始输入或填好的表。代号化不是完全匿名化，聚合数和时间仍按项目权限共享。旧版本生成的文件不会被改写，应重跑并由操作者按权限处置。

## 可运行流程与验收

先按[预检与补采操作卡](collection-runbook.md)检查实际待交文件。空批次不出交接；部分失败可提交留存数据供分析，但不能把隔离批次当成完整证据。

```bash
python3 -m feedback.pipeline --project eco-demo --public-sample mixed --out output
python3 -m feedback.pipeline --project eco-benchmark --public-sample benchmark --out output
python3 -m feedback.pipeline --project my-project --public-import approved.local.json --authorized --out output
python3 scripts/verify_six_platform_loop.py --ops ../ai-media-ops --out /tmp/v008-receipt
```

新入口只产 `01-snapshot.md`、`02-transfer.md`；同目录交给中枢 `python3 -m app.hub.feedback_ingest --transfer …/02-transfer.md --out …`。中枢校验文件摘要、项目和修订才分析。混合样例使用自营证据到待审草稿；纯公开对标只验证覆盖和补证反馈，缺少自营基线不出草稿。合成验收不等于六平台真实 API 接通；权限重新核验后另作账号级线上验收。
