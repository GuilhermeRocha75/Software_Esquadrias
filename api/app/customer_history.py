from uuid import UUID
from contextlib import contextmanager

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .accounts import connection, session, writer, found

router = APIRouter(prefix="/api/v1")


class QuoteDraft(BaseModel):
    customer_id: UUID
    quotation_id: UUID | None = None
    creation_key: UUID | None = None
    version: int = Field(default=0, ge=0)
    quote: dict
    items: list[dict] = Field(max_length=51)
    calculation: dict | None = None
    pricing: dict | None = None


@router.post("/quotations")
def save_quote(data: QuoteDraft, member=Depends(writer), db=Depends(connection)):
    cid = member["company_id"]
    client = found(
        db.execute(
            "SELECT * FROM customers WHERE id=%s AND company_id=%s FOR UPDATE",
            (data.customer_id, cid),
        ).fetchone()
    )
    work = str(data.quote.get("project") or "").strip()
    code = str(data.quote.get("workCode") or "").strip()
    existing_id = data.quotation_id
    retry = False
    if not existing_id and data.creation_key:
        prior = db.execute(
            "SELECT id FROM quotations WHERE company_id=%s AND creation_key=%s",
            (cid, data.creation_key),
        ).fetchone()
        if prior:
            existing_id = prior["id"]
            retry = True
    if existing_id:
        q = found(
            db.execute(
                """SELECT q.id,q.quotation_number,q.project_id,p.name,p.work_code FROM quotations q
            LEFT JOIN projects p ON p.id=q.project_id AND p.company_id=q.company_id
            WHERE q.id=%s AND q.status <> 'DELETED' AND q.company_id=%s AND q.customer_id=%s FOR UPDATE OF q""",
                (existing_id, cid, client["id"]),
            ).fetchone()
        )
        code = code or q["work_code"] or ""
        if q["project_id"] and (work, code) != (q["name"], q["work_code"]):
            raise HTTPException(409, "Para outra obra, inicie um novo orçamento.")
    project_id = q["project_id"] if existing_id else None
    if work and not project_id:
        project = db.execute(
            """SELECT id,work_code FROM projects WHERE company_id=%s AND customer_id=%s
            AND name=%s AND (%s='' OR work_code=%s) ORDER BY created_at,id LIMIT 1""",
            (cid, client["id"], work, code, code),
        ).fetchone()
        if not project:
            project = db.execute(
                "INSERT INTO projects(company_id,customer_id,name,work_code) VALUES (%s,%s,%s,%s) RETURNING id",
                (cid, client["id"], work, code),
            ).fetchone()
        code = code or db.execute("""UPDATE projects SET work_code=CASE WHEN work_code='' THEN
            'OB-' || upper(left(id::text,8)) ELSE work_code END WHERE id=%s RETURNING work_code""",
            (project["id"],)).fetchone()["work_code"]
        project_id = project["id"]
        if existing_id:
            db.execute("UPDATE quotations SET project_id=%s WHERE id=%s", (project_id, existing_id))
    if not existing_id:
        number = db.execute(
            "UPDATE companies SET next_quotation=next_quotation+1 WHERE id=%s RETURNING next_quotation",
            (cid,),
        ).fetchone()["next_quotation"]
        q = db.execute(
            """INSERT INTO quotations(company_id,project_id,quotation_number,created_by,creation_key,customer_id)
            VALUES (%s,%s,%s,%s,%s,%s) RETURNING id,quotation_number""",
            (cid, project_id, number, member["user_id"], data.creation_key, client["id"]),
        ).fetchone()
    last = db.execute(
        "SELECT id,version_number,snapshot FROM quotation_versions WHERE quotation_id=%s ORDER BY version_number DESC LIMIT 1",
        (q["id"],),
    ).fetchone()
    version = last["version_number"] if last else 0
    header = dict(
        data.quote,
        customerId=str(client["id"]),
        clientCode=client["client_code"],
        client=client["name"],
        project=work,
        workCode=code,
        number=str(q["quotation_number"]),
    )
    for key in ("quotationId", "version", "versionId"):
        header.pop(key, None)
    snapshot = dict(
        quote=header,
        items=data.items,
        calculation=data.calculation,
        pricing=data.pricing,
    )
    if data.version != version and not (
        retry and version == 1 and last["snapshot"] == snapshot
    ):
        raise HTTPException(
            409, "Outro funcionário salvou uma versão. Reabra o orçamento no histórico."
        )
    if not last or last["snapshot"] != snapshot:
        last = db.execute(
            """INSERT INTO quotation_versions(quotation_id,version_number,snapshot,total)
            VALUES (%s,%s,%s,%s) RETURNING id,version_number""",
            (q["id"], version + 1, Jsonb(snapshot), (data.pricing or {}).get("total")),
        ).fetchone()
    return dict(
        quotationId=q["id"],
        number=header["number"],
        workCode=code,
        version=last["version_number"],
        versionId=last["id"],
    )


