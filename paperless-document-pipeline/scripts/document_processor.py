#!/usr/bin/env python3
"""Paperless document intake: classify, extract, and route scanned documents.

Own implementation built following The Cloud Bootcamp program. No course
material is reproduced here.

Design rule: automation sorts the routine paperwork, but anything sensitive
or unrecognised goes to a human-review quarantine instead of being filed
silently. A mis-filed invoice is an annoyance; a mis-filed passport scan
sitting in a shared folder is a security incident.

Input is an exported list of documents (filename + OCR/text layer), so the
logic can be tested without a live S3 bucket or OCR service. In AWS the
same code runs as a Lambda behind an S3 upload notification (see terraform/).
"""

import argparse
import hashlib
import json
import re
import sys

# Ordered rules: the first matching category wins, and sensitive identity
# documents are checked first so they can never fall through to a shared
# destination because they also happen to contain the word "invoice".
RULES = [
    {
        "category": "identity_document",
        "keywords": ["passport", "driver's license", "drivers license",
                     "social security", "birth certificate"],
        "destination": "quarantine/restricted",
        "sensitivity": "restricted",
        "retention_years": 1,
        "human_review": True,
    },
    {
        "category": "invoice",
        "keywords": ["invoice", "amount due", "remit to", "net 30"],
        "destination": "finance/invoices",
        "sensitivity": "internal",
        "retention_years": 7,
        "human_review": False,
    },
    {
        "category": "contract",
        "keywords": ["agreement", "contract", "terms and conditions",
                     "signed by"],
        "destination": "legal/contracts",
        "sensitivity": "confidential",
        "retention_years": 7,
        "human_review": False,
    },
    {
        "category": "support_attachment",
        "keywords": ["error", "screenshot", "ticket", "blue screen",
                     "cannot connect"],
        "destination": "support/attachments",
        "sensitivity": "internal",
        "retention_years": 1,
        "human_review": False,
    },
    {
        "category": "receipt",
        "keywords": ["receipt", "thank you for your purchase", "subtotal"],
        "destination": "finance/receipts",
        "sensitivity": "internal",
        "retention_years": 7,
        "human_review": False,
    },
]

SSN_PATTERN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
INVOICE_NO = re.compile(r"\bINV-\d{4,}\b", re.IGNORECASE)
TICKET_NO = re.compile(r"\bTKT-\d{3,}\b", re.IGNORECASE)
AMOUNT = re.compile(r"\$\s?(\d{1,3}(?:,\d{3})*(?:\.\d{2})?)")
DUE_DATE = re.compile(r"due(?: date)?[:\s]+(\d{4}-\d{2}-\d{2})", re.IGNORECASE)

# Below this confidence a document is quarantined for a human to file,
# even if a category technically matched.
MIN_CONFIDENCE = 0.5


def content_hash(text):
    """Stable hash of normalised text, used for duplicate detection."""
    normalised = " ".join(text.lower().split())
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def extract_fields(text):
    """Pull the fields a support/finance team actually searches by."""
    fields = {}
    invoice = INVOICE_NO.search(text)
    if invoice:
        fields["invoice_number"] = invoice.group(0).upper()
    ticket = TICKET_NO.search(text)
    if ticket:
        fields["ticket_number"] = ticket.group(0).upper()
    amounts = AMOUNT.findall(text)
    if amounts:
        # Largest amount is the total on invoices/receipts, not a line item.
        fields["amount_usd"] = max(float(a.replace(",", "")) for a in amounts)
    due = DUE_DATE.search(text)
    if due:
        fields["due_date"] = due.group(1)
    fields["contains_ssn_pattern"] = bool(SSN_PATTERN.search(text))
    return fields


def classify(filename, text):
    """Return (rule, confidence, matched_keywords) for a document."""
    haystack = f"{filename} {text}".lower()
    best_rule, best_matches = None, []
    for rule in RULES:
        matches = [kw for kw in rule["keywords"] if kw in haystack]
        if matches and best_rule is None:
            # Rules are ordered by risk, so keep the first (riskiest) match
            # rather than the one with the most keyword hits.
            best_rule, best_matches = rule, matches
            break
    if best_rule is None:
        return None, 0.0, []
    # One keyword is only a hint (below MIN_CONFIDENCE, so a human checks
    # it); two or more independent signals file automatically.
    confidence = min(0.15 + 0.3 * len(best_matches), 1.0)
    return best_rule, confidence, best_matches


