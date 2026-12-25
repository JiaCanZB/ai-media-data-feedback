# AI 全自动化数据采集与反馈 · v0.0.11

独立的采集与交接项目。抖音、快手、小红书、X、Facebook、TikTok 的本地授权导出与公开对标读数可导入，可用合成样本演示。人只在设定任务与授权、接收结果或确需紧急干预时参与；常规问题由最高层隔离并在结果里说明。本版不联网采集、不写 Notion、不执行发布或投放。

## v0.0.10：跨仓交接与同源证据

只采集/整理并交接 Markdown，不调用线上 API。旧 CSV 和 JSON 正式交接须加 `--collect-only`；六平台入口始终只生成交接文件。自营窗口指标按来源和观察时点保留；补采不会覆盖另一组的完整证据。Ops 只在同来源、同一时点内配对，同目标有多个完整候选时先留待补证，不出稿。详见[六平台字段、权限和批次说明](docs/six-platform-public-intake.md)。

```bash
python3 -m feedback.pipeline --project demo-008 --public-sample mixed --out output
python3 scripts/verify_six_platform_loop.py --ops ../ai-media-ops --out /tmp/accept-v010
```

账号概览用[八列采集模板](docs/templates/account-capture.md)登记代号。程序默认把实采导入中的标识换成项目内代号，不把原链接写入 Markdown。只交接当前修订的两份文件，不交接源文件或输出根目录。[v0.0.10 复测说明](docs/acceptance-v010.md) · [v0.0.9 验收说明](docs/acceptance-v009-target-account.md) · [v0.0.8 脱敏验收记录](docs/acceptance-v008-private-handoff.md)。

## 三步完成采集交接

1. 用空表收集公开或已授权的信息，并按对应路线整理为本地 JSON/CSV。空白 Markdown 表是人工登记表，不是程序输入。
2. 先加 `--preflight`，看各平台留存、缺失、零值、重复和隔离原因。预检不生成交接文件或代号密钥。
3. 确认后去掉 `--preflight` 正式导入；旧 CSV 或 JSON 请再加 `--collect-only`。收到成功回执后，只交最新修订目录里的两份 Markdown 给 Ops。原始数据和密钥不交接，也不入库。

详见[采集、预检与补采操作卡](docs/collection-runbook.md)。

## 只导出可交接的两份文件

需要把同一修订交给选题或运营仓时，在正式导入命令中加 `--export-zip`。下面用仓内合成数据演练授权导入。

```bash
python3 -m feedback.pipeline --project demo-brief --public-import fixtures/six-mixed.json \
  --authorized --export-zip --out output
```

1. 从成功回执读取 `archive.file` 和 `archive.sha256`。包位于 `output/demo-brief/<修订号>.handoff.zip`，与修订目录并列。只交这个包，保留摘要供对方核对，勿传整个 output。
2. 接收方核对 ZIP 的 SHA-256 后解压到空目录，向下游提供其中的 `02-transfer.md`。`01-snapshot.md` 必须与它同目录。两份文件与原修订逐字节相同，现有接收命令不变。

程序会在回读后检查两份文件的摘要、项目内代号和原链接字段。它只按固定文件名打包，不打包源文件、代号密钥、备份或其他修订。重复执行会复用相同的包，内容冲突时保留旧包并报错。旧 CSV、JSON 导入还需 `--collect-only`。预检和直接样例模式不生成交接包。

**ZIP 未加密，项目名、平台、时间窗和聚合数据仍可见。** 请使用与真实身份无关的项目代号，仅交给获授权的接收方。打包前检查 CSV、旧 JSON 和六平台 JSON 的原始账号、来源、作品、页面及引用帖标识，包含随后隔离或去重的记录。同名项目代号（忽略大小写）、含连续 11 位数字的项目代号和重名 JSON 字段会被拒绝。检查无法识别全部个人信息。摘要用于核对文件完整性，不能证明发送者身份。

## 接入下一期选题研究（v0.0.10 补充）

向选题仓交接**同一项目和修订目录下的** `01-snapshot.md`、`02-transfer.md`；不要把原始导出、别名密钥、账号链接或评论正文一并交接。该文件对是唯一指标事实输入，选题仓核验快照和采集回执的 SHA-256、项目和修订，并对匿名证据编号回链。补采后应重新生成选题，不复用旧雷达图。授权受众聚合、内容类型和自有素材可用性通过选题仓单独校验，不从原始评论或账号身份猜测。本仓依然只采集、归一和交接，既有直接到运营仓的流程不受影响。

## 采集路线

自营账号走平台官方授权接口或后台导出；对标公开指标可由人员观察后按模板录入。两路都能直接转换为同一套 Markdown。详见[采集字段、权限及 CSV 示例](docs/collection-intake.md)。

## 本地运行（Python 3.10+，无需密钥或第三方依赖）

生产分工：本仓生成 `01-snapshot.md` 和 `02-transfer.md`。把这两份文件一起交给 [ai-media-ops](https://github.com/JiaCanZB/ai-media-ops-public) 做接收、分析、反馈和创意 Brief，不传后台原始文件。

```bash
python3 -m feedback.pipeline --project demo-007 --capture-sample --collect-only --out output
```

以下旧样例不加 `--collect-only`，仅用于兼容的单仓离线验证，不是两仓交接流程。

```bash
python3 -m feedback.pipeline --project demo-007 --sample --out output
python3 -m unittest discover -s tests -v
```

旧版双平台回归可从运营中枢根目录运行 `python3 scripts/verify_feedback_loop.py --collection-repo ../ai-media-data-feedback`，用待发布的两仓代码串起接收、分析、反馈及最终草稿回读。验收命令及输出见 [运营中枢说明](https://github.com/JiaCanZB/ai-media-ops-public#单项目闭环验收)。

导入自己的归一化导出或已获准的公开读数：把样例结构中的来源和记录替换为经核验的数据。自营来源类型选择 `authorized_export`，对标选择 `public_observation`。原始各平台后台表头**不是**直读格式，需要先按 [输入契约](docs/framework-map.md) 做映射。提供 `--authorized` 表示你确认这些文件有权使用且只含必要的聚合字段，不等于应用自动获取到平台权限。

```bash
python3 -m feedback.pipeline --project own-test --import-file my-export.local.json --authorized --collect-only --out output
```

兼容的单仓验证依次生成 `01-snapshot.md`、`02-analysis.md`、`03-plan.md` 和 `04-receipt.md`。每步回读 Markdown 并核对前一阶段的摘要。同一输入重跑复用原修订，数据有变更则新建修订。v0.0.10 起，单仓验证和两仓交接均以 `awaiting_evidence` 记录待补证，只随结果返回，不转人工。旧修订中的 `awaiting_human` 表示待补证，旧回执保留可读，不改写历史。

主框架是 [ai-media-automation](https://github.com/JiaCanZB/ai-media-automation-public)。本仓明确映射其三层五组、派工回传、数据口径、风险边界和离线验收。详见[框架映射与授权边界](docs/framework-map.md)和[变更记录](CHANGELOG.md)。

## v0.0.11 候选：合成实验闭环

新增仅合成观察导入，回执摘要、账号别名、发布后 24/72/168h 时窗、缺失/零值与增量修订校验。 `python3 -m feedback.experiment_actuals --help`。仅离线 fixture 参考实现，不调用真实平台、付费模型、发布、实际规则晋级或独立真实模型审计。真实上线需要单独接入与验收。
