"""交班对账 · 发谱回执归属台账。

真相源是只追加的 ``recon_events``：每张回执先登记（可能挂错单），随后由
``verify``（核实归实际收谱单）或 ``dispute``（存疑，转无主待认领）对账，
无主件可再由 ``claim`` 签认。``recon_current`` 只是同事务维护的读模型，
随时可用 :func:`rebuild_current` 从事件流重建，因此中断恢复后：

* 按原回执号能查到「如今」的归属（走覆盖索引的物化表）；
* 给定交班水位（``at_seq``）能重放出当时每张回执归了哪单、哪些还没人认领。
"""
from domain.contract import require_int, require_text
from runtime.errors import BusinessError
# operation -> 事件落库后的回执状态
_STATE_AFTER = {
    "register": "registered",
    "verify": "verified",
    "dispute": "disputed",
    "claim": "claimed",
}
# verify/dispute 仅在这些状态下成立；claim 只对存疑（无主待认领）件成立。
_RECONCILABLE = {"registered", "verified", "disputed"}
_CLAIMABLE = {"disputed"}


def _order_ref(body, operation):
    """register/verify 必须带单号；dispute/claim 不允许带归属单号。"""
    if operation in ("register", "verify"):
        return require_text(body, "order_ref", limit=80)
    value = body.get("order_ref")
    if value is not None:
        raise BusinessError("order_ref is not allowed on this operation", 400, code="invalid_field")
    return None


def _append_event(conn, volume_ref, receipt_ref, operation, order_ref, source):
    cur = conn.execute(
        "INSERT INTO recon_events (volume_ref, receipt_ref, operation, order_ref, source)"
        " VALUES (?, ?, ?, ?, ?)",
        (volume_ref, receipt_ref, operation, order_ref, source),
    )
    return cur.lastrowid


def _upsert_current(conn, volume_ref, receipt_ref, status, order_ref, seq):
    conn.execute(
        "INSERT INTO recon_current (receipt_ref, volume_ref, status, order_ref, last_seq)"
        " VALUES (?, ?, ?, ?, ?)"
        " ON CONFLICT(receipt_ref) DO UPDATE SET"
        " volume_ref=excluded.volume_ref, status=excluded.status,"
        " order_ref=excluded.order_ref, last_seq=excluded.last_seq",
        (receipt_ref, volume_ref, status, order_ref, seq),
    )


def _current(conn, receipt_ref):
    return conn.execute(
        "SELECT * FROM recon_current WHERE receipt_ref=?", (receipt_ref,)
    ).fetchone()


def register(conn, body, role):
    """首次登记回执（纸联单号与实际归属可能不符），同册内回执号唯一。"""
    volume_ref = require_text(body, "volume_ref", limit=80)
    receipt_ref = require_text(body, "receipt_ref", limit=80)
    source = require_text(body, "source", limit=80, default=role)
    order_ref = _order_ref(body, "register")
    if _current(conn, receipt_ref) is not None:
        raise BusinessError("Receipt is already registered", 409, code="already_registered")
    seq = _append_event(conn, volume_ref, receipt_ref, "register", order_ref, source)
    _upsert_current(conn, volume_ref, receipt_ref, "registered", order_ref, seq)
    return receipt_state(conn, receipt_ref)


def _advance(conn, body, role, operation, allowed):
    volume_ref = require_text(body, "volume_ref", limit=80)
    receipt_ref = require_text(body, "receipt_ref", limit=80)
    source = require_text(body, "source", limit=80, default=role)
    order_ref = _order_ref(body, operation)
    row = _current(conn, receipt_ref)
    if row is None:
        raise BusinessError("Receipt has not been registered", 404, code="not_registered")
    if row["volume_ref"] != volume_ref:
        raise BusinessError("Receipt belongs to another volume", 409, code="volume_mismatch")
    if row["status"] not in allowed:
        raise BusinessError(
            f"Receipt in status {row['status']} does not allow {operation}",
            409,
            code="invalid_transition",
        )
    seq = _append_event(conn, volume_ref, receipt_ref, operation, order_ref, source)
    _upsert_current(conn, volume_ref, receipt_ref, _STATE_AFTER[operation], order_ref, seq)
    return receipt_state(conn, receipt_ref)


def verify(conn, body, role):
    """核实回执：归到实际收谱单名下（可纠正登记时挂错的单）。"""
    return _advance(conn, body, role, "verify", _RECONCILABLE)


def dispute(conn, body, role):
    """存疑回执：撤下当前归属，转为无主待认领，绝不计入任何单的已交件数。"""
    return _advance(conn, body, role, "dispute", _RECONCILABLE)


def claim(conn, body, role):
    """早班补登的签认：无主待认领件被认领，标记为已签认（仍不带归属单）。"""
    return _advance(conn, body, role, "claim", _CLAIMABLE)


def receipt_state(conn, receipt_ref):
    row = _current(conn, receipt_ref)
    if row is None:
        raise BusinessError("Receipt has not been registered", 404, code="not_registered")
    return dict(row)


