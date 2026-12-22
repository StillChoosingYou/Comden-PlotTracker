from pathlib import Path

import psycopg
from flask import current_app, g
from psycopg.rows import dict_row

MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"


def get_db():
    if "db" not in g:
        # autocommit: multi-statement writes use `with db.transaction()`.
        # prepare_threshold=None: required by Supabase's transaction pooler.
        g.db = psycopg.connect(
            current_app.config["DATABASE_URL"],
            row_factory=dict_row,
            autocommit=True,
            prepare_threshold=None,
        )
    return g.db


def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, params=()):
    return get_db().execute(sql, params).fetchall()


def one(sql, params=()):
    return get_db().execute(sql, params).fetchone()


def audit(actor_id, table, record_id, action):
    get_db().execute(
        "INSERT INTO audit_log (actor_id, table_name, record_id, action)"
        " VALUES (%s, %s, %s, %s)",
        (actor_id, table, record_id, action),
    )


def migrate():
    for path in sorted(MIGRATIONS.glob("*.sql")):
        get_db().execute(path.read_text(encoding="utf-8"))
