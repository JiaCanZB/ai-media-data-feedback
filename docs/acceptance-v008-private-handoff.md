# v0.0.8｜默认脱敏交接验收记录

- 日期：2026-12-14（东京时间）；结论：离线单项目跨仓闭环通过。
- 采集仓基线：v0.0.8 脱敏改动前的内部版本，叠加本次默认脱敏改动；接收端：当时的 ai-media-ops 固定版本（[当前公开仓](https://github.com/JiaCanZB/ai-media-ops-public)）。接收端无代码改动。
- 输入：纯合成数据，覆盖抖音、快手、小红书、X、Facebook、TikTok。既走样例入口，也用同一组合成输入走实际授权导入代码路径。没用真实样表或账号、没调用平台接口、没写 Notion、没发布内容。

| 场景 | 记录 | 跨仓结果 |
|---|---:|---|
| 混合样例与混合导入（各自独立项目） | 各 31 | 采集快照、交接、分析、反馈、创意 Brief、待审草稿，共 6 份 Markdown；草稿不可发布。 |
| 纯对标样例与纯对标导入（各自独立项目） | 各 29 | 采集快照、交接、分析、反馈，共 4 份 Markdown，证据不足时不生成 Brief 或草稿。 |
| 隐私和摘要 | — | 实际导入路径中，采集与下游文件不含样本原始标识、原链接或本地代号密钥；同项目重跑稳定，换项目代号不同；修改快照后，接收端拒收。 |
| 口径和兼容性 | — | 0 和缺失分开；X 同一共享媒体不跨帖重复计数；旧双平台跨仓闭环通过。 |

采集仓 20 项与接收端 55 项单测全部通过。仅交接对应修订目录的两份 Markdown，不交接整个输出根目录、真实数据、密钥或原始文件。项目名也必须是不含个人信息的代号。聚合指标和时间仍需按项目授权共享。历史产物和 Git 提交元数据不在这次迁移范围内。

## 重跑方法

```bash
# 在采集仓根目录运行；用一个全新的输出目录
python3 -m unittest discover -s tests
python3 scripts/verify_six_platform_loop.py --ops ../ai-media-ops --out /tmp/fresh-v008-private
# 在运营仓根目录执行
python3 -m unittest discover -s tests
python3 scripts/verify_feedback_loop.py --collection-repo ../ai-media-data-feedback
```
