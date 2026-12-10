"""交班对账台账：归属纠正、读性能、交班时点与中断恢复。"""
import time
from pathlib import Path

from domain import reconciliation as recon
from runtime.errors import BusinessError
from runtime.storage import connect, transaction
from tests.support import BusinessCase
VOLUME = "book-20261210"
ORDER_A = "order-jia"
ORDER_B = "order-yi"


def register_book(conn, *, delivered_match=1, misfiled=64):
    """造一册：1 张单号相符，其余挂错到乙单（乙单实际一件未收）。"""
    refs = []
    for index in range(delivered_match):
        ref = f"rcpt-{index:03d}"
        recon.register(conn, {"volume_ref": VOLUME, "receipt_ref": ref, "order_ref": ORDER_A}, "operator")
        refs.append(ref)
    for index in range(delivered_match, delivered_match + misfiled):
        ref = f"rcpt-{index:03d}"
        recon.register(conn, {"volume_ref": VOLUME, "receipt_ref": ref, "order_ref": ORDER_B}, "operator")
        refs.append(ref)
    return refs


class ReconciliationTests(BusinessCase):
    kind = "dispatches"

    def test_seeded_book_has_one_match_and_misfiled_rest(self):
        refs = register_book(self.conn)
        self.assertEqual(len(refs), 65)
        summary = recon.ledger(self.conn, {"volume_ref": VOLUME}, "viewer")
        self.assertEqual(summary["total"], 65)
        # 登记当下：甲单 1 张，乙单名下凭空积了 64 张（一件没收却越积越多）。
        self.assertEqual(summary["counts_by_order"], {ORDER_A: 1, ORDER_B: 64})
        self.assertEqual(summary["unclaimed"], [])

    def test_verify_moves_misfiled_receipt_to_actual_order(self):
        register_book(self.conn)
        result = recon.verify(
            self.conn,
            {"volume_ref": VOLUME, "receipt_ref": "rcpt-001", "order_ref": ORDER_A},
            "operator",
        )
        self.assertEqual((result["status"], result["order_ref"]), ("verified", ORDER_A))
        located = recon.locate(self.conn, {"receipt_ref": "rcpt-001"}, "viewer")
        self.assertEqual(located["order_ref"], ORDER_A)
        summary = recon.ledger(self.conn, {"volume_ref": VOLUME}, "viewer")
        self.assertEqual(summary["counts_by_order"][ORDER_A], 2)
        self.assertEqual(summary["counts_by_order"][ORDER_B], 63)

    def test_dispute_removes_receipt_from_order_counts_and_keeps_it_enumerable(self):
        register_book(self.conn)
        result = recon.dispute(
            self.conn, {"volume_ref": VOLUME, "receipt_ref": "rcpt-002"}, "operator"
        )
        self.assertEqual((result["status"], result["order_ref"]), ("disputed", None))
        summary = recon.ledger(self.conn, {"volume_ref": VOLUME}, "viewer")
        # 一张也别落下：存疑件不计入任何单，但仍在全册清单与无主名单里。
        self.assertEqual(summary["total"], 65)
        self.assertIn("rcpt-002", summary["unclaimed"])
        self.assertEqual(summary["counts_by_order"][ORDER_B], 63)
        self.assertEqual(len(summary["entries"]), 65)

    def test_claim_only_applies_to_disputed_and_lookup_returns_current_owner(self):
        register_book(self.conn)
        recon.dispute(self.conn, {"volume_ref": VOLUME, "receipt_ref": "rcpt-003"}, "operator")
        # 已挂在单上的件不能直接认领。
        with self.assertRaises(BusinessError) as failure:
            recon.claim(self.conn, {"volume_ref": VOLUME, "receipt_ref": "rcpt-004"}, "operator")
        self.assertEqual(failure.exception.code, "invalid_transition")
        claimed = recon.claim(
            self.conn, {"volume_ref": VOLUME, "receipt_ref": "rcpt-003"}, "operator"
        )
        self.assertEqual(claimed["status"], "claimed")
        # 早班补登签认后，按原回执号查得到如今归属（已签认、无归属单）。
        self.assertEqual(recon.locate(self.conn, {"receipt_ref": "rcpt-003"}, "viewer")["status"], "claimed")

    def test_register_is_unique_and_unknown_receipt_is_404(self):
        register_book(self.conn, delivered_match=1, misfiled=0)
        with self.assertRaises(BusinessError) as failure:
            recon.register(
                self.conn, {"volume_ref": VOLUME, "receipt_ref": "rcpt-000", "order_ref": ORDER_B},
                "operator",
            )
        self.assertEqual(failure.exception.code, "already_registered")
        with self.assertRaises(BusinessError) as failure:
            recon.locate(self.conn, {"receipt_ref": "rcpt-999"}, "viewer")
        self.assertEqual(failure.exception.status, 404)

    def test_cross_volume_receipt_is_rejected(self):
        register_book(self.conn, delivered_match=1, misfiled=0)
        with self.assertRaises(BusinessError) as failure:
            recon.verify(
                self.conn, {"volume_ref": "other-book", "receipt_ref": "rcpt-000", "order_ref": ORDER_A},
                "operator",
            )
        self.assertEqual(failure.exception.code, "volume_mismatch")

    def test_full_book_ledger_reads_meet_latency_budget(self):
        register_book(self.conn)
        body = {"volume_ref": VOLUME}
        # 预热，避免首批惰性开销计入。
        for _ in range(5):
            recon.ledger(self.conn, body, "viewer")
        within_budget = 0
        runs = 60
        for _ in range(runs):
            start = time.perf_counter()
            summary = recon.ledger(self.conn, body, "viewer")
            elapsed_ms = (time.perf_counter() - start) * 1000
            self.assertEqual(summary["total"], 65)
            if elapsed_ms < 3.0:
                within_budget += 1
        self.assertGreaterEqual(within_budget, 57)

    def test_handoff_freezes_unclaimed_set_and_later_claims_keep_history(self):
        refs = register_book(self.conn)
        # 夜班：核实 1 张，存疑 2 张（无主待认领），其余维持登记。
        recon.verify(self.conn, {"volume_ref": VOLUME, "receipt_ref": refs[1], "order_ref": ORDER_A}, "operator")
        recon.dispute(self.conn, {"volume_ref": VOLUME, "receipt_ref": refs[2]}, "operator")
        recon.dispute(self.conn, {"volume_ref": VOLUME, "receipt_ref": refs[3]}, "operator")
        mark = recon.handoff(self.conn, {"volume_ref": VOLUME, "shift": "night"}, "operator")

        # 早班补登签认其中一张无主件。
        recon.claim(self.conn, {"volume_ref": VOLUME, "receipt_ref": refs[2]}, "operator")

        report = recon.handoff_report(self.conn, {"handoff_id": mark["handoff_id"]}, "viewer")
        self.assertEqual(report["at_seq"], mark["at_seq"])
        # 交班时点仍记录两张无主，且不被后来的签认改写。
        self.assertEqual(sorted(report["unclaimed"]), sorted([refs[2], refs[3]]))
        self.assertEqual(report["counts_by_order"], {ORDER_A: 2, ORDER_B: 61})
        self.assertEqual(report["total"], 65)
        # 如今态：被签认的那张（refs[2] = rcpt-002）已不在无主名单。
        current = recon.ledger(self.conn, {"volume_ref": VOLUME}, "viewer")
        self.assertEqual(current["unclaimed"], [refs[3]])
        # 历次交班可枚举，便于中断后定位水位。
        self.assertEqual(len(recon.handoffs(self.conn, {"volume_ref": VOLUME}, "viewer")["handoffs"]), 1)

    def test_rebuild_current_recovers_read_model_from_event_stream(self):
        # 独立数据库，全程用短连接，避免与用例自带的长事务争抢写锁。
        path = Path(self.directory) / "rebuild.sqlite3"
        with transaction(path) as conn:
            refs = register_book(conn)
            recon.verify(conn, {"volume_ref": VOLUME, "receipt_ref": refs[1], "order_ref": ORDER_A}, "operator")
            recon.dispute(conn, {"volume_ref": VOLUME, "receipt_ref": refs[2]}, "operator")
            before = recon.ledger(conn, {"volume_ref": VOLUME}, "viewer")

        # 模拟读模型损坏/丢失：清空物化表，只保留只追加的事件流。
        with connect(path) as conn:
            conn.execute("DELETE FROM recon_current")
            conn.commit()
        with connect(path) as conn:
            with self.assertRaises(BusinessError):
                recon.locate(conn, {"receipt_ref": refs[1]}, "viewer")

        # 中断恢复：仅凭事件流重建当前态。
        with transaction(path) as rebuilt:
            outcome = recon.rebuild_current(rebuilt)
        self.assertEqual(outcome["tracked_receipts"], 65)

        with connect(path) as conn:
            after = recon.ledger(conn, {"volume_ref": VOLUME}, "viewer")
            self.assertEqual(after, before)
            # 重建后交班时点重放依旧可用。
            mark = recon.handoff(conn, {"volume_ref": VOLUME, "shift": "night-2"}, "operator")
            report = recon.handoff_report(conn, {"handoff_id": mark["handoff_id"]}, "viewer")
            self.assertEqual(report["unclaimed"], [refs[2]])

    def test_events_are_append_only_and_keep_full_audit_trail(self):
        refs = register_book(self.conn, delivered_match=2, misfiled=1)
        target = refs[2]
        recon.verify(self.conn, {"volume_ref": VOLUME, "receipt_ref": target, "order_ref": ORDER_A}, "operator")
        recon.dispute(self.conn, {"volume_ref": VOLUME, "receipt_ref": target}, "operator")
        recon.claim(self.conn, {"volume_ref": VOLUME, "receipt_ref": target}, "operator")
        trail = self.conn.execute(
            "SELECT operation, order_ref FROM recon_events WHERE receipt_ref=? ORDER BY seq",
            (target,),
        ).fetchall()
        self.assertEqual(
            [tuple(row) for row in trail],
            [("register", ORDER_B), ("verify", ORDER_A), ("dispute", None), ("claim", None)],
        )
