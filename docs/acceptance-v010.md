# v0.0.10 采集交接离线复测

使用同批候选版本的本仓和 Ops；只用仓库合成数据及预设读数。不联网采集、不调用真实模型、不发送外部通知，不写 Notion，不发布内容。

```bash
python3 -m unittest discover -s tests -v
python3 scripts/verify_six_platform_loop.py --ops ../ai-media-ops --out /tmp/accept-v010
```

- 本仓单元测试通过，包含旧 JSON 和 CSV 以 `--collect-only` 生成两份可回读的脱敏 Markdown。
- 六平台覆盖 4 个场景：混合与纯对标，各跑合成样例入口和授权导入入口（两路均为合成数据）。混合场景连贯读回分析、反馈、Brief 和未发布草稿；纯对标只反馈缺少可用自营证据。
- 目标账号验收覆盖 8 个组合：正确目标、口径不匹配、未指定目标、缺失、真实零，以及三种补采情况。较晚且不同源的单项读数不覆盖原完整比率；不同来源或时点不能拼接；同窗有多个完整候选时只交分析和缺证反馈。
- 单仓兼容入口的待补证状态为 `awaiting_evidence`，随结果返回，不转人工；旧修订不改写。
- 需要旧版双平台端到端回归时，运行 Ops 的 `scripts/verify_feedback_loop.py`，并使用空输出目录。

详见[采集交接操作卡](collection-runbook.md)。
