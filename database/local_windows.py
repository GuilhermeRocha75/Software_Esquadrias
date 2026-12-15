"""Provisionamento exclusivo da base de testes local."""
import getpass
import json
import os
import sys

import psycopg
from psycopg import sql
from setup import ROOT, prepare, seed

ROLE = "esquadrias_demo_app"
DATABASE = "esquadrias_demo"


def initialize(port, password):
    local = dict(host="127.0.0.1", port=port, connect_timeout=5)
    app = dict(**local, user=ROLE, password=password, dbname=DATABASE)
    try:
        conn = psycopg.connect(**app)
    except psycopg.OperationalError:
        if psycopg.pq.PGconn.ping(f"host=127.0.0.1 port={port} connect_timeout=3".encode()) != psycopg.pq.Ping.OK:
            sys.exit(f"PostgreSQL indisponivel na porta {port}. Instale ou inicie o servidor PostgreSQL do Windows.")
        admin_password = getpass.getpass("Senha do usuario postgres definida no instalador: ")
        with psycopg.connect(**local, user="postgres", password=admin_password,
                             dbname="postgres", autocommit=True) as admin:
            admin.execute("SELECT pg_advisory_lock(7349202)")
            owner = admin.execute("SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=%s",
                                  (DATABASE,)).fetchone()
            if owner and owner[0] != ROLE:
                sys.exit("Ja existe uma base esquadrias_demo com outro proprietario. Confira a base antes de continuar.")
            if not admin.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (ROLE,)).fetchone():
                admin.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier(ROLE), sql.Literal(password)))
            if not owner:
                admin.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(sql.Identifier(DATABASE), sql.Identifier(ROLE)))
        conn = psycopg.connect(**app)
    with conn:
        if conn.execute("SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=current_database()").fetchone()[0] != ROLE:
            sys.exit("Proprietario inesperado na base local de testes.")
        prepare(conn)
        for account in json.loads((ROOT / "demo_accounts.json").read_text()):
            seed(conn, **account)


if __name__ == "__main__":
    try:
        initialize(int(os.getenv("ESQUADRIAS_PG_PORT", "5432")), os.environ["ESQUADRIAS_LOCAL_PASSWORD"])
    except psycopg.Error as exc:
        sys.exit(f"Falha ao preparar PostgreSQL: {exc}")
    print("PostgreSQL local pronto.")
