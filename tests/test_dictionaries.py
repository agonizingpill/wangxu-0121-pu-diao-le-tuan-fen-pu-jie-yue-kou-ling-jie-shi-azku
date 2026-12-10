"""Business and revision contract for 声部词典."""
from domain import dictionaries
from runtime.errors import BusinessError
from tests.support import BusinessCase


class DictionariesTests(BusinessCase):
    kind = 'dictionaries'

    def test_seeded_record_applies_domain_rules(self):
        row = dictionaries.inspect(self.conn, {"ref": self.payload["ref"]}, "viewer")
        self.assertEqual(row["status"], "current")
        self.assertEqual(row["revision"], 1)
        for field, expected in {'rank': 1, 'score': 95}.items():
            self.assertEqual(row[field], expected, field)

    def test_dirty_input_domain_branch(self):
        with self.assertRaises(BusinessError) as failure:
            dictionaries.apply(self.conn, {**self.payload, **{'transposition': 7}, "ref": "dirty"}, "operator")
        self.assertEqual(failure.exception.code, "domain_rejection")
        self.assertIsNone(dictionaries.current(self.conn, "dirty"))

    def test_rejects_field_of_wrong_type(self):
        payload = {**self.payload, "ref": "wrong-type", 'surface': None}
        with self.assertRaises(BusinessError) as failure:
            dictionaries.apply(self.conn, payload, "operator")
        self.assertEqual(failure.exception.status, 400)
        self.assertIsNone(dictionaries.current(self.conn, "wrong-type"))

    def test_stale_editor_does_not_replace_current_revision(self):
        with self.assertRaises(BusinessError) as failure:
            dictionaries.apply(self.conn, self.payload, "operator")
        self.assertEqual(failure.exception.code, "stale_revision")
        self.assertEqual(dictionaries.current(self.conn, self.payload["ref"])["revision"], 1)

    def test_revision_chain_retains_source_and_paginates(self):
        ref = self.payload["ref"]
        row = dictionaries.apply(self.conn, {**self.payload, "expected_revision": 1, "source": "proof review"}, "operator")
        self.assertEqual((row["revision"], row["prior"], row["source"]), (2, 1, "proof review"))
        history = dictionaries.history(self.conn, {"ref": ref, "before_revision": 2, "limit": 1}, "operator")
        self.assertEqual([previous["revision"] for previous in history["revisions"]], [1])
        entries = dictionaries.available(self.conn, {"limit": 1}, "viewer")
        self.assertEqual(entries["after"], ref)
        self.assertFalse(dictionaries.available(self.conn, {"after": ref}, "viewer")["entries"])

    def test_withdrawal_closes_reference_and_erases_public_fields(self):
        ref = self.payload["ref"]
        result = dictionaries.withdraw(self.conn, {"ref": ref, "expected_revision": 1, "reason": "source withdrawn"}, "admin")
        self.assertEqual(result["revision"], 2)
        self.assertEqual(dictionaries.inspect(self.conn, {"ref": ref}, "viewer")["status"], "unavailable")
        self.assertEqual(dictionaries.available(self.conn, {}, "viewer")["entries"], [])
        with self.assertRaises(BusinessError) as failure:
            dictionaries.apply(self.conn, {**self.payload, "expected_revision": 2}, "operator")
        self.assertEqual(failure.exception.code, "withdrawn")

    def test_stale_parent_hides_derived_record(self):
        from domain import venues
        reference = self.payload['venues']
        venues.withdraw(self.conn, {"ref": reference, "expected_revision": 1, "reason": "field correction"}, "admin")
        inspected = dictionaries.inspect(self.conn, {"ref": self.payload["ref"]}, "viewer")
        self.assertEqual(inspected, {"ref": self.payload["ref"], "revision": 1, "status": "unavailable"})
        self.assertEqual(dictionaries.available(self.conn, {}, "viewer")["entries"], [])
