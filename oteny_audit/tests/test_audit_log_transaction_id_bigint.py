# test_audit_log_transaction_id_bigint.py
#
# Coverage for the 64-bit transaction id (19.0.1.598).
#
# `transaction_id` holds the PostgreSQL transaction number (`txid_current()`), a 64-bit
# counter that only grows. Declared as `fields.Integer` it was an `int4` column, and on
# 2026-09-12 production passed 2,147,483,647: every audit insert failed with
# `integer out of range`, and because the audit row is written inside the business
# transaction, every create and write in the system failed with it (white screen).
#
# A fresh test database never reaches that number, which is why no test caught it. These
# tests therefore pin the column type itself and store a number above 2^31 by hand.
from odoo.tests import TransactionCase, tagged

# A value that does not fit in int4 (2^31 - 1 = 2,147,483,647).
_BEYOND_INT4 = 2**31 + 4242


@tagged("oteny_audit", "post_install", "-at_install")
class TestAuditLogTransactionIdBigint(TransactionCase):
    def _column_type(self, table):
        self.env.cr.execute(
            """
            SELECT udt_name FROM information_schema.columns
            WHERE table_schema = current_schema()
              AND table_name = %s AND column_name = 'transaction_id'
            """,
            (table,),
        )
        return self.env.cr.fetchone()[0]

    def test_the_columns_are_64_bit(self):
        """The field type alone must give a fresh install the wide column."""
        self.assertEqual(self._column_type("oteny_audit_log"), "int8")
        self.assertEqual(self._column_type("oteny_audit_log_ref"), "int8")

    def test_a_transaction_number_beyond_int4_is_stored_and_grouped(self):
        """The production failure, replayed: a number above 2^31 must round-trip through the
        log, the ref and the aggregated view."""
        log = (
            self.env["oteny.audit.log"]
            .sudo()
            .create(
                {
                    "model_name": "res.partner",
                    "record_id": 424242,
                    "record_display_name": "Probe",
                    "field_name": "name",
                    "change_type": "u",
                    "old_value": "before",
                    "new_value": "after",
                    "transaction_id": _BEYOND_INT4,
                }
            )
        )
        ref = (
            self.env["oteny.audit.log.ref"]
            .sudo()
            .create(
                {
                    "audit_log_id": log.id,
                    "target_model_name": "res.partner",
                    "target_record_id": 424242,
                    "is_direct": True,
                    "transaction_id": _BEYOND_INT4,
                }
            )
        )
        self.assertEqual(log.transaction_id, _BEYOND_INT4)
        self.assertEqual(ref.transaction_id, _BEYOND_INT4)

        aggregated = (
            self.env["oteny.audit.log.aggregated"]
            .sudo()
            .search([("transaction_id", "=", _BEYOND_INT4)])
        )
        self.assertTrue(aggregated, "the aggregated view must group on the wide number")
        self.assertEqual(aggregated.mapped("audit_log_id"), log)
