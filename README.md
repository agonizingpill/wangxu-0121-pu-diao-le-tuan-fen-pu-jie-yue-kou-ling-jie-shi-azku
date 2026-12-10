# 谱调 · 乐团分谱借阅口令解释

分谱借阅口令 → 注有调名、声部及排练限制的取谱建议

## 工作台命令

| 操作 | HTTP / CLI 命令 | 主输入 | 结果字段 |
|---|---|---|---|
| 乐团与排练场 | `venue` | city, seats | rank, score |
| 声部词典 | `dictionary` | surface, transposition, venue_key | rank, score |
| 排练场次 | `rehearsal` | day, section, request | rank, score |
| 取谱请求 | `request` | performer, rehearsal_key, urgency | rank, score |
| 发谱回执 | `dispatch` | request_key, locker, delivered | rank, score |
| 回执登记 | `register-receipt` | volume_ref, receipt_ref, order_ref | status, order_ref |
| 交班对账 | `verify-receipt` / `dispute-receipt` / `claim-receipt` | volume_ref, receipt_ref[, order_ref] | status, order_ref |
| 整册对账 | `recon-ledger` | volume_ref | counts_by_order, unclaimed, entries |
| 交班水位 | `recon-handoff` / `recon-handoff-report` | volume_ref / handoff_id | at_seq, unclaimed, entries |

首次启动需要 Python 3.11.2，无需安装依赖。数据库默认写到 `data/service.sqlite3`。

```sh
python3 -m app seed
python3 -m app demo
python3 -m app commands --role operator
python3 -m app call inspect-dispatch --body '{"ref": "dispatch-001"}' 
python3 -m unittest
pytest -q
docker compose up -d --build --wait
```

HTTP 的 `POST /session` 接收 `role` 与 `password`，业务指令由 `POST /commands/<命令>` 执行。观测、操作、管理角色的本地开发密码依次为 `viewer-demo`、`operator-demo`、`admin-demo`。

每个业务命令都有 `inspect-`、`history-`、`withdraw-` 和 `list-` 对应入口。首次登记使用 0 版；更新携带 `expected_revision`。查询会逐层核对发布或撤回记录。只有管理角色可撤回记录，历史读取限于操作和管理角色。

运行说明见 [HTTP 命令](docs/http.md)、[持久化](docs/persistence.md)、[业务操作](docs/workflow.md)、[交班对账台账](docs/reconciliation.md)。采用 MIT 许可证。


## 在线接口

输入场地、排练日和原始口令。按当前声部词典做最长匹配和否定检测，标记歧义，再用 MIDI 音高计算实际读谱音名。

```sh
python3 -m app call interpret-score-call --body '{"hall": "hall-river", "rehearsal": "r-20261210", "words": "给我中音谱", "reference_note": "Bb4", "date": "2026-12-10"}'
```

确认数据的在线传播时，查询 `inspect-dispatch` 可读取持久化回执。
