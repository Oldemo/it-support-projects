# Paperless Pipeline — Troubleshooting Playbook

## "I uploaded a document and nothing happened"
1. Confirm the object actually landed in the **incoming** bucket (right
   bucket, upload completed — a 0-byte object means the scan failed).
2. Check the Lambda's CloudWatch log group for an invocation at that time.
   No invocation → the S3 notification or Lambda permission is broken.
   Invocation with an error → read the first error line, not the last.
3. Check the DLQ: failed events wait there for 14 days instead of being
   silently dropped. The DLQ alarm should have emailed you.

## "A document was filed in the wrong place"
1. Look up its metadata item in DynamoDB: category, confidence, matched
   keywords, and the reason string explain the decision.
2. Reproduce locally with the same filename/text before changing rules:
   `python3 scripts/document_processor.py sample-data/documents.json`
3. Fix the rule, add a unit test with the sanitised text, then re-file the
   document by hand. Never hand-edit one routing decision in production —
   the next identical document would repeat the mistake.

## "A sensitive document ended up in processed/"
Treat it as a security incident, not a filing error:
1. Move it to quarantine immediately and note who had access to the
   processed prefix in the window it sat there.
2. Check versioning/access logs for downloads.
3. Find why the sensitive check missed (new document type? OCR mangled the
   keyword?) and add that pattern plus a regression test. The SSN-pattern
   override exists because keyword-only detection is not enough.

## "Everything is going to quarantine/review"
Usually OCR quality, not the rules: if the text layer is empty or garbled,
no keywords match and the pipeline correctly refuses to guess. Check the
extracted text of a few quarantined items before loosening thresholds —
lowering `MIN_CONFIDENCE` to make the queue shrink trades a visible
backlog for invisible mis-filing.

## "Duplicates keep appearing"
Duplicate detection hashes normalised text within a batch. The same scan
uploaded on different days is not caught by the in-memory set — in
production, check the content hash against the DynamoDB metadata table
before filing. Near-duplicates (re-scanned, slightly different OCR) need
fuzzy matching and a human decision; exact-hash is the safe first step.

## Cost / cleanup notes
- DynamoDB is on-demand; S3 and Lambda cost is per document and small at
  office volumes. The expensive mistake is retention: quarantine expires
  by lifecycle rule, processed documents need a retention policy per
  category (invoices/contracts 7 years in this design).
- Teardown: empty the buckets (versioning means deleting current versions
  is not enough), then `terraform destroy`.
