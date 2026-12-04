import hashlib
import os
import secrets
from uuid import UUID

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, Header, HTTPException, Response
from psycopg.rows import dict_row
from pydantic import BaseModel, Field, StringConstraints
from typing import Annotated

router = APIRouter(prefix="/api/v1")
passwords = PasswordHasher()
dummy_hash = passwords.hash(secrets.token_urlsafe(32))


def connection():
    url = os.getenv("DATABASE_URL")
    if not url:
        raise HTTPException(503, "Configure DATABASE_URL no servidor.")
    try:
        with psycopg.connect(url, row_factory=dict_row, connect_timeout=5) as db:
            yield db
    except psycopg.OperationalError:
        raise HTTPException(503, "Banco de dados indisponível.")


class Credentials(BaseModel):
    username: str = Field(max_length=150)
    password: str = Field(max_length=256)


class Customer(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    phone: str = Field(default="", max_length=100)
    city: str = Field(default="", max_length=200)
    client_code: str = Field(default="", max_length=100)
    document_number: str = Field(default="", max_length=30)


MEMBER = """SELECT m.id, m.company_id, u.username, c.legal_name AS company, m.role
    FROM company_memberships m JOIN companies c ON m.company_id=c.id
    JOIN app_users u ON m.user_id=u.id """
ACTIVE = "m.active AND c.active AND u.active"


def digest(token):
    return hashlib.sha256(token.encode()).digest()


def session(authorization: str = Header(default=""), db=Depends(connection)):
    scheme, _, token = authorization.partition(" ")
    row = None
    if scheme.lower() == "bearer" and token:
        row = db.execute(MEMBER + """ JOIN login_sessions s ON s.membership_id=m.id
            WHERE s.token_digest=%s AND s.expires_at>now() AND """ + ACTIVE, (digest(token),)).fetchone()
    if not row:
        raise HTTPException(401, "Entre novamente.")
    return row


@router.post("/login")
def login(data: Credentials, response: Response, db=Depends(connection)):
    rows = db.execute(MEMBER.replace("m.role", "m.role, u.password_hash") +
                      " WHERE u.username=%s AND " + ACTIVE, (data.username.strip(),)).fetchall()
    try:
        passwords.verify(rows[0]["password_hash"] if rows and rows[0]["password_hash"] else dummy_hash, data.password)
    except VerifyMismatchError:
        raise HTTPException(401, "Usuário ou senha incorretos.")
    if len(rows) != 1:
        raise HTTPException(403, "O login precisa de um vínculo único de empresa ativo.")
    member = rows[0]
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM login_sessions WHERE expires_at<=now()")
    db.execute("INSERT INTO login_sessions VALUES (%s,%s,now()+interval '8 hours')", (digest(token), member["id"]))
    response.headers["Cache-Control"] = "no-store"
    return {"token": token}


@router.get("/session")
def current(member=Depends(session)):
    return member


@router.delete("/session", status_code=204)
def logout(authorization: str = Header(), member=Depends(session), db=Depends(connection)):
    db.execute("DELETE FROM login_sessions WHERE token_digest=%s", (digest(authorization.split()[1]),))


COLUMNS = "id,name,phone,city,client_code,document_number"


@router.get("/customers")
def customers(member=Depends(session), db=Depends(connection)):
    return db.execute(f"SELECT {COLUMNS} FROM customers WHERE company_id=%s ORDER BY name,id",
                      (member["company_id"],)).fetchall()


def writer(member=Depends(session)):
    if member["role"] not in ("ADMIN", "OWNER", "SALES"):
        raise HTTPException(403, "Sem permissão para alterar clientes.")
    return member


def found(row):
    if not row:
        raise HTTPException(404, "Cliente não encontrado.")
    return row


@router.get("/customers/{customer_id}")
def customer(customer_id: UUID, member=Depends(session), db=Depends(connection)):
    return found(db.execute(f"SELECT {COLUMNS} FROM customers WHERE company_id=%s AND id=%s",
                            (member["company_id"], customer_id)).fetchone())


@router.post("/customers", status_code=201)
def create(data: Customer, member=Depends(writer), db=Depends(connection)):
    return db.execute(f"""INSERT INTO customers(company_id,name,phone,city,client_code,document_number)
        VALUES (%s,%s,%s,%s,%s,%s) RETURNING {COLUMNS}""",
        (member["company_id"], data.name, data.phone, data.city, data.client_code, data.document_number)).fetchone()


@router.put("/customers/{customer_id}")
def update(customer_id: UUID, data: Customer, member=Depends(writer), db=Depends(connection)):
    return found(db.execute(f"""UPDATE customers SET name=%s,phone=%s,city=%s,client_code=%s,document_number=%s
        WHERE company_id=%s AND id=%s RETURNING {COLUMNS}""",
        (data.name, data.phone, data.city, data.client_code, data.document_number, member["company_id"], customer_id)).fetchone())


@router.delete("/customers/{customer_id}", status_code=204)
def remove(customer_id: UUID, member=Depends(writer), db=Depends(connection)):
    try:
        found(db.execute("DELETE FROM customers WHERE company_id=%s AND id=%s RETURNING id",
                         (member["company_id"], customer_id)).fetchone())
    except psycopg.errors.ForeignKeyViolation:
        raise HTTPException(409, "Cliente vinculado a uma obra.")
