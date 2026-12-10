import base64
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, FiniteFloat

from .accounts import connection, manager, session
from .engine_bridge import GLASSES
from .production_images import image_metadata
from esquadrias_engine.catalog import MATERIALS

router = APIRouter(prefix="/api/v1")
Amount = Annotated[FiniteFloat, Field(ge=0, le=10000000)]


class MaterialPrice(BaseModel):
    price: Amount
    description: str = Field(max_length=200)
    supplier: str = Field(default="", max_length=160)


class Configuration(BaseModel):
    factor: FiniteFloat = Field(default=1, gt=0, le=1000)
    perArea: Amount = 120
    perUnit: Amount = 0
    fixed: Amount = 300
    materials: dict[str, MaterialPrice] = Field(default_factory=dict, max_length=3000)
    cover: str = Field(default="", max_length=4200000)


def read_config(db, company):
    row = db.execute("SELECT settings->'commercial' AS config FROM company_settings WHERE company_id=%s", (company,)).fetchone()
    return Configuration.model_validate((row or {}).get("config") or {})


@router.get("/company/configuration")
def configuration(member=Depends(session), db=Depends(connection)):
    return read_config(db, member["company_id"])


@router.get("/company/catalog")
def catalog(member=Depends(manager)):
    return {item.code: dict(description=item.description, price=item.unit_price, unit=getattr(item,"unit","m²"))
            for item in [*MATERIALS.values(), *GLASSES.values()]}


@router.put("/company/configuration")
def save_configuration(data: Configuration, member=Depends(manager), db=Depends(connection)):
    if data.cover:
        try:
            image_metadata(base64.b64decode(data.cover, validate=True))
        except (ValueError, OSError) as exc:
            raise HTTPException(422, "Selecione uma imagem válida de até 3 MB.") from exc
    db.execute("""INSERT INTO company_settings(company_id,settings) VALUES (%s,jsonb_build_object('commercial',%s::jsonb))
        ON CONFLICT(company_id) DO UPDATE SET settings=company_settings.settings || excluded.settings,updated_at=now()""",
        (member["company_id"], Jsonb(data.model_dump())))
    return data
