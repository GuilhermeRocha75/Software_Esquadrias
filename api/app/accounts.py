import hashlib
import os
import secrets
from uuid import UUID

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, Header, HTTPException, Response
from psycopg.rows import dict_row
from pydantic import BaseModel, Field, StringConstraints, field_validator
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
    email: str = Field(default="", max_length=254, pattern=r"^$|^[^@\s]+@[^@\s]+\.[^@\s]+$")
    street_address: str = Field(default="", max_length=300)
    uf: str = Field(default="", pattern=r"^(|AC|AL|AP|AM|BA|CE|DF|ES|GO|MA|MT|MS|MG|PA|PB|PR|PE|PI|RJ|RN|RS|RO|RR|SC|SP|SE|TO)$")
    customer_notes: str = Field(default="", max_length=3000)
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    phone: str = Field(default="", max_length=100)
    city: str = Field(default="", max_length=200)
    client_code: str = Field(default="", max_length=100)
    document_number: str = Field(default="", max_length=30)


MEMBER = """SELECT m.id, m.company_id, m.user_id, c.slug, u.platform_role, u.initial_password, u.name, u.username, c.legal_name AS company, m.role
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
    username = data.username.strip().lower()
    rows = db.execute(MEMBER.replace("m.role", "m.role, u.password_hash") +
                      """ WHERE (u.username=%s OR (position('@' in u.username)=0 AND
                      u.username || '@' || c.slug=%s)) AND """ + ACTIVE,
                      (username, username)).fetchall()
    if username == "adm2" and len(rows) > 1:
        # O administrador de demonstração usa o mesmo vínculo de adm2@menster.
        rows = [row for row in rows if row["slug"] == "menster"]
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


COLUMNS = "id,name,phone,city,client_code,document_number,legacy_code,email,street_address,uf,customer_notes"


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
    code = db.execute("UPDATE companies SET next_customer=next_customer+1 WHERE id=%s RETURNING next_customer",
                      (member["company_id"],)).fetchone()["next_customer"]
    return db.execute(f"""INSERT INTO customers(company_id,name,phone,city,client_code,document_number,email,street_address,uf,customer_notes)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {COLUMNS}""",
        (member["company_id"], data.name, data.phone, data.city, str(code), data.document_number,data.email,data.street_address,data.uf,data.customer_notes)).fetchone()


@router.put("/customers/{customer_id}")
def update(customer_id: UUID, data: Customer, member=Depends(writer), db=Depends(connection)):
    return found(db.execute(f"""UPDATE customers SET name=%s,phone=%s,city=%s,document_number=%s,
        email=coalesce(%s,email),street_address=coalesce(%s,street_address),uf=coalesce(%s,uf),customer_notes=coalesce(%s,customer_notes)
        WHERE company_id=%s AND id=%s RETURNING {COLUMNS}""",
        (data.name, data.phone, data.city, data.document_number,
         *(getattr(data, key) if key in data.model_fields_set else None for key in ("email","street_address","uf","customer_notes")),
         member["company_id"], customer_id)).fetchone())


@router.delete("/customers/{customer_id}", status_code=204)
def remove(customer_id: UUID, member=Depends(writer), db=Depends(connection)):
    try:
        found(db.execute("DELETE FROM customers WHERE company_id=%s AND id=%s RETURNING id",
                         (member["company_id"], customer_id)).fetchone())
    except psycopg.errors.ForeignKeyViolation:
        raise HTTPException(409, "Cliente vinculado a uma obra.")


class Employee(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    login: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,59}$")
    password: str | None = Field(default=None, min_length=4, max_length=256)


class PasswordChange(BaseModel):
    current: str = Field(max_length=256)
    password: str = Field(min_length=4, max_length=256)


def manager(member=Depends(session)):
    if member["role"] not in ("ADMIN", "OWNER"):
        raise HTTPException(403, "Apenas administradores podem gerenciar funcionários.")
    return member


@router.get("/employees")
def employees(member=Depends(manager), db=Depends(connection)):
    return db.execute(MEMBER + " WHERE m.company_id=%s AND " + ACTIVE + " ORDER BY u.name",
                      (member["company_id"],)).fetchall()


@router.post("/employees", status_code=201)
def add_employee(data: Employee, member=Depends(manager), db=Depends(connection)):
    company = db.execute("SELECT slug FROM companies WHERE id=%s FOR SHARE", (member["company_id"],)).fetchone()
    if not company or not company["slug"]:
        raise HTTPException(409, "Configure o identificador da empresa.")
    if data.password:
        initial_hash = passwords.hash(data.password)
    else:
        settings = db.execute("SELECT settings->>'employee_initial_hash' AS hash FROM company_settings WHERE company_id=%s",
                              (member["company_id"],)).fetchone()
        if not settings or not settings["hash"]:
            raise HTTPException(422, "Informe uma senha inicial para esta empresa.")
        initial_hash = settings["hash"]
    username = f"{data.login}@{company['slug']}"
    try:
        row = db.execute("""INSERT INTO app_users(name,username,email,password_hash)
            VALUES (%s,%s,%s,%s) RETURNING id,username""",
            (data.name, username, username + ".invalid", initial_hash)).fetchone()
        db.execute("INSERT INTO company_memberships(company_id,user_id,role) VALUES (%s,%s,'SALES')",
                   (member["company_id"], row["id"]))
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "Este login já está cadastrado.")
    return {"username": username}


@router.put("/profile/password", status_code=204)
def change_password(data: PasswordChange, authorization: str = Header(), member=Depends(session), db=Depends(connection)):
    user = db.execute("SELECT password_hash FROM app_users WHERE id=%s FOR UPDATE", (member["user_id"],)).fetchone()
    try:
        passwords.verify(user["password_hash"], data.current)
    except VerifyMismatchError:
        raise HTTPException(400, "Senha atual incorreta.")
    db.execute("UPDATE app_users SET password_hash=%s,initial_password=false WHERE id=%s", (passwords.hash(data.password), member["user_id"]))
    db.execute("""DELETE FROM login_sessions s USING company_memberships m
        WHERE s.membership_id=m.id AND m.user_id=%s AND token_digest<>%s""",
        (member["user_id"], digest(authorization.split()[1])))

@router.get("/customer-next-code")
def next_customer_code(member=Depends(session), db=Depends(connection)):
    return db.execute("SELECT next_customer+1 AS code FROM companies WHERE id=%s",
                      (member["company_id"],)).fetchone()


@router.put("/employees/{membership_id}")
def edit_employee(membership_id: UUID, data: Employee, member=Depends(manager), db=Depends(connection)):
    company = db.execute("SELECT slug FROM companies WHERE id=%s FOR SHARE", (member["company_id"],)).fetchone()
    row = db.execute("""SELECT u.id,u.username,m.role FROM company_memberships m JOIN app_users u ON u.id=m.user_id
        WHERE (u.platform_role='USER' OR u.id=%s) AND m.id=%s AND m.company_id=%s AND NOT EXISTS (SELECT 1 FROM company_memberships other
        WHERE other.user_id=u.id AND other.company_id<>m.company_id) FOR UPDATE OF u""",
        (member["user_id"], membership_id, member["company_id"])).fetchone()
    if not row:
        raise HTTPException(404, "Usuário não disponível para edição.")
    if row["role"] in ("ADMIN", "OWNER") and member["platform_role"] != "PLATFORM_ADMIN":
        if data.password or data.login != row["username"].split("@")[0]:
            raise HTTPException(403, "Apenas o administrador da plataforma pode editar este acesso.")
    username = row["username"] if data.login == row["username"].split("@")[0] else f"{data.login}@{company['slug']}"
    try:
        db.execute("UPDATE app_users SET name=%s,username=%s,initial_password=(initial_password OR %s),password_hash=coalesce(%s,password_hash) WHERE id=%s",
                   (data.name, username, bool(data.password), passwords.hash(data.password) if data.password else None, row["id"]))
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "Este login já está cadastrado.")
    if data.password or username != row["username"]:
        db.execute("DELETE FROM login_sessions WHERE membership_id=%s AND membership_id<>%s",
                   (membership_id, member["id"]))
    return {"username": username}


def platform_admin(member=Depends(session)):
    if member["platform_role"] != "PLATFORM_ADMIN":
        raise HTTPException(403, "Apenas o administrador da plataforma pode gerenciar estes acessos.")
    return member


class Access(BaseModel):
    active: bool


class NewCompany(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,59}$")
    password: str = Field(min_length=4, max_length=256)


    @field_validator("slug", mode="before")
    @classmethod
    def normalize_admin_login(cls, value):
        if isinstance(value, str):
            return value.strip().lower().removeprefix("adm@")
        return value


class CompanyDetails(BaseModel):
    legal_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    trade_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=150)]
    document_number: Annotated[str, StringConstraints(strip_whitespace=True, max_length=30)]


    slug: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]{0,59}$")
    admin_id: UUID | None = None
    admin_login: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9._-]{0,59}$")
    admin_password: str | None = Field(default=None, min_length=4, max_length=256)


@router.patch("/platform/companies/{company_id}")
def edit_company(company_id: UUID, data: CompanyDetails, member=Depends(platform_admin), db=Depends(connection)):
    company = db.execute("SELECT slug FROM companies WHERE id=%s FOR UPDATE", (company_id,)).fetchone()
    if not company:
        raise HTTPException(404, "Empresa não encontrada.")
    slug = data.slug or company["slug"]
    try:
        row = db.execute("""UPDATE companies SET legal_name=%s,trade_name=%s,document_number=%s,slug=%s
            WHERE id=%s RETURNING id,legal_name,trade_name,document_number,slug,active""",
            (data.legal_name, data.trade_name, data.document_number, slug, company_id)).fetchone()
        if data.admin_id or data.admin_login or data.admin_password or slug != company["slug"]:
            users = db.execute("""SELECT u.id,u.username,m.id AS membership,m.role FROM app_users u
                JOIN company_memberships m ON m.user_id=u.id WHERE m.company_id=%s FOR UPDATE OF u""",
                (company_id,)).fetchall()
            if (data.admin_login or data.admin_password or data.admin_id) and not any(
                u["membership"] == data.admin_id and u["role"] in ("ADMIN","OWNER") for u in users
            ):
                raise HTTPException(422, "Selecione um administrador desta empresa.")
            for user in users:
                target = user["membership"] == data.admin_id
                if not target and slug == company["slug"]:
                    continue
                local = (data.admin_login if target else None) or user["username"].split("@")[0]
                username = f"{local}@{slug}"
                password = data.admin_password if target else None
                if username == user["username"] and not password:
                    continue
                if db.execute("SELECT 1 FROM company_memberships WHERE user_id=%s AND company_id<>%s",
                              (user["id"],company_id)).fetchone():
                    raise HTTPException(409, "Este usuário possui vínculo com outra empresa.")
                db.execute("""UPDATE app_users SET username=%s,
                    email=CASE WHEN email=username||'.invalid' THEN %s ELSE email END,
                    password_hash=coalesce(%s,password_hash),initial_password=(initial_password OR %s)
                    WHERE id=%s""", (username,username+".invalid",passwords.hash(password) if password else None,
                                      bool(password),user["id"]))
                db.execute("DELETE FROM login_sessions WHERE membership_id=%s",(user["membership"],))
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "O identificador ou login já está em uso.")
    return row


@router.get("/platform/companies")
def platform_companies(member=Depends(platform_admin), db=Depends(connection)):
    return db.execute("SELECT id,legal_name,trade_name,document_number,slug,active FROM companies ORDER BY legal_name,id").fetchall()


@router.post("/platform/companies", status_code=201)
def new_company(data: NewCompany, member=Depends(platform_admin), db=Depends(connection)):
    try:
        company = db.execute("INSERT INTO companies(legal_name,trade_name,slug) VALUES (%s,%s,%s) RETURNING id,slug",
                             (data.name,data.name,data.slug)).fetchone()
        user = add_employee(Employee(name=data.name, login="adm", password=data.password), dict(company_id=company["id"],slug=data.slug), db)
        db.execute("""UPDATE company_memberships SET role='ADMIN' WHERE company_id=%s AND user_id=(
            SELECT id FROM app_users WHERE username=%s)""", (company["id"],user["username"]))
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "Empresa ou login já cadastrado.")
    return company


@router.put("/platform/companies/{company_id}", status_code=204)
def company_access(company_id: UUID, data: Access, member=Depends(platform_admin), db=Depends(connection)):
    if company_id == member["company_id"]:
        raise HTTPException(409, "Preserve o acesso à empresa administradora.")
    if not db.execute("UPDATE companies SET active=%s WHERE id=%s RETURNING id",(data.active,company_id)).fetchone():
        raise HTTPException(404, "Empresa não encontrada.")
    if not data.active:
        db.execute("""DELETE FROM login_sessions s USING company_memberships m
            WHERE m.company_id=%s AND s.membership_id=m.id""",(company_id,))


@router.get("/platform/companies/{company_id}/employees")
def platform_employees(company_id: UUID, member=Depends(platform_admin), db=Depends(connection)):
    return db.execute("""SELECT m.id,u.username,u.name,u.platform_role,m.role,m.active FROM company_memberships m
        JOIN app_users u ON u.id=m.user_id WHERE m.company_id=%s ORDER BY u.name""",(company_id,)).fetchall()


@router.post("/platform/companies/{company_id}/employees", status_code=201)
def platform_add_employee(company_id: UUID, data: Employee, member=Depends(platform_admin), db=Depends(connection)):
    company = db.execute("SELECT id AS company_id,slug FROM companies WHERE id=%s",(company_id,)).fetchone()
    if not company:
        raise HTTPException(404, "Empresa não encontrada.")
    return add_employee(data,company,db)


@router.put("/platform/employees/{membership_id}", status_code=204)
def employee_access(membership_id: UUID, data: Access, member=Depends(platform_admin), db=Depends(connection)):
    row = db.execute("""UPDATE company_memberships m SET active=%s FROM app_users u WHERE m.id=%s
        AND u.id=m.user_id AND u.platform_role='USER' RETURNING m.id""",(data.active,membership_id)).fetchone()
    if not row:
        raise HTTPException(409, "Acesso indisponível para alteração.")
    if not data.active:
        db.execute("DELETE FROM login_sessions WHERE membership_id=%s",(membership_id,))