def locate(conn, body, role):
    """按原回执号查「如今」的归属（含状态、单号、最近事件序号）。"""
    return receipt_state(conn, require_text(body, "receipt_ref", limit=80))


def ledger(conn, body, role):
    """整册对账全貌：一次覆盖索引扫描取齐全册，含逐单已交件数与无主清单。"""
    volume_ref = require_text(body, "volume_ref", limit=80)
    rows = conn.execute(
        "SELECT receipt_ref, volume_ref, status, order_ref, last_seq"
        " FROM recon_current WHERE volume_ref=? ORDER BY receipt_ref",
        (volume_ref,),
    ).fetchall()
    entries = [dict(row) for row in rows]
    by_order = {}
    unclaimed = []
    for entry in entries:
        if entry["order_ref"] is not None:
            by_order[entry["order_ref"]] = by_order.get(entry["order_ref"], 0) + 1
        elif entry["status"] == "disputed":
            # 无主待认领仅指存疑件；已签认（claimed）件不再占用待认领名单。
            unclaimed.append(entry["receipt_ref"])
    return {
        "volume_ref": volume_ref,
        "total": len(entries),
        "counts_by_order": dict(sorted(by_order.items())),
        "unclaimed": unclaimed,
        "entries": entries,
    }


def rebuild_current(conn):
    """从中断/损坏恢复：清空读模型，按序号重放事件流重建当前态。"""
    conn.execute("DELETE FROM recon_current")
    rows = conn.execute(
        "SELECT seq, volume_ref, receipt_ref, operation, order_ref"
        " FROM recon_events ORDER BY seq"
    ).fetchall()
    for row in rows:
        _upsert_current(
            conn, row["volume_ref"], row["receipt_ref"],
            _STATE_AFTER[row["operation"]], row["order_ref"], row["seq"],
        )
    return {"replayed_events": len(rows), "tracked_receipts": len(_all_current(conn))}


def _all_current(conn):
    return conn.execute("SELECT receipt_ref FROM recon_current").fetchall()


def handoff(conn, body, role):
    """交班水位：记录当前事件序号，把未清（无主待认领）的单交下一班。"""
    volume_ref = require_text(body, "volume_ref", limit=80)
    shift = require_text(body, "shift", limit=80)
    source = require_text(body, "source", limit=80, default=role)
    at_seq = conn.execute("SELECT COALESCE(MAX(seq), 0) AS m FROM recon_events").fetchone()["m"]
    cur = conn.execute(
        "INSERT INTO recon_handoffs (volume_ref, at_seq, shift, source) VALUES (?, ?, ?, ?)",
        (volume_ref, at_seq, shift, source),
    )
    return handoff_state(conn, cur.lastrowid)


def handoff_state(conn, handoff_id):
    row = conn.execute(
        "SELECT * FROM recon_handoffs WHERE handoff_id=?", (handoff_id,)
    ).fetchone()
    if row is None:
        raise BusinessError("Handoff does not exist", 404, code="not_found")
    return dict(row)


def _state_at(conn, volume_ref, at_seq):
    """按交班水位重放：仅取 seq<=at_seq 的本册事件，每张回执取最后一条。"""
    rows = conn.execute(
        "SELECT receipt_ref, operation, order_ref, seq FROM recon_events"
        " WHERE volume_ref=? AND seq<=? ORDER BY seq",
        (volume_ref, at_seq),
    ).fetchall()
    latest = {}
    for row in rows:
        latest[row["receipt_ref"]] = {
            "receipt_ref": row["receipt_ref"],
            "volume_ref": volume_ref,
            "status": _STATE_AFTER[row["operation"]],
            "order_ref": row["order_ref"],
            "last_seq": row["seq"],
        }
    return [latest[key] for key in sorted(latest)]


def handoff_report(conn, body, role):
    """查某次交班签交时每张回执归了哪单、哪些当时还没人认领。"""
    handoff_id = require_int(body, "handoff_id", 1, 1000000000)
    mark = handoff_state(conn, handoff_id)
    entries = _state_at(conn, mark["volume_ref"], mark["at_seq"])
    unclaimed = [e["receipt_ref"] for e in entries if e["status"] == "disputed"]
    by_order = {}
    for entry in entries:
        if entry["order_ref"] is not None:
            by_order[entry["order_ref"]] = by_order.get(entry["order_ref"], 0) + 1
    return {
        "handoff_id": handoff_id,
        "volume_ref": mark["volume_ref"],
        "at_seq": mark["at_seq"],
        "shift": mark["shift"],
        "total": len(entries),
        "counts_by_order": dict(sorted(by_order.items())),
        "unclaimed": unclaimed,
        "entries": entries,
    }


def handoffs(conn, body, role):
    """列出某册的历次交班，便于中断后定位要恢复的水位。"""
    volume_ref = require_text(body, "volume_ref", limit=80)
    rows = conn.execute(
        "SELECT handoff_id, volume_ref, at_seq, shift, source, occurred_at"
        " FROM recon_handoffs WHERE volume_ref=? ORDER BY handoff_id",
        (volume_ref,),
    ).fetchall()
    return {"volume_ref": volume_ref, "handoffs": [dict(row) for row in rows]}
