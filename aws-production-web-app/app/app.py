"""Tiny notes app for the AWS production-web-app lab.

The interesting parts for support work:
- DB credentials are fetched from AWS Secrets Manager at startup using the
  EC2 instance role (no keys on disk, nothing hardcoded).
- /health actually checks the database, so "app up but DB down" is visible.
"""

import json
import os

import boto3
import psycopg2
from flask import Flask, jsonify, redirect, render_template_string, request

SECRET_ID = os.environ["DB_SECRET_ID"]
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")

app = Flask(__name__)


def load_db_credentials() -> dict:
    """Fetch DB credentials from Secrets Manager via the instance role."""
    client = boto3.client("secretsmanager", region_name=AWS_REGION)
    response = client.get_secret_value(SecretId=SECRET_ID)
    return json.loads(response["SecretString"])


# Loaded once at startup; restart the service to pick up a rotated secret.
DB_CREDS = load_db_credentials()


def db_connection():
    return psycopg2.connect(
        host=DB_CREDS["host"],
        port=DB_CREDS.get("port", 5432),
        dbname=DB_CREDS["dbname"],
        user=DB_CREDS["username"],
        password=DB_CREDS["password"],
        connect_timeout=5,
    )


def ensure_schema() -> None:
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS notes (
                    id SERIAL PRIMARY KEY,
                    body TEXT NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
        conn.commit()


PAGE = """
<!doctype html>
<title>Lab Notes</title>
<h1>Lab Notes</h1>
<form method="post" action="/notes">
  <input name="body" placeholder="Write a note" required>
  <button type="submit">Add</button>
</form>
<ul>
  {% for note in notes %}
    <li>{{ note[1] }} <small>({{ note[2] }})</small></li>
  {% endfor %}
</ul>
"""


@app.get("/health")
def health():
    try:
        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        return jsonify(status="ok", database="reachable")
    except Exception as exc:  # surfaced, not hidden: this is a health check
        return jsonify(status="degraded", database="unreachable",
                       error=str(exc)), 503


@app.get("/")
def index():
    with db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, body, created_at FROM notes ORDER BY id DESC"
            )
            notes = cur.fetchall()
    return render_template_string(PAGE, notes=notes)


@app.post("/notes")
def add_note():
    body = request.form.get("body", "").strip()
    if body:
        with db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO notes (body) VALUES (%s)", (body,))
            conn.commit()
    return redirect("/")


if __name__ == "__main__":
    ensure_schema()
    # Bound to loopback only; nginx reverse-proxies port 80 to here.
    app.run(host="127.0.0.1", port=5000)
