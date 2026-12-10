"""Business and revision contract for 发谱回执."""
from domain import dispatches
from runtime.errors import BusinessError
from tests.support import BusinessCase


class DispatchesTests(BusinessCase):
    kind = 'dispatches'

    def test_seeded_record_applies_domain_rules(self):
        row = dispatches.inspect(self.conn, {"ref": self.payload["ref"]}, "viewer")
        self.assertEqual(row["status"], "current")
        self.assertEqual(row["revision"], 1)
        for field, expected in {'rank': 1, 'score': 100}.items():
            self.assertEqual(row[field], expected, field)

    def test_dirty_input_domain_branch(self):
        value = dispatches.apply(self.conn, {**self.payload, **{'delivered': False}, "ref": "dirty"}, "operator")
        for field, expected in {'score': 35}.items():
            self.assertEqual(value[field], expected)

    def test_rejects_field_of_wrong_type(self):
        payload = {**self.payload, "ref": "wrong-type", 'request_key': None}
        with self.assertRaises(BusinessError) as failure:
            dispatches.apply(self.conn, payload, "operator")
        self.assertEqual(failure.exception.status, 400)
        self.assertIsNone(dispatches.current(self.conn, "wrong-type"))

    def test_stale_editor_does_not_replace_current_revision(self):
        with self.assertRaises(BusinessError) as failure:
            dispatches.apply(self.conn, self.payload, "operator")
        self.assertEqual(failure.exception.code, "stale_revision")
        self.assertEqual(dispatches.current(self.conn, self.payload["ref"])["revision"], 1)

    def test_revision_chain_retains_source_and_paginates(self):
        ref = self.payload["ref"]
        row = dispatches.apply(self.conn, {**self.payload, "expected_revision": 1, "source": "proof review"}, "operator")
        self.assertEqual((row["revision"], row["prior"], row["source"]), (2, 1, "proof review"))
        history = dispatches.history(self.conn, {"ref": ref, "before_revision": 2, "limit": 1}, "operator")
        self.assertEqual([previous["revision"] for previous in history["revisions"]], [1])
        entries = dispatches.available(self.conn, {"limit": 1}, "viewer")
        self.assertEqual(entries["after"], ref)
        self.assertFalse(dispatches.available(self.conn, {"after": ref}, "viewer")["entries"])

    def test_withdrawal_closes_reference_and_erases_public_fields(self):
        ref = self.payload["ref"]
        result = dispatches.withdraw(self.conn, {"ref": ref, "expected_revision": 1, "reason": "source withdrawn"}, "admin")
        self.assertEqual(result["revision"], 2)
        self.assertEqual(dispatches.inspect(self.conn, {"ref": ref}, "viewer")["status"], "unavailable")
        self.assertEqual(dispatches.available(self.conn, {}, "viewer")["entries"], [])
        with self.assertRaises(BusinessError) as failure:
            dispatches.apply(self.conn, {**self.payload, "expected_revision": 2}, "operator")
        self.assertEqual(failure.exception.code, "withdrawn")

    def test_stale_parent_hides_derived_record(self):
        from domain import requests
        reference = self.payload['requests']
        requests.withdraw(self.conn, {"ref": reference, "expected_revision": 1, "reason": "field correction"}, "admin")
        inspected = dispatches.inspect(self.conn, {"ref": self.payload["ref"]}, "viewer")
        self.assertEqual(inspected, {"ref": self.payload["ref"], "revision": 1, "status": "unavailable"})
        self.assertEqual(dispatches.available(self.conn, {}, "viewer")["entries"], [])

    def test_live_domain_outcome(self):
        from domain import interpretation

        result = interpretation.interpret(self.conn, {'hall': 'hall-river', 'rehearsal': 'r-20261210', 'words': '给我中音谱', 'reference_note': 'Bb4', 'date': '2026-12-10'}, "viewer")
        for field, expected in {'status': 'resolved', 'dictionary': 'alto-cn', 'sounding_note': 'Bb4', 'section': 'alto'}.items():
            self.assertEqual(result[field], expected, field)

    def test_live_dirty_request(self):
        from domain import interpretation

        result = interpretation.interpret(self.conn, {'hall': 'hall-river', 'rehearsal': 'r-20261210', 'words': '不要中音谱', 'date': '2026-12-10'}, "viewer")
        for field, expected in {'status': 'clarify', 'reason': 'negated_request'}.items():
            self.assertEqual(result[field], expected, field)

    def test_source_change_for_live_command(self):
        from domain import interpretation
        from domain.seed import MODULES, samples

        first_name = next(iter(MODULES))
        source = MODULES[first_name]
        reference = samples()[first_name]["ref"]
        source.withdraw(self.conn, {"ref": reference, "expected_revision": 1, "reason": "retracted"}, "admin")
        result = interpretation.interpret(self.conn, {'hall': 'hall-river', 'rehearsal': 'r-20261210', 'words': '给我中音谱', 'reference_note': 'Bb4', 'date': '2026-12-10'}, "viewer")
        self.assertNotEqual(result, {'status': 'resolved', 'dictionary': 'alto-cn', 'sounding_note': 'Bb4', 'section': 'alto'})
        self.assertNotEqual(result['status'], 'resolved')
