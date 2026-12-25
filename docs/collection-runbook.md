# v0.0.10｜采集、预检与补采操作卡

1. **准备。** 用[通用空表](templates/benchmark-collection.md)记录范围、观察窗和进度。自营使用已获授权的聚合导出；对标只录实际可见的公开聚合读数。按[六平台字段](six-platform-public-intake.md)整理成本地 JSON，真实文件仅存受控位置。旧 JSON 和 CSV 仍支持预检。
2. **预检。** 用以下命令。计划采集的平台不在报告中时，检查原输入是否遗漏；不要默认所有项目都需要六个平台。报告只有计数、原因码与有限的数字位置，没有原始标识、链接、项目名、指标数值或密钥。

```bash
python3 -m feedback.pipeline --project PROJECT_CODE --public-import batch.local.json --authorized --preflight
```

| 状态 | 下一步 |
|---|---|
| `ready_to_collect` | 有有效计数且没有隔离项，可正式导入。仍要核对目标范围和必需指标；这不代表有出稿证据。 |
| `partial` | 有可保留记录，也有隔离项。先按原因码定点补采；若先交，按不完整批次处理，Ops 不出 Brief。 |
| `needs_evidence` | 已保留的记录全是缺失；可保留为缺证反馈，不当作实测值或可出稿证据。 |
| `blocked` | 没有合法记录，或文件无法读取/认定。退出码 2，不能交接。 |

- 未公开、未导出和只显示约数是缺失，不填 0；真实 0 计入已知。预检报告的隔离位置有则显示，最多列 25 项，其余按既有计数汇总。
- 对权限不足、限频或页面不可用的来源先停，不绕限制。修正授权或拿到合法补充数据后，在新的本地输入保留仍有效的记录，补上对应来源。不要把不同统计口径或窗口、来源或 UTC 观察时点的数拼作一组，也不手改旧回执。自营窗口的每组证据独立保留：新增一组只含分母的读数，不会覆盖原来能配对的分子与分母；同目标多个完整候选不自动选用。
- 旧输入可换成 `--capture-csv batch.local.csv` 或 `--import-file batch.local.json`；`--authorized` 仍必需。仓库里标记 `kind: fixture` 的旧 JSON 用 `--sample` 演示，不当作授权实采输入。

3. **正式导入与交接。** 去掉预检参数，再指定受控输出根。同一项目的修订复用同一输出根以保持代号一致。相同输入重跑复用同一修订，新补采输入生成新修订。预检和导入分别校验；修改过文件必须重新预检。

```bash
python3 -m feedback.pipeline --project PROJECT_CODE --public-import batch.local.json --authorized --out output
```

旧 JSON 或 CSV 的正式交接须显式指定 `--collect-only`，否则运行的是兼容的单仓演示，不会生成 `02-transfer.md`：

```bash
python3 -m feedback.pipeline --project PROJECT_CODE --import-file batch.local.json --authorized --collect-only --out output
python3 -m feedback.pipeline --project PROJECT_CODE --capture-csv batch.local.csv --authorized --collect-only --out output
```

只把当前修订目录里的 `01-snapshot.md` 和 `02-transfer.md` 同目录交给 Ops。不要发整个输出根、密钥、原始导出或带真实数据的已填表。预检不联网、不生成业务产物，也不写 Notion。
