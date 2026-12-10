# 交班对账台账（发谱回执归属）

纸联写的是甲单、登记却挂到乙单时，由交班对账逐张定归属。台账区分三件事：
**只追加的事件流**（真相源）、**物化当前态**（快读读模型）、**交班水位**（时点重放）。

## 状态机

每张回执沿以下状态迁移，非法迁移返回 `invalid_transition`：

```
register ──► registered ──verify──► verified
                  │  ▲                │
                  └──┘dispute         │ dispute
                     ▼                ▼
                  disputed ──claim──► claimed
```

- `register` 首次登记，同册内回执号唯一（重复登记 `already_registered`）。登记的单号可能是挂错的。
- `verify` 核实回执，归到**实际收谱单**名下，可纠正登记时挂错的单。
- `dispute` 存疑：撤下当前归属、转为无主待认领，不计入任何单的已交件数，但仍保留在全册清单里（一张不落下）。
- `claim` 仅对 `disputed` 件生效，记录早班补登的签认，状态转 `claimed`，退出待认领名单。

## 命令

| 命令 | 角色 | 说明 |
|---|---|---|
| `register-receipt` | operator/admin | `volume_ref, receipt_ref, order_ref` 登记回执 |
| `verify-receipt` | operator/admin | `…, order_ref` 归到实际收谱单 |
| `dispute-receipt` | operator/admin | 转无主待认领（不带 `order_ref`） |
| `claim-receipt` | operator/admin | 签认无主件（不带 `order_ref`） |
| `locate-receipt` | 全部 | 按原 `receipt_ref` 查「如今」归属 |
| `recon-ledger` | 全部 | 整册全貌：逐单已交件数、无主清单、全量条目 |
| `recon-handoff` | operator/admin | 记交班水位（当前事件序号 + 班次） |
| `recon-handoff-report` | 全部 | 重放某次交班时点每张回执归哪单、哪些无主 |
| `recon-handoffs` | 全部 | 列出某册历次交班水位 |

`recon-ledger` 走 `recon_current` 的覆盖索引，一次索引扫描取齐全册；65 张的整册读取稳定在亚毫秒级，满足 60 次中至少 57 次低于 3ms 的预算。

## 读模型与恢复

- `recon_events` 只追加，保留 `register → verify → dispute → claim` 完整轨迹，是唯一真相源。
- `recon_current` 是同事务 upsert 的读模型，可随时由事件流重建：调用领域函数 `rebuild_current(conn)`（按 `seq` 重放）。中断或读模型损坏后据此恢复，不丢任何回执。
- `recon_handoffs` 记录交班时刻的 `at_seq`；`recon-handoff-report` 仅取 `seq <= at_seq` 的事件、每张回执取最后一条，因此后来的签认不会改写历史交班时点的全貌，却仍能通过 `locate-receipt` 查到如今归属。