def route_document(document, seen_hashes=None):
    """Decide where one document goes. Never raises on odd input."""
    filename = str(document.get("filename", "unnamed"))
    text = str(document.get("text", ""))
    fields = extract_fields(text)
    rule, confidence, matches = classify(filename, text)

    digest = content_hash(text) if text.strip() else None
    duplicate_of = None
    if seen_hashes is not None and digest:
        duplicate_of = seen_hashes.get(digest)
        if duplicate_of is None:
            seen_hashes[digest] = filename

    if duplicate_of:
        category, destination = "duplicate", "quarantine/duplicates"
        sensitivity, retention, review = "internal", 0, True
        reason = f"Same content as {duplicate_of}; keep one copy."
    elif fields["contains_ssn_pattern"] or (rule and rule["category"] == "identity_document"):
        # An SSN pattern overrides every other signal, including a
        # confident invoice match.
        category, destination = "identity_document", "quarantine/restricted"
        sensitivity, retention, review = "restricted", 1, True
        reason = "Sensitive identity content; human review before filing."
        confidence = max(confidence, 0.9)
    elif rule is None:
        category, destination = "unknown", "quarantine/review"
        sensitivity, retention, review = "internal", 1, True
        reason = "No category matched; a human should file this."
    elif confidence < MIN_CONFIDENCE:
        category, destination = rule["category"], "quarantine/review"
        sensitivity = rule["sensitivity"]
        retention, review = rule["retention_years"], True
        reason = f"Only weak evidence ({', '.join(matches)}); verify first."
    else:
        category, destination = rule["category"], rule["destination"]
        sensitivity = rule["sensitivity"]
        retention, review = rule["retention_years"], rule["human_review"]
        reason = f"Matched: {', '.join(matches)}."

    return {
        "filename": filename,
        "category": category,
        "destination": destination,
        "sensitivity": sensitivity,
        "retention_years": retention,
        "human_review": review,
        "confidence": round(confidence, 2),
        "fields": fields,
        "reason": reason,
    }


def process_batch(documents):
    """Route a batch, detecting duplicates within the batch."""
    seen = {}
    results = [route_document(doc, seen) for doc in documents]
    summary = {
        "total": len(results),
        "auto_filed": sum(1 for r in results if not r["human_review"]),
        "human_review": sum(1 for r in results if r["human_review"]),
        "restricted": sum(1 for r in results if r["sensitivity"] == "restricted"),
        "duplicates": sum(1 for r in results if r["category"] == "duplicate"),
    }
    return results, summary


def lambda_handler(event, context=None):
    """AWS entry point: an S3 upload notification triggers classification.

    The OCR/text layer is supplied by the upstream extraction step; here we
    route on the object key so the handler stays testable without AWS.
    """
    records = event.get("Records", []) if isinstance(event, dict) else []
    documents = []
    for record in records:
        key = record.get("s3", {}).get("object", {}).get("key", "unnamed")
        documents.append({"filename": key, "text": record.get("text", "")})
    results, summary = process_batch(documents)
    return {"statusCode": 200, "summary": summary, "results": results}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", help="JSON file: list of {filename, text}")
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args(argv)

    try:
        with open(args.input, encoding="utf-8") as handle:
            documents = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read {args.input}: {exc}", file=sys.stderr)
        return 2
    if not isinstance(documents, list):
        print("error: input must be a JSON list of documents", file=sys.stderr)
        return 2

    results, summary = process_batch(documents)
    if args.json:
        print(json.dumps({"summary": summary, "results": results}, indent=2))
    else:
        for r in results:
            flag = "REVIEW" if r["human_review"] else "filed "
            print(f"[{flag}] {r['filename']} -> {r['destination']} "
                  f"({r['category']}, {r['sensitivity']}, "
                  f"confidence {r['confidence']:.2f}) {r['reason']}")
        print(f"\n{summary['total']} documents: {summary['auto_filed']} "
              f"auto-filed, {summary['human_review']} for human review "
              f"({summary['restricted']} restricted, "
              f"{summary['duplicates']} duplicates)")
    # Exit 1 when a human has work waiting, so a scheduler can react.
    return 1 if summary["human_review"] else 0


if __name__ == "__main__":
    sys.exit(main())