@router.delete("/quotations/{quotation_id}", status_code=204)
def remove_quote(quotation_id: UUID, member=Depends(writer), db=Depends(connection)):
    found(db.execute("""UPDATE quotations SET status='DELETED'
        WHERE id=%s AND company_id=%s RETURNING id""",
        (quotation_id, member["company_id"])).fetchone())
    return Response(status_code=204)


@router.get("/customers/{customer_id}/history")
def history(customer_id: UUID, member=Depends(session), db=Depends(connection)):
    cid = member["company_id"]
    found(
        db.execute(
            "SELECT id FROM customers WHERE company_id=%s AND id=%s", (cid, customer_id)
        ).fetchone()
    )
    return db.execute(
        """SELECT coalesce(v.snapshot->'quote'->>'project',p.name,'') AS project,
        coalesce(v.snapshot->'quote'->>'workCode',p.work_code,'') AS work_code,q.id AS quotation_id,q.quotation_number,
        v.id AS version_id,v.version_number,v.created_at,v.total,
        coalesce((SELECT jsonb_agg(jsonb_build_object('id',d.id,'kind',d.kind) ORDER BY d.kind)
          FROM (SELECT DISTINCT ON (kind) id,kind FROM quotation_documents
                WHERE version_id=v.id ORDER BY kind,created_at DESC,id DESC) d),'[]') AS documents
        FROM quotations q LEFT JOIN projects p ON q.project_id=p.id AND q.company_id=p.company_id
        LEFT JOIN quotation_versions v ON v.quotation_id=q.id WHERE q.status <> 'DELETED' AND q.company_id=%s AND q.customer_id=%s
        ORDER BY v.created_at DESC,q.quotation_number DESC,v.version_number DESC""",
        (cid, customer_id),
    ).fetchall()


@router.get("/quotation-versions/{version_id}")
def read_version(version_id: UUID, member=Depends(session), db=Depends(connection)):
    return found(
        db.execute(
            """SELECT v.snapshot,v.version_number,v.id AS version_id,q.id AS quotation_id
        FROM quotation_versions v JOIN quotations q ON q.id=v.quotation_id WHERE v.id=%s AND q.company_id=%s""",
            (version_id, member["company_id"]),
        ).fetchone()
    )


def document_destination(request: Request):
    """Legacy calculation callers may preview documents without a saved version."""
    version = request.headers.get("X-Quotation-Version")
    if not version:
        yield None
        return
    try:
        version_id = UUID(version)
    except ValueError:
        raise HTTPException(422, "Versão inválida.")
    with contextmanager(connection)() as db:
        member = session(request.headers.get("Authorization", ""), db)
        writer(member)
        saved = read_version(version_id, member, db)
        yield (db, version_id, saved["snapshot"]["quote"]["number"], member)


def keep_document(destination, kind, number, content, payload):
    if destination:
        db, version_id, saved_number, member = destination
        if str(number) != saved_number:
            raise HTTPException(
                409, "O número do documento diverge do orçamento salvo."
            )
        db.execute(
            """INSERT INTO quotation_documents(version_id,kind,content,input_snapshot,created_by)
            VALUES (%s,%s,%s,%s,%s)""",
            (
                version_id,
                kind,
                content,
                Jsonb(payload.model_dump(mode="json")),
                member["user_id"],
            ),
        )


@router.get("/documents/{document_id}")
def download(document_id: UUID, member=Depends(session), db=Depends(connection)):
    row = found(
        db.execute(
            """SELECT d.content,d.kind,q.quotation_number FROM quotation_documents d
        JOIN quotation_versions v ON v.id=d.version_id JOIN quotations q ON q.id=v.quotation_id
        WHERE d.id=%s AND q.company_id=%s""",
            (document_id, member["company_id"]),
        ).fetchone()
    )
    return Response(
        bytes(row["content"]),
        media_type="application/pdf",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'attachment; filename="{row["kind"]}-{row["quotation_number"]}.pdf"',
        },
    )
