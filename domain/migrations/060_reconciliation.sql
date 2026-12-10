-- 交班对账台账：只追加的回执归属事件流 + 物化当前态 + 交班水位。
-- 事件流是唯一真相源；recon_current 仅是可由事件流重建的读模型，
-- 因此中断后既能按原回执查到如今归属，也能重放出任一交班时点的全貌。
CREATE TABLE recon_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    volume_ref TEXT NOT NULL CHECK(length(volume_ref) BETWEEN 1 AND 80),
    receipt_ref TEXT NOT NULL CHECK(length(receipt_ref) BETWEEN 1 AND 80),
    operation TEXT NOT NULL CHECK(operation IN ('register','verify','dispute','claim')),
    order_ref TEXT CHECK(order_ref IS NULL OR length(order_ref) BETWEEN 1 AND 80),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (
        (operation IN ('register','verify') AND order_ref IS NOT NULL)
        OR (operation IN ('dispute','claim') AND order_ref IS NULL)
    )
);
-- 同一册内回执唯一登记；register 之外的事件靠读模型做状态机约束。
CREATE UNIQUE INDEX recon_events_registered_once
    ON recon_events (volume_ref, receipt_ref)
    WHERE operation = 'register';
-- 按册顺序重放 / 时点查询的主路径。
CREATE INDEX recon_events_volume_seq ON recon_events (volume_ref, seq, receipt_ref);

-- 物化当前态：每张回执一行，由每次对账动作在同一事务内 upsert。
CREATE TABLE recon_current (
    receipt_ref TEXT PRIMARY KEY CHECK(length(receipt_ref) BETWEEN 1 AND 80),
    volume_ref TEXT NOT NULL CHECK(length(volume_ref) BETWEEN 1 AND 80),
    status TEXT NOT NULL CHECK(status IN ('registered','verified','disputed','claimed')),
    order_ref TEXT CHECK(order_ref IS NULL OR length(order_ref) BETWEEN 1 AND 80),
    last_seq INTEGER NOT NULL REFERENCES recon_events(seq),
    CHECK (
        (status IN ('registered','verified') AND order_ref IS NOT NULL)
        OR (status IN ('disputed','claimed') AND order_ref IS NULL)
    )
);
-- 整册对账读的覆盖索引：一次索引扫描取全 65 张，3ms 预算内不碰事件表。
CREATE INDEX recon_current_volume ON recon_current (volume_ref, receipt_ref, status, order_ref);

-- 交班水位：记录夜班签交时刻的事件序号，无主待认领的单就此交下去。
CREATE TABLE recon_handoffs (
    handoff_id INTEGER PRIMARY KEY AUTOINCREMENT,
    volume_ref TEXT NOT NULL CHECK(length(volume_ref) BETWEEN 1 AND 80),
    at_seq INTEGER NOT NULL,
    shift TEXT NOT NULL CHECK(length(shift) BETWEEN 1 AND 80),
    source TEXT NOT NULL CHECK(length(source) BETWEEN 1 AND 80),
    occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX recon_handoffs_volume ON recon_handoffs (volume_ref, handoff_id);
