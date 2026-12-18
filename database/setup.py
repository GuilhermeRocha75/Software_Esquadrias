"""Prepara a base indicada em DATABASE_URL. Execute com --demo para contas de teste."""
import argparse
import json
import os
from pathlib import Path

import psycopg


ROOT = Path(__file__).parent


def prepare(db):
    db.execute("SELECT pg_advisory_xact_lock(7349201)")
    if not db.execute("SELECT to_regclass('companies')").fetchone()[0]:
        db.execute((ROOT / "schema_v0_3_saas.sql").read_text(encoding="utf-8"))
    if not db.execute("SELECT to_regclass('login_sessions')").fetchone()[0]:
        db.execute((ROOT / "001_login.sql").read_text(encoding="utf-8"))

    if not db.execute("SELECT to_regclass('quotation_documents')").fetchone()[0]:
        db.execute((ROOT / "002_customer_history.sql").read_text(encoding="utf-8"))

    if not db.execute("SELECT to_regclass('ix_quote_customer_history')").fetchone()[0]:
        db.execute((ROOT / "003_customer_address.sql").read_text(encoding="utf-8"))

    db.execute("ALTER TABLE app_users ADD COLUMN IF NOT EXISTS initial_password boolean NOT NULL DEFAULT false")
    db.execute("ALTER TABLE app_users ALTER COLUMN initial_password SET DEFAULT true")


def seed(db, company, username, password_hash, slug=None):
    cid = db.execute("""INSERT INTO companies(legal_name,trade_name,slug) VALUES (%s,%s,%s)
        ON CONFLICT(slug) DO UPDATE SET slug=excluded.slug RETURNING id""",
        (company, company, slug or company.lower())).fetchone()[0]
    if slug == "menster" and username == "adm2":
        db.execute("""UPDATE companies SET legal_name=%s,
            trade_name=CASE WHEN trade_name='Menster' THEN %s ELSE trade_name END
            WHERE id=%s AND legal_name='Menster'""", (company, company, cid))
    default_hash = json.loads((ROOT / "demo_accounts.json").read_text())[0]["password_hash"]
    db.execute("""INSERT INTO company_settings(company_id,settings)
        VALUES (%s,jsonb_build_object('employee_initial_hash',%s::text)) ON CONFLICT(company_id)
        DO UPDATE SET settings=excluded.settings || company_settings.settings""", (cid,default_hash))
    uid = db.execute("""INSERT INTO app_users(name,username,email,password_hash) VALUES (%s,%s,%s,%s)
        ON CONFLICT(username) DO UPDATE SET username=excluded.username RETURNING id""",
        (username, username, username + "@teste.invalid", password_hash)).fetchone()[0]
    db.execute("""INSERT INTO company_memberships(company_id,user_id,role) VALUES (%s,%s,'ADMIN')
        ON CONFLICT(company_id,user_id) DO NOTHING""", (cid, uid))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        prepare(db)
        if args.demo:
            for account in json.loads((ROOT / "demo_accounts.json").read_text()):
                seed(db, **account)
    print("Banco preparado.")
