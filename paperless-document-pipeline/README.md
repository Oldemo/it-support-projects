# Paperless Document Pipeline (AWS)

A paperless office intake pipeline: scanned documents land in S3, a Lambda
classifies and routes them, and anything sensitive, duplicated, or
unrecognised is quarantined for a human instead of being filed silently.

Built following The Cloud Bootcamp program ("The Paperless Challenge");
this is my own implementation — own design, naming, and code, no course
material reproduced. Honest framing: lab project. The classification logic
is tested locally on synthetic documents; the Terraform is validated but
not deployed to a live account.

## Architecture

```
Scanner / user upload
        |
        v
S3 incoming bucket ----ObjectCreated----> Lambda processor
                                              |
                          +-------------------+-------------------+
                          v                   v                   v
                   S3 processed        S3 quarantine       DynamoDB
                   (by category        (restricted /       metadata
                    prefix)             duplicates /        per document
                                        review)
                                              |
                          failures -> SQS DLQ + CloudWatch alarms -> SNS email
```

- **Three buckets, three trust levels.** `incoming` triggers processing,
  `processed` holds auto-filed routine documents, `quarantine` holds
  sensitive/duplicate/unknown documents under a stricter access policy.
  All buckets: public access blocked, versioning on, encrypted at rest.
  Quarantine expires by lifecycle rule so forgotten sensitive scans age out.
- **Classification with a confidence floor.** Ordered keyword rules
  (identity documents first, then invoice, contract, support attachment,
  receipt). One keyword is only a hint and goes to human review; two or
  more independent signals file automatically.
- **Safety override.** An SSN-shaped pattern anywhere in the text forces
  `quarantine/restricted` even if the document otherwise looks like a
  routine invoice — a mis-filed invoice is an annoyance, a mis-filed
  passport scan in a shared folder is a security incident.
- **Field extraction.** Invoice number, ticket number, total amount
  (largest `$` figure), and due date are extracted into DynamoDB metadata,
  so "where did INV-1042 go?" is a query, not a bucket listing.
- **Duplicate detection.** Normalised-content SHA-256 hash; the second copy
  is quarantined with a pointer to the first.
- **Failure visibility.** Lambda dead-letter queue (14-day retention) plus
  CloudWatch alarms on Lambda errors and DLQ depth, notified via SNS —
  a silent backlog of unfiled documents is the failure mode to avoid.
- **Least-privilege Lambda role:** read incoming, write processed and
  quarantine, `PutItem` on the metadata table, send to its DLQ. Nothing else.

## Categories

| Category | Destination | Sensitivity | Retention | Review |
|---|---|---|---|---|
| Identity document | `quarantine/restricted` | restricted | 1 yr | Always |
| Invoice | `finance/invoices` | internal | 7 yrs | No |
| Contract | `legal/contracts` | confidential | 7 yrs | No |
| Support attachment | `support/attachments` | internal | 1 yr | No |
| Receipt | `finance/receipts` | internal | 7 yrs | No |
| Duplicate / unknown / weak match | `quarantine/...` | internal | — | Always |

## Usage

Run the classifier locally (no AWS needed):

```bash
python3 scripts/document_processor.py sample-data/documents.json
python3 scripts/document_processor.py sample-data/documents.json --json
python3 -m unittest discover -s tests
```

Exit code is `1` when documents are waiting for human review, so a
scheduler can react without parsing output.

Deploy the AWS side:

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # set alert_email
terraform init
terraform plan
terraform apply
```

Then upload a document to the incoming bucket; confirm the SNS email
subscription so failure alerts actually arrive.

## Sample run

8 synthetic documents: 4 auto-filed (invoice, contract, support
attachment, receipt), 4 held for human review — a passport scan
(restricted), an exact duplicate of the invoice, an unrecognisable note,
and an invoice containing an SSN-shaped reference (restricted override).

## Validation

- Python compile passed; **13/13 unit tests passed**, including the
  SSN-override and weak-match-to-review safety cases.
- Sample batch run live (above).
- `terraform fmt -check` and `terraform validate` passed
  (Terraform 1.9.8). Not deployed.

## Skills demonstrated

AWS S3 event-driven design, Lambda, DynamoDB, SQS dead-letter queues,
CloudWatch alarms + SNS, IAM least privilege, Terraform, Python
classification/extraction logic with unit tests, data-sensitivity handling
and retention thinking, troubleshooting playbook
(`docs/troubleshooting.md`).

## What I'd improve next

- Real OCR (Amazon Textract) feeding the text layer instead of an export.
- Cross-batch duplicate checks against the DynamoDB hash index.
- Per-category retention lifecycle rules on the processed bucket.
- A small review UI for the quarantine queue with approve/re-file actions.
