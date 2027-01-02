import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import document_processor as dp  # noqa: E402


class TestRouting(unittest.TestCase):
    def test_invoice_auto_filed_with_fields(self):
        r = dp.route_document({"filename": "a.pdf", "text":
            "INVOICE INV-1042 Amount due $1,250.00 remit to vendor. "
            "Net 30. Due date: 2027-02-01"})
        self.assertEqual(r["category"], "invoice")
        self.assertEqual(r["destination"], "finance/invoices")
        self.assertFalse(r["human_review"])
        self.assertEqual(r["fields"]["invoice_number"], "INV-1042")
        self.assertEqual(r["fields"]["amount_usd"], 1250.00)
        self.assertEqual(r["fields"]["due_date"], "2027-02-01")
        self.assertEqual(r["retention_years"], 7)

    def test_contract_is_confidential(self):
        r = dp.route_document({"filename": "b.pdf", "text":
            "Service agreement, contract terms and conditions, signed by all."})
        self.assertEqual(r["category"], "contract")
        self.assertEqual(r["sensitivity"], "confidential")

    def test_support_attachment_extracts_ticket(self):
        r = dp.route_document({"filename": "c.png", "text":
            "Screenshot of error on ticket TKT-4815, cannot connect."})
        self.assertEqual(r["category"], "support_attachment")
        self.assertEqual(r["fields"]["ticket_number"], "TKT-4815")

    def test_identity_document_quarantined(self):
        r = dp.route_document({"filename": "d.pdf", "text": "Passport copy."})
        self.assertEqual(r["destination"], "quarantine/restricted")
        self.assertTrue(r["human_review"])
        self.assertEqual(r["sensitivity"], "restricted")

    def test_ssn_pattern_overrides_invoice(self):
        # The safety-critical case: sensitive content must win over a
        # confident routine classification.
        r = dp.route_document({"filename": "e.pdf", "text":
            "Invoice INV-2099 amount due $300.00 ref 123-45-6789"})
        self.assertEqual(r["category"], "identity_document")
        self.assertEqual(r["destination"], "quarantine/restricted")
        self.assertTrue(r["fields"]["contains_ssn_pattern"])

    def test_unknown_goes_to_review(self):
        r = dp.route_document({"filename": "f.pdf", "text": "Random note."})
        self.assertEqual(r["category"], "unknown")
        self.assertTrue(r["human_review"])

    def test_weak_match_goes_to_review_not_auto_filed(self):
        r = dp.route_document({"filename": "g.pdf", "text": "subtotal"})
        self.assertEqual(r["destination"], "quarantine/review")
        self.assertTrue(r["human_review"])

    def test_duplicate_detected_in_batch(self):
        doc = {"filename": "h.pdf", "text": "Invoice INV-1 amount due $10 remit to x net 30"}
        results, summary = dp.process_batch([doc, dict(doc, filename="h2.pdf")])
        self.assertEqual(results[1]["category"], "duplicate")
        self.assertEqual(summary["duplicates"], 1)

    def test_largest_amount_is_total(self):
        fields = dp.extract_fields("line $5.00, total $99.99")
        self.assertEqual(fields["amount_usd"], 99.99)

    def test_empty_document_does_not_crash(self):
        r = dp.route_document({})
        self.assertEqual(r["category"], "unknown")

    def test_batch_summary_counts(self):
        docs = [
            {"filename": "1.pdf", "text": "Invoice INV-1 amount due $10 remit to x net 30"},
            {"filename": "2.pdf", "text": "Passport copy"},
            {"filename": "3.pdf", "text": "???"},
        ]
        _, summary = dp.process_batch(docs)
        self.assertEqual(summary["total"], 3)
        self.assertEqual(summary["auto_filed"], 1)
        self.assertEqual(summary["human_review"], 2)
        self.assertEqual(summary["restricted"], 1)

    def test_lambda_handler_s3_event(self):
        event = {"Records": [{"s3": {"object": {"key": "incoming/scan.pdf"}},
                              "text": "Invoice INV-7 amount due $20 remit to y net 30"}]}
        out = dp.lambda_handler(event)
        self.assertEqual(out["statusCode"], 200)
        self.assertEqual(out["results"][0]["category"], "invoice")

    def test_lambda_handler_empty_event(self):
        out = dp.lambda_handler({})
        self.assertEqual(out["summary"]["total"], 0)


if __name__ == "__main__":
    unittest.main()
