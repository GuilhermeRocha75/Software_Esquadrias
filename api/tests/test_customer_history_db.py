"""Set TEST_DATABASE_URL to run against an isolated schema in PostgreSQL."""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from argon2 import PasswordHasher
from api.app.main import app
from database.setup import prepare, seed, ROOT
import json


@unittest.skipUnless(
    os.getenv("TEST_DATABASE_URL"), "Requires PostgreSQL TEST_DATABASE_URL"
)
class CompanyHistoryTests(unittest.TestCase):
    def setUp(self):
        schema = sql.Identifier("test_" + uuid4().hex)
        admin = psycopg.connect(os.environ["TEST_DATABASE_URL"], autocommit=True)
        self.addCleanup(admin.close)
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        self.addCleanup(admin.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(schema))
        url = make_conninfo(
            os.environ["TEST_DATABASE_URL"],
            options="-csearch_path=" + schema.as_string(admin),
        )
        env = patch.dict(os.environ, DATABASE_URL=url)
        env.start()
        self.addCleanup(env.stop)
        accounts = json.loads((ROOT / "demo_accounts.json").read_text())
        self.credentials = []
        with psycopg.connect(url) as db:
            prepare(db)
            for account in accounts:
                secret = uuid4().hex
                account["password_hash"] = PasswordHasher().hash(secret)
                self.credentials.append((account["username"], secret))
                seed(db, **account)
        self.api = TestClient(app)
        self.addCleanup(self.api.close)

    def test_platform_and_company_permissions(self):
        def sign_in(credentials):
            response = self.api.post("/api/v1/login", json=dict(zip(("username","password"), credentials)))
            self.assertEqual(response.status_code, 200, response.text)
            return {"Authorization": "Bearer " + response.json()["token"]}

        with psycopg.connect(os.environ["DATABASE_URL"]) as db:
            db.execute("UPDATE app_users SET platform_role='PLATFORM_ADMIN' WHERE username=%s",
                       (self.credentials[0][0],))
        master, local = map(sign_in, self.credentials)
        session = self.api.get("/api/v1/session", headers=local).json()
        self.assertTrue(session["initial_password"])
        path = "/api/v1/platform/companies/" + session["company_id"]
        self.assertEqual(self.api.put(path, headers=local, json={"active":False}).status_code,403)
        self.assertEqual(self.api.put(path, headers=master, json={"active":False}).status_code,204)
        self.assertEqual(self.api.get("/api/v1/session", headers=local).status_code,401)
        self.assertEqual(self.api.put(path, headers=master, json={"active":True}).status_code,204)
        self.assertEqual(self.api.get("/api/v1/session", headers=local).status_code,401)
        local = sign_in(self.credentials[1])
        self.assertEqual(self.api.put("/api/v1/profile/password", headers=local,
            json={"current":self.credentials[1][1],"password":uuid4().hex}).status_code,204)
        self.assertFalse(self.api.get("/api/v1/session",headers=local).json()["initial_password"])

    def test_quote_without_project_and_customer_contact(self):
        username, password = self.credentials[0]
        token = self.api.post("/api/v1/login", json={"username": username, "password": password}).json()["token"]
        headers = {"Authorization": "Bearer " + token}
        contact = dict(name="Teste", email="a@example.org", street_address="Rua A", city="Esteio",
                       uf="RS", customer_notes="Ligar pela manhã")
        customer = self.api.post("/api/v1/customers", headers=headers, json=contact)
        self.assertEqual(customer.status_code, 201, customer.text)
        for key, value in contact.items():
            self.assertEqual(customer.json()[key], value)
        cid = customer.json()["id"]
        draft = dict(customer_id=cid, quote={}, items=[], creation_key=str(uuid4()))
        response = self.api.post("/api/v1/quotations", headers=headers, json=draft)
        self.assertEqual(response.status_code, 200, response.text)
        saved = response.json()
        self.assertEqual(saved["workCode"], "")
        draft.update(quotation_id=saved["quotationId"], version=saved["version"],
                     quote=dict(project="Reforma", workAddress="Rua B", workCity="Canoas",
                                workUf="RS", technician="Ana"))
        updated = self.api.post("/api/v1/quotations", headers=headers, json=draft)
        self.assertEqual(updated.status_code, 200, updated.text)
        versions = self.api.get(f"/api/v1/customers/{cid}/history", headers=headers).json()
        self.assertEqual([v["project"] for v in versions], ["Reforma", ""])
        latest = self.api.get("/api/v1/quotation-versions/" + updated.json()["versionId"], headers=headers)
        self.assertEqual(latest.json()["snapshot"]["quote"]["technician"], "Ana")

    def test_company_sequences_and_access(self):
        clients = []
        for username, password in self.credentials:
            login = self.api.post(
                "/api/v1/login", json=dict(username=username, password=password)
            )
            auth = {"Authorization": "Bearer " + login.json()["token"]}
            response = self.api.post(
                "/api/v1/customers",
                headers=auth,
                json={"name": "Teste", "client_code": "999"},
            )
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.json()["client_code"], "1")
            draft = {
                "customer_id": response.json()["id"],
                "quote": {"project": "Obra teste"},
                "items": [],
                "creation_key": str(uuid4()),
            }

            def save():
                result = self.api.post("/api/v1/quotations", headers=auth, json=draft)
                self.assertEqual(result.status_code, 200, result.text)
                return result.json()

            first = save()
            self.assertEqual(first["number"], "1")
            self.assertEqual(first, save())
            draft.pop("creation_key")
            with ThreadPoolExecutor(max_workers=3) as pool:
                numbers = [r["number"] for r in pool.map(lambda _: save(), range(3))]
            self.assertEqual(set(numbers), {"2", "3", "4"})
            clients.append((auth, draft, first))
        a, draft, first = clients[0]
        b = clients[1][0]
        self.assertEqual(
            self.api.get(
                "/api/v1/customers/" + draft["customer_id"] + "/history", headers=b
            ).status_code,
            404,
        )
        self.assertEqual(
            self.api.get(
                "/api/v1/quotation-versions/" + first["versionId"], headers=b
            ).status_code,
            404,
        )
        draft.update(
            quotation_id=first["quotationId"],
            version=1,
            quote={"project": "Obra teste", "notes": "Alterado"},
        )
        self.assertEqual(
            self.api.post("/api/v1/quotations", headers=a, json=draft).json()[
                "version"
            ],
            2,
        )
        self.assertEqual(
            self.api.post("/api/v1/quotations", headers=a, json=draft).status_code, 409
        )
