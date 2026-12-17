"""Provisiona exclusivamente uma base nova. Credenciais são lidas do terminal."""
import getpass
import os

import psycopg
from argon2 import PasswordHasher
from setup import prepare


def initialize():
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        prepare(db)
        if db.execute("SELECT EXISTS(SELECT FROM companies) OR EXISTS(SELECT FROM app_users)").fetchone()[0]:
            raise SystemExit("Base já possui empresas ou usuários. Nenhuma conta foi alterada.")
        for company, platform_role in [("Meister", "PLATFORM_ADMIN"), ("Feister", "USER")]:
            slug = company.lower()
            login = "adm@" + slug
            password = getpass.getpass("Senha inicial de " + login + ": ")
            if len(password) < 4 or password != getpass.getpass("Confirme a senha: "):
                raise SystemExit("Senhas inválidas ou diferentes. Nenhuma conta foi criada.")
            company_id = db.execute("INSERT INTO companies(legal_name,trade_name,slug) VALUES (%s,%s,%s) RETURNING id",
                                    (company, company, slug)).fetchone()[0]
            user_id = db.execute("""INSERT INTO app_users(name,username,email,password_hash,platform_role)
                VALUES (%s,%s,%s,%s,%s) RETURNING id""", ("Administrador " + company, login, login + ".invalid",
                PasswordHasher().hash(password), platform_role)).fetchone()[0]
            db.execute("INSERT INTO company_memberships(company_id,user_id,role) VALUES (%s,%s,'ADMIN')",
                       (company_id, user_id))
    print("Meister e Feister cadastradas.")


if __name__ == "__main__":
    initialize()
