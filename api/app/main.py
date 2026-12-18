from __future__ import annotations

from dataclasses import asdict
import os
from contextlib import ExitStack
from zipfile import ZipFile
from pathlib import Path
from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware

from .engine_bridge import (
    FIXO_ENGINE_VERSION, FIXO_GLASS_OPTIONS, FIXO_FINISHES, calculate_fixo,
    GR_COVERAGE_AUDIT,
    GR_ENGINE_VERSION,
    build_order_purchase_plan,
    calculate_sliding,
    calculate_maxim_ar,
    calculate_gr,
    GLASSES,
    CLOSURE_OPTIONS,
    CREMONA_OPTIONS,
    ROLLER_OPTIONS,
    FINISH_OPTIONS,
    SHUTTER_MODES,
    SHUTTER_BOX_OPTIONS,
    SHUTTER_SLAT_OPTIONS,
    PARAMETERS,
    MAXIM_AR_ENGINE_VERSION,
    MAXIM_AR_CLOSURE_OPTIONS,
    MAXIM_AR_CREMONA_OPTIONS,
    MAXIM_AR_INTERNAL_FINISH_OPTIONS,
    MAXIM_AR_EXTERNAL_FINISH_OPTIONS,
)
from .configurations import _to_config, _to_maxim_ar_config, _to_gr_config, _to_fixo_config
from .production_schemas import ProductionOrderRequest, ProductionOrder
from .production_service import build_production_order
from .production_layout import ProductionLayoutRequest, ProductionLayoutDocument, prepare_production_layout
from .quote_pdf import QuotePdf, render_quote
from .production_images import MeisterQuoteImages, ProductionImageManifest, ProductionImageStore
from .production_pdf import ProductionPdfRequest, ProductionPdfReadiness, production_pdf_readiness, render_production_pdf, pdf_model_headings
from .schemas import (
    FixoItemRequest, FixoPurchasePlanRequest,
    CRItemRequest,
    MaximArItemRequest,
    MaximArPurchasePlanRequest,
    GrItemRequest,
    GrPurchasePlanRequest,
    PurchasePlanRequest,
    UnifiedPurchasePlanRequest,
)

app = FastAPI(
    title="Software Esquadrias API",
    version="0.1.4",
    description="API inicial da Plataforma de Gestão e Engenharia para Esquadrias.",
)


from .accounts import router as accounts_router
from .company_config import router as config_router, read_config
from .company_pricing import price_result
from .accounts import session, connection
app.include_router(config_router)
app.include_router(accounts_router)
from .customer_history import document_destination, keep_document, router as history_router
app.include_router(history_router)

def _cors_origins() -> list[str]:
    raw = os.getenv("CORS_ALLOWED_ORIGINS")
    if raw is None:
        return ["http://127.0.0.1:5173", "http://localhost:5173"]
    origins = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    if any(origin == "*" or not origin.startswith(("http://", "https://")) for origin in origins):
        raise ValueError("CORS_ALLOWED_ORIGINS deve conter origens HTTP(S) explícitas.")
    return origins


app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-OP-Mode", "X-OP-Fabrication-Allowed", "X-OP-Blocking-Count", "X-OP-Pages", "X-OP-Snapshot-SHA256", "X-Quote-Missing-Sketches"],
)


@app.post("/api/v1/production-orders/preview", response_model=ProductionOrder)
def preview_production_order(payload: ProductionOrderRequest) -> ProductionOrder:
    """Generate an OP data preview; no persistence, PDF or production release."""
    try:
        return build_production_order(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


_LOCAL_IMAGE_MANIFEST = Path(__file__).resolve().parents[2] / ".private/op-b1/images/manifest.json"


def _production_image_store():
    configured_manifest = os.getenv("OP_IMAGE_MANIFEST")
    path = Path(configured_manifest) if configured_manifest else _LOCAL_IMAGE_MANIFEST
    if not configured_manifest and not path.is_file():
        return None
    try:
        manifest = ProductionImageManifest.model_validate_json(path.read_text(encoding="utf-8"))
        return ProductionImageStore(Path(os.getenv("OP_IMAGE_STORAGE_ROOT", str(path.parent))), manifest)
    except (ValueError, OSError):
        raise HTTPException(status_code=503, detail="Armazenamento privado de imagens da OP indisponível.") from None


def company_images(image_store, destination, company_id):
    if not isinstance(destination, tuple):
        return image_store
    member = destination[3]
    if company_id != member["company_id"]:
        raise HTTPException(403, "Documento de outra empresa.")
    if image_store is None or image_store.manifest.company_id == company_id:
        return image_store
    # O manifesto histórico instalado na Fenster foi criado com o UUID da demonstração.
    if member["slug"] == "fenster" and str(image_store.manifest.company_id) == "00000000-0000-0000-0000-000000000001":
        manifest = image_store.manifest.model_copy(update={"company_id": company_id})
        return ProductionImageStore(image_store.root, manifest)
    return None


@app.post("/api/v1/quotes/full-pdf", response_class=Response)
def full_quote_pdf(payload: QuotePdf, image_store=Depends(_production_image_store), destination=Depends(document_destination)):
    try:
        image_store = company_images(image_store, destination, payload.company_id)
        findings = []
        if payload.include_findings:
            if not isinstance(destination, tuple) or destination[3]["role"] != "ADMIN":
                raise HTTPException(403, "Apenas administradores podem incluir pendências.")
            db, version_id, _, _ = destination
            row = db.execute("SELECT snapshot->'calculation' AS calculation FROM quotation_versions WHERE id=%s",
                             (version_id,)).fetchone()
            calculation = row["calculation"] or {}
            for warning in (calculation.get("purchase_plan") or {}).get("warnings", []):
                findings.append(warning["message"])
            for i, item in enumerate(calculation.get("items", []), 1):
                findings.extend(f"Item {i}: {w['message']}" for w in item.get("warnings", []))
        cover = None
        if isinstance(destination, tuple):
            db, _, _, member = destination
            config = read_config(db, member["company_id"])
            cover = config.cover or (None if member["slug"] == "fenster" else "")
        directory = os.getenv("ORC_CROQUIS_DIR") or str(_LOCAL_IMAGE_MANIFEST.parents[2] / "CROQUIS")
        with ExitStack() as resources:
            if isinstance(destination, tuple) and member["slug"] in {"menster", "meister"}:
                archive = resources.enter_context(ZipFile(Path(__file__).resolve().parents[2] / "croquis_meister.zip"))
                image_store = MeisterQuoteImages(archive, payload.company_id)
                directory = None
            pdf, missing = render_quote(payload, image_store, directory if image_store is None else None, cover, findings)

    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if isinstance(destination, tuple):
        keep_document(destination, "orcamento", payload.number, pdf, payload)
    return Response(pdf, media_type="application/pdf", headers={
        "Content-Disposition": 'inline; filename="orcamento-completo.pdf"',
        "Cache-Control": "no-store",
        "X-Quote-Missing-Sketches": ",".join(map(str, missing)),
    })


@app.post("/api/v1/production-orders/layout-preview", response_model=ProductionLayoutDocument)
def preview_production_layout(payload: ProductionLayoutRequest, image_store=Depends(_production_image_store)) -> ProductionLayoutDocument:
    """Prepare B1 header/images/source ordering and blocks, without rendering PDF."""
    try:
        return prepare_production_layout(payload, image_store=image_store)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def document_images(destination=Depends(document_destination)):
    if not isinstance(destination, tuple):
        yield _production_image_store()
        return
    member = destination[3]
    if member["slug"] not in {"menster", "meister"}:
        local = company_images(_production_image_store(), destination, member["company_id"])
        if local is not None:
            yield local
            return
    with ZipFile(Path(__file__).resolve().parents[2] / "croquis_meister.zip") as archive:
        yield MeisterQuoteImages(archive, member["company_id"])


@app.post("/api/v1/production-orders/pdf-readiness", response_model=ProductionPdfReadiness)
def production_pdf_readiness_endpoint(payload: ProductionLayoutRequest, image_store=Depends(document_images), destination=Depends(document_destination)) -> ProductionPdfReadiness:
    """Check review assets/findings; manufacturing release remains unavailable."""
    try:
        image_store = company_images(image_store, destination, payload.production_order.company_id)
        layout = prepare_production_layout(payload, image_store=image_store)
        return production_pdf_readiness(layout, image_store=image_store)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/production-orders/pdf", responses={200: {"content": {"application/pdf": {}}}, 409: {"description": "Emissão para fabricação bloqueada"}})
def production_pdf_endpoint(payload: ProductionPdfRequest, image_store=Depends(document_images), destination=Depends(document_destination)):
    """Return private, non-cacheable review PDF; never an authorized production OP."""
    try:
        image_store = company_images(image_store, destination, payload.layout_request.production_order.company_id)
        layout = prepare_production_layout(payload.layout_request, image_store=image_store)
        readiness = production_pdf_readiness(layout, image_store=image_store)
        if payload.purpose == "PRODUCTION":
            raise HTTPException(status_code=409, detail={"code": "FABRICATION_BLOCKED", **readiness.model_dump(mode="json")})
        if payload.include_findings and (not isinstance(destination, tuple) or destination[3]["role"] != "ADMIN"):
            raise HTTPException(403, "Apenas administradores podem incluir pendências.")
        result = render_production_pdf(layout, include_findings=payload.include_findings, image_store=image_store, model_headings=pdf_model_headings(payload.layout_request))
        if isinstance(destination, tuple):
            keep_document(destination, "op-conferencia", payload.layout_request.production_order.order_id, result.content, payload)
        return Response(content=result.content, media_type="application/pdf", headers={
            "Content-Disposition": f'inline; filename="op-conferencia-{layout.layout_sha256[:12]}.pdf"',
            "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
            "X-OP-Mode": "REVIEW", "X-OP-Fabrication-Allowed": "false",
            "X-OP-Blocking-Count": str(len(result.audit.readiness.blockers)),
            "X-OP-Pages": str(result.audit.page_count), "X-OP-Snapshot-SHA256": layout.layout_sha256,
        })
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _serialize_result(cfg, result):
    return {
        "engine_version": result.calculation_version,
        "model_description": result.model_description,
        "quantity": cfg.quantity,
        "geometry": result.geometry,
        "leaf_openings": [asdict(opening) for opening in result.leaf_openings],
        "transoms": [asdict(transom) for transom in result.transoms],
        "fixed_panels": [asdict(panel) for panel in result.fixed_panels],
        "glass_panels": [asdict(panel) for panel in result.glass_panels],
        "bom": [asdict(component) for component in result.unit_bom],
        "cost_by_group": result.cost_breakdown,
        "unit_technical_cost": result.unit_cost,
        "order_technical_cost": result.unit_cost * cfg.quantity,
        "warnings": [asdict(warning) for warning in result.warnings],
    }


def _serialize_purchase_plan(plan):
    return {
        "technical_total": plan.technical_total,
        "bar_stock_consumption_cost": plan.bar_stock_consumption_cost,
        "bar_stock_purchase_cost": plan.bar_stock_purchase_cost,
        "exact_nonbar_cost": plan.exact_nonbar_cost,
        "procurement_total_estimate": plan.procurement_total_estimate,
        "purchase_increment_vs_consumption": plan.purchase_increment_vs_consumption,
        "kerf_mm": plan.kerf_mm,
        "lines": [asdict(line) for line in plan.lines],
        "warnings": [asdict(warning) for warning in plan.warnings],
    }


@app.get("/")
def root():
    return {
        "name": "Software Esquadrias API",
        "status": "online",
        "api_version": "0.1.4",
        "documentation": "/docs",
        "health": "/health",
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
        "api_version": "0.1.4",
        "engine": "CR_ENGINE_0.5.0",
        "engines": ["CR_ENGINE_0.5.0", MAXIM_AR_ENGINE_VERSION, GR_ENGINE_VERSION, FIXO_ENGINE_VERSION],
    }


@app.get("/api/v1/engine/cr/options")
def cr_options():
    glasses = sorted(
        [
            {
                "code": glass.code,
                "description": glass.description,
                "price": glass.unit_price,
                "thickness_mm": glass.thickness_mm,
            }
            for glass in GLASSES.values()
        ],
        key=lambda row: (row["thickness_mm"] or 999, row["description"]),
    )
    return {
        "leaf_systems": [
            {"value": "PRIME_WINDOW_42x66", "label": "Prime Janela 42x66"},
            {"value": "PRIME_DOOR_42x88", "label": "Prime Porta 42x88"},
            {"value": "DESIGN_DOOR_60x111", "label": "Design 60x111"},
        ],
        "applications": ["JANELA", "PORTA"],
        "leaf_counts": [2, 3, 4, 6],
        "glasses": glasses,
        "closures": list(CLOSURE_OPTIONS),
        "cremonas": list(CREMONA_OPTIONS),
        "rollers": list(ROLLER_OPTIONS),
        "finishes": list(FINISH_OPTIONS.keys()),
        "screen": {"supported": True},
        "leaf_grid": {
            "supported": True,
            "transom_profiles": {"PRIME": "PR4263", "DESIGN": "DE6072"},
            "custom_dimensions": "clear opening spans indexed from zero",
        },
        "fixed_panels": {
            "positions": ["BOTTOM", "TOP"],
            "frame_profile": "DE6058",
            "transom_profile": "DE6072",
        },
        "structural_reinforcement": {
            "materials": ["ALUM10238", "ALUM15338"],
            "panel_clearance_mm": PARAMETERS[
                "structural_reinforcement_panel_clearance_mm"
            ],
        },
        "shutter": {
            "supported": True,
            "box_height_mm": PARAMETERS["shutter_box_height_mm"],
            "modes": list(SHUTTER_MODES),
            "boxes": list(SHUTTER_BOX_OPTIONS),
            "slats": list(SHUTTER_SLAT_OPTIONS),
            "geometry_effect": "A caixa de 200 mm é descontada da altura útil do marco.",
        },
    }


@app.post("/api/v1/engine/cr/calculate")
def calculate_cr(payload: CRItemRequest):
    try:
        cfg = _to_config(payload)
        result = calculate_sliding(cfg)
        return _serialize_result(cfg, result)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/engine/maxim-ar/options")
def maxim_ar_options():
    glasses = []
    for glass in GLASSES.values():
        if glass.code == "0" or glass.thickness_mm is None or glass.thickness_mm > 34:
            continue
        compatible_systems = ["DESIGN_WINDOW_60x78"]
        if glass.thickness_mm <= 24:
            compatible_systems.insert(0, "PRIME_WINDOW_42x63")
        glasses.append({
            "code": glass.code,
            "description": glass.description,
            "price": glass.unit_price,
            "thickness_mm": glass.thickness_mm,
            "compatible_systems": compatible_systems,
        })
    glasses.sort(key=lambda row: (row["thickness_mm"], row["description"]))
    return {
        "engine_version": MAXIM_AR_ENGINE_VERSION,
        "phase": 3,
        "leaf_systems": [
            {"value": "PRIME_WINDOW_42x63", "label": "Prime Janela 42x63"},
            {"value": "DESIGN_WINDOW_60x78", "label": "Design Janela 60x78"},
        ],
        "leaf_counts": list(range(1, 9)),
        "orientations": ["HORIZONTAL", "VERTICAL"],
        "module_modes": ["MÓDULO ÚNICO", "MÓDULOS SEPARADOS"],
        "glasses": glasses,
        "closures": list(MAXIM_AR_CLOSURE_OPTIONS),
        "cremonas": list(MAXIM_AR_CREMONA_OPTIONS),
        "internal_finishes": list(MAXIM_AR_INTERNAL_FINISH_OPTIONS),
        "external_finishes": list(MAXIM_AR_EXTERNAL_FINISH_OPTIONS),
        "screen": {
            "supported": True,
            "material_code": "TL3",
            "pricing": "largura_m * 110 + altura_m * 110 + 110",
        },
        "fixed_panels": {
            "supported": True,
            "positions": ["BOTTOM", "TOP"],
            "constraints": [
                "módulo separado sem travessas",
                "grade integrada (V,H) gera (V+1)*(H+1) vidros",
            ],
        },
        "leaf_grid": {
            "supported": False,
            "reason": "AF/AG fisicamente inválidos por confirmação de fabricação",
        },
        "structural_reinforcement": {
            "supported": True,
            "materials": ["ALUM10238", "ALUM15338"],
            "historical_orcs_cases": 0,
            "constraint": "opcional e somente em módulos separados",
        },
        "sealing": {"configurable": True, "unit": "m", "physical_paths": 3},
        "technical_gate": {
            "approved": True,
            "blockers": [],
        },
        "kerf_mm": PARAMETERS["kerf_mm"],
    }


@app.post("/api/v1/engine/maxim-ar/calculate")
def calculate_maxim_ar_endpoint(payload: MaximArItemRequest):
    try:
        cfg = _to_maxim_ar_config(payload)
        return _serialize_result(cfg, calculate_maxim_ar(cfg))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/engine/gr/options")
def gr_options():
    glasses = sorted(
        [
            {
                "code": glass.code,
                "description": glass.description,
                "price": glass.unit_price,
                "thickness_mm": glass.thickness_mm,
            }
            for glass in GLASSES.values()
            if glass.code != "0" and glass.thickness_mm is not None and glass.thickness_mm < 35
        ],
        key=lambda row: (row["thickness_mm"], row["description"]),
    )
    return {
        "engine_version": GR_ENGINE_VERSION,
        "phase": 25,
        "applications": ["PORTA", "JANELA"],
        "leaf_counts": [1, 2],
        "leaf_count_constraints": {
            "PORTA": [1, 2],
            "JANELA": [1, 2],
        },
        "application_policy": {
            "independent_from_leaf_system": True,
            "physical_driver": "leaf_system",
            "affects_geometry_or_cost": False,
            "resolved_historical_cases": 47,
            "confirmation_date": "2026-09-30",
        },
        "leaf_systems": [
            {
                "value": "FOLHA DE PORTA ABERTURA INTERNA 60X104MM - DESIGN",
                "label": "Porta Design 60x104 — abertura interna",
                "applications": ["PORTA", "JANELA"],
                "leaf_counts": [1, 2],
            },
            {
                "value": "FOLHA DE PORTA ABERTURA EXTERNA 60X104MM - DESIGN",
                "label": "Porta Design 60x104 — abertura externa",
                "applications": ["PORTA", "JANELA"],
                "leaf_counts": [1, 2],
            },
            {
                "value": "FOLHA DE JANELA ABERTURA EXTERNA 60X78MM - DESIGN",
                "label": "Janela Design 60x78 — abertura externa",
                "applications": ["PORTA", "JANELA"],
                "leaf_counts": [1, 2],
            },
        ],
        "panel_modes": ["PAINEL COMPLETO", "VIDRO INTEIRO", "SUPERIOR VIDRO/INFERIOR PAINEL"],
        "glasses": glasses,
        "mixed_mode": {
            "supported": True,
            "applications": ["PORTA", "JANELA"],
            "leaf_systems": [
                "FOLHA DE PORTA ABERTURA INTERNA 60X104MM - DESIGN",
                "FOLHA DE PORTA ABERTURA EXTERNA 60X104MM - DESIGN",
            ],
            "leaf_counts": [1, 2],
            "hinges": ["DOBRADIÇA 90MM", "DOBRADIÇA SISTEMA OB", "DOBRADIÇA PÊRNIO"],
            "closures": [
                "MAÇANETA DUPLA COM FECHADURA MONOPONTO E CHAVE",
                "MAÇANETA DUPLA COM FECHADURA MULTIPONTO E CHAVE",
                "MAÇANETA COM CREMONA SEM CHAVE",
                "MAÇANETA COM CHAVE E CREMONA",
                "MAÇANETA COM CREMONA",
            ],
            "split_field": "mixed_split_from_bottom_mm",
            "split_measurement": "da extremidade inferior da folha pronta para cima até a travessa horizontal",
            "split_is_flexible": True,
            "transom_profile": "DE6072",
            "transom_reinforcement": "RAG - DE6072",
            "reinforcement_screw_rule": "ceil(comprimento_da_travessa_mm / 400) PAR2 por travessa",
            "reinforcement_screw_rule_status": "RESOLVED_PHYSICAL",
            "historical_cases": 119,
            "explicit_reference_orcs_rows": [270, 285, 3560]
        },
        "glass_mode": {
            "supported": True,
            "applications": ["PORTA", "JANELA"],
            "leaf_counts_by_application": {
                "PORTA": [1, 2],
                "JANELA": [1, 2],
            },
            "leaf_systems": [
                "FOLHA DE PORTA ABERTURA INTERNA 60X104MM - DESIGN",
                "FOLHA DE PORTA ABERTURA EXTERNA 60X104MM - DESIGN",
                "FOLHA DE JANELA ABERTURA EXTERNA 60X78MM - DESIGN",
            ],
            "historical_one_leaf_door_cases": 125,
            "historical_two_leaf_door_cases": 58,
            "two_leaf_reference_orcs_row": 17138,
            "glasses": glasses,
            "window_glass": {
                "supported": True,
                "leaf_counts": [1, 2],
                "two_leaf_scope": "generalizado pela fórmula G5=2 do XLSM",
                "hinges": ["DOBRADIÇA 90MM", "DOBRADIÇA SISTEMA OB", "DOBRADIÇA PÊRNIO"],
                "closures": [
                    "MAÇANETA DUPLA COM FECHADURA MONOPONTO E CHAVE",
                    "MAÇANETA DUPLA COM FECHADURA MULTIPONTO E CHAVE",
                    "MAÇANETA COM CREMONA SEM CHAVE",
                    "MAÇANETA COM CREMONA",
                ],
                "hinge_description": "DOBRADIÇA 90MM",
                "closure_mode": "MAÇANETA COM CREMONA SEM CHAVE",
                "cremona_default": "CREMONA 2 PONTOS COMP. 800mm E:15mm",
                "historical_clean_90mm_cases": 12,
                "reference_orcs_rows": [11480, 11558],
                "ob_hinge_supported": True,
                "ob_hinge_description": "DOBRADIÇA SISTEMA OB",
                "ob_cremona_required": True,
                "ob_cremonas": [
                    "CREMONA OSCILO/GIRO COMP. 400mm E:15mm",
                    "CREMONA OSCILO/GIRO COMP. 900mm E:15mm",
                    "CREMONA OSCILO/GIRO COMP. 1100mm E:15mm",
                    "CREMONA OSCILO/GIRO COMP. 1400mm E:15mm",
                    "CREMONA OSCILO/GIRO COMP. 1900mm E:15mm",
                ],
                "ob_auto_selection": False,
                "historical_ob_glass_cases": 48,
                "ob_reference_orcs_row": 4572,
                "ob_evidence_status": "RESOLVED_PHYSICAL",
                "ob_physical_confirmation_date": "2026-09-23",
            },
        },
        "module_modes": ["MÓDULO ÚNICO"],
        "module_mode_audit": {
            "supported": ["MÓDULO ÚNICO"],
            "separate_modules_supported": False,
            "separate_modules_historical_cases": 0,
            "status": "NO_HISTORICAL_EVIDENCE",
        },
        "closures": [
            "MAÇANETA DUPLA COM FECHADURA MONOPONTO E CHAVE",
            "MAÇANETA DUPLA COM FECHADURA MULTIPONTO E CHAVE",
            "MAÇANETA COM CREMONA SEM CHAVE",
            "MAÇANETA COM CHAVE E CREMONA",
            "MAÇANETA COM CREMONA",
        ],
        "cremonas": {
            "window_default": "CREMONA 2 PONTOS COMP. 800mm E:15mm",
            "selection": "explícita em cada orçamento; CRE12 existe apenas como compatibilidade legada",
            "standard_options": [
                "CREMONA 1 PONTO E:7,5mm",
                "CREMONA 2 PONTOS COMP. 400mm E:7,5mm",
                "CREMONA 2 PONTOS COMP. 600mm E:7,5mm",
                "CREMONA 2 PONTOS COMP. 800mm E:7,5mm",
                "CREMONA 2 PONTOS COMP. 1000mm E:7,5mm",
                "CREMONA 2 PONTOS COMP. 1200mm E:7,5mm",
                "CREMONA 2 PONTOS COMP. 1400mm E:7,5mm",
                "CREMONA 2 PONTOS COMP. 1600mm E:7,5mm",
                "CREMONA 1 PONTO E:15mm",
                "CREMONA 2 PONTOS COMP. 400mm E:15mm",
                "CREMONA 2 PONTOS COMP. 600mm E:15mm",
                "CREMONA 2 PONTOS COMP. 800mm E:15mm",
                "CREMONA 2 PONTOS COMP. 1000mm E:15mm",
                "CREMONA 2 PONTOS COMP. 1200mm E:15mm",
                "CREMONA 2 PONTOS COMP. 1400mm E:15mm",
                "CREMONA 2 PONTOS COMP. 1600mm E:15mm",
            ],
            "ob_options": [
                "CREMONA OSCILO/GIRO COMP. 400mm E:15mm",
                "CREMONA OSCILO/GIRO COMP. 900mm E:15mm",
                "CREMONA OSCILO/GIRO COMP. 1100mm E:15mm",
                "CREMONA OSCILO/GIRO COMP. 1400mm E:15mm",
                "CREMONA OSCILO/GIRO COMP. 1900mm E:15mm",
            ],
            "ob_selection": "explícita; sem inferência automática de comprimento na Fase 9",
        },
        "hinges": ["DOBRADIÇA 90MM", "DOBRADIÇA SISTEMA OB", "DOBRADIÇA PÊRNIO"],
        "pernio": {
            "supported": True,
            "material_code": "DOB5",
            "quantity_per_leaf": 3,
            "screws_per_hinge": 8,
            "historical_cases": 5,
        },
        "window_lock": {
            "supported": True,
            "closures": [
                "MAÇANETA DUPLA COM FECHADURA MONOPONTO E CHAVE",
                "MAÇANETA DUPLA COM FECHADURA MULTIPONTO E CHAVE",
            ],
            "uses_key_or_cylinder": False,
            "length_field": "window_lock_length_mm",
            "length_required": True,
        },
        "custom_glass": {
            "supported": True,
            "required_fields": [
                "custom_glass_code",
                "custom_glass_unit_price",
                "custom_glass_thickness_mm",
            ],
            "historical_uncatalogued_rows": 24,
        },
        "internal_finishes": ["GUARNIÇÃO DE 70MM"],
        "external_finishes": ["BARRA CHATA DE 30MM"],
        "panel_squaring_blocks": {
            "material_code": "AC0312",
            "quantity_per_leaf": 4,
            "status": "RESOLVED_PHYSICAL",
            "purpose": "manter cada folha no esquadro e impedir que ceda, com ou sem vidro",
        },
        "sealing": {
            "status": "LEGACY_BUG_CONFIRMED",
            "physical_evidence_date": "2026-09-22",
            "paths": [
                {
                    "role": "BORRACHA DE VIDRO / LAMBRI",
                    "catalog_code": "ACB606",
                    "catalog_reference": "LISTAPERFIS!A53:C53",
                    "applies_to": "perímetro onde entra vidro ou lambri",
                },
                {
                    "role": "BORRACHA REDONDA — FOLHA",
                    "catalog_code": "AC0002",
                    "catalog_reference": "LISTAPERFIS!A55:C55",
                    "applies_to": "folha por fora",
                },
                {
                    "role": "BORRACHA REDONDA — MARCO",
                    "catalog_code": "AC0002",
                    "catalog_reference": "LISTAPERFIS!A55:C55",
                    "applies_to": "marco por dentro",
                },
            ],
            "legacy_problem": "GR!76:78 zerava todas as vedações por condição de família incorreta; painel completo também omitiria a vedação do lambri.",
        },
        "two_leaf_door": {
            "supported": True,
            "historical_clean_panel_cases": 72,
            "historical_glass_cases": 58,
            "panel_rule_status": "LEGACY_BUG_CONFIRMED",
            "panel_rule": "DE20150 deve ser calculado por folha; o XLSM legado não duplicava as faixas em 2 folhas",
            "passive_leaf_hardware": ["2x FEC7", "2x CON3"],
            "passive_hardware_screws": "incluídos nos kits; não adicionar PAR1",
            "physical_evidence_date": "2026-09-17",
        },
        "screen": {
            "supported": True,
            "material_code": "TL3",
            "description": "TELA MOSQUITEIRA (RECOLHÍVEL)",
            "historical_cases": 20,
            "reference_orcs_row": 9894,
            "pricing": "largura_marco_m * 110 + altura_marco_m * 110 + 110",
            "dimension_rule": "largura e altura reais do marco GR; com persiana, altura útil abaixo da caixa",
            "legacy_status": "GR!D73/E73 referencia células vazias; regra recuperada da fórmula idêntica MX!D64:E64/LISTADIV!C5:C7",
            "status": "LEGACY_BUG_CONFIRMED_BY_SHARED_FORMULA"
        },
        "shutter": {
            "supported": True,
            "modes": [
                "MANUAL EM PAINEL ÚNICO",
                "AUTOMATIZADA COM BOTOEIRA EM PAINEL ÚNICO",
                "AUTOMATIZADA COM CONTROLE REMOTO EM PAINEL ÚNICO",
                "MANUAL EM 2 PAINÉIS COM EIXOS INDEPENDENTES"
            ],
            "box_description": "CAIXA DE 200MM",
            "slat_description": "TALA DE PVC 40MM",
            "panel_modes": ["VIDRO INTEIRO"],
            "historical_total_cases": 67,
            "historical_manual_single_cases": 44,
            "historical_remote_single_cases": 10,
            "historical_button_single_cases": 7,
            "historical_manual_double_independent_cases": 6,
            "reference_orcs_rows": [18132, 11111, 11417, 12395, 4109],
            "independent_double": {
                "supported": True,
                "application": "PORTA",
                "leaf_count": 2,
                "panel_count": 2,
                "central_guide": "327204",
                "shaft_quantity": 2,
                "independent_divider": "371127",
                "shared_divider": None,
                "physical_corrections": [
                    "2 eixos físicos, um por painel",
                    "corrige typo INDEPENDNETES do XLSM e não usa divisor compartilhado"
                ]
            },
            "geometry": {
                "box_height_mm": 200,
                "box_length_rule": "largura_total - 15",
                "side_guide_length_rule": "altura_total - 200",
                "slat_width_rule": "largura_total - 74",
                "shaft_length_rule": "largura_total - 40"
            },
            "physical_slats": "ceil(altura_total / 40)",
            "legacy_status": [
                "GR!85:102 referencia auxiliares inexistentes 143:156",
                "GR!I103 omite os acessórios da persiana do subtotal",
                "a v0.11 recupera o kit manual de painel único pela CR homologada com os mesmos códigos",
                "a v0.12 recupera os kits automatizados e corrige botoeira para MOT2 (GR!B98 apontava MOT1)",
                "a v0.13 corrige 2 eixos físicos e divisor independente no modo manual de 2 painéis"
            ]
        },
        "fixed_panels": {
            "supported": True,
            "top_flag": {
                "supported": True,
                "field": "top_flag_height_mm",
                "applications": ["PORTA", "JANELA"],
                "leaf_counts": [1, 2],
                "leaf_systems": [
                    "FOLHA DE PORTA ABERTURA INTERNA 60X104MM - DESIGN",
                    "FOLHA DE PORTA ABERTURA EXTERNA 60X104MM - DESIGN",
                    "FOLHA DE JANELA ABERTURA EXTERNA 60X78MM - DESIGN",
                ],
                "vertical_dividers_supported": True,
                "horizontal_dividers_supported": False,
                "screen_supported": True,
                "shutter_supported_with_glass": True,
                "historical_reference_orcs_rows": [14891, 11251, 14051]
            },
            "bottom_flag": {
                "supported": True,
                "field": "bottom_flag_height_mm",
                "applications": ["PORTA", "JANELA"],
                "leaf_counts": [1, 2],
                "leaf_systems": [
                    "FOLHA DE PORTA ABERTURA INTERNA 60X104MM - DESIGN",
                    "FOLHA DE PORTA ABERTURA EXTERNA 60X104MM - DESIGN",
                    "FOLHA DE JANELA ABERTURA EXTERNA 60X78MM - DESIGN",
                ],
                "vertical_dividers_supported": True,
                "horizontal_dividers_supported": False,
                "screen_supported": True,
                "shutter_supported_with_glass": True,
                "historical_cases": 23,
                "reference_orcs_row": 10588,
                "historical_cremona_note": "ORCS 10588 não gravou Q; no Sistema OB a cremona deve ser selecionada explicitamente"
            },
            "dual_flags": {
                "supported": True,
                "fields": ["bottom_flag_height_mm", "top_flag_height_mm"],
                "applications": ["PORTA", "JANELA"],
                "leaf_counts": [1, 2],
                "vertical_dividers_supported": True,
                "horizontal_dividers_supported": False,
                "screen_supported": True,
                "shutter_supported_with_glass": True,
                "reference_orcs_row": 16482,
                "historical_cremona_note": "ORCS 16482 não gravou Q; golden atual usa cremona 800mm explicitamente",
                "leaf_height_rule": "altura_total - bandeira_inferior - bandeira_superior - 42",
                "boundary_count": 2
            },
            "internal_dividers": {
                "supported": True,
                "scope": "zero ou mais divisões verticais por bandeira, com um vidro por vão",
                "horizontal_dividers_supported": False,
                "phase19_scope": "1 DIVISÃO VERTICAL NA BANDEIRA SUPERIOR",
                "phase20_scope": "2 DIVISÕES VERTICAIS NA BANDEIRA INFERIOR",
                "phase21_scope": "3 DIVISÕES VERTICAIS NA BANDEIRA INFERIOR",
                "phase22_scope": "1 DIVISÃO VERTICAL NA BANDEIRA INFERIOR COM TELA",
                "fields": [
                    "bottom_flag_vertical_transoms",
                    "bottom_flag_horizontal_transoms",
                    "top_flag_vertical_transoms",
                    "top_flag_horizontal_transoms"
                ],
                "supported_combination": {
                    "bottom_flag_vertical_transoms": 0,
                    "bottom_flag_horizontal_transoms": 0,
                    "top_flag_vertical_transoms": 1,
                    "top_flag_horizontal_transoms": 0
                },
                "supported_combinations": [
                    {
                        "phase": 19,
                        "bottom_flag_vertical_transoms": 0,
                        "bottom_flag_horizontal_transoms": 0,
                        "top_flag_vertical_transoms": 1,
                        "top_flag_horizontal_transoms": 0,
                        "reference_orcs_row": 15295
                    },
                    {
                        "phase": 20,
                        "bottom_flag_vertical_transoms": 2,
                        "bottom_flag_horizontal_transoms": 0,
                        "top_flag_vertical_transoms": 0,
                        "top_flag_horizontal_transoms": 0,
                        "reference_orcs_row": 10024
                    },
                    {
                        "phase": 21,
                        "bottom_flag_vertical_transoms": 3,
                        "bottom_flag_horizontal_transoms": 0,
                        "top_flag_vertical_transoms": 0,
                        "top_flag_horizontal_transoms": 0,
                        "reference_orcs_row": 14179
                    },
                    {
                        "phase": 22,
                        "bottom_flag_vertical_transoms": 1,
                        "bottom_flag_horizontal_transoms": 0,
                        "top_flag_vertical_transoms": 0,
                        "top_flag_horizontal_transoms": 0,
                        "screen_enabled": True,
                        "reference_orcs_row": 16527
                    }
                ],
                "reference_orcs_row": 15295,
                "historical_subdivision_cases": 9,
                "historical_top_vertical_one_cases": 6,
                "historical_bottom_vertical_cases": 3,
                "phase23_pending_flag_scope_rows": 0,
                "phase25_resolved_flag_scope_rows": 21,
                "phase20_application": "PORTA",
                "phase20_leaf_count": 1,
                "phase20_leaf_system": "FOLHA DE PORTA ABERTURA EXTERNA 60X104MM - DESIGN",
                "phase20_hinge_description": "DOBRADIÇA SISTEMA OB",
                "phase20_reference_orcs_row": 10024,
                "phase20_pending_orcs_rows": [],
                "phase21_application": "JANELA",
                "phase21_leaf_count": 2,
                "phase21_leaf_system": "FOLHA DE JANELA ABERTURA EXTERNA 60X78MM - DESIGN",
                "phase21_hinge_description": "DOBRADIÇA 90MM",
                "phase21_reference_orcs_row": 14179,
                "phase22_application": "JANELA",
                "phase22_leaf_count": 2,
                "phase22_leaf_system": "FOLHA DE JANELA ABERTURA EXTERNA 60X78MM - DESIGN",
                "phase22_hinge_description": "DOBRADIÇA 90MM",
                "phase22_screen_enabled": True,
                "phase22_reference_orcs_row": 16527,
                "divider_profile": "DE6072",
                "divider_reinforcement": "RAG - DE6072",
                "opening_width_rule": "(largura_total - 80 - divisores_verticais*36) / (divisores_verticais+1)",
                "divider_length_rule": "altura_vão + 12",
                "divider_screw_rule": "ceil(comprimento_divisor_mm / 400) PAR2"
            },
            "screen_supported_with_flag": True,
            "screen_with_flag_scope": "toda combinação de bandeira válida na matriz final",
            "shutter_supported_with_flag": True,
            "shutter_with_flag_scope": "VIDRO INTEIRO e um dos quatro modos de persiana GR homologados",
            "boundary_profile": "DE6072",
            "boundary_reinforcement": "RAG - DE6072",
            "opening_rule": "largura_total - 80 por altura_bandeira - 58",
            "glass_rule": "vão da bandeira - 8 mm em cada eixo",
            "legacy_status": [
                "GR!26/28 referencia LISTAPERFIS!E40 vazio; topologia recuperada da MX Design homologada",
                "GR!D9/J11 subtrai AA2 duas vezes no caminho de bandeira inferior; v0.17 usa H_folha = H_total - H_bandeira - 42",
                "GR!D9/K11 volta a subtrair AA2+AB2 no caminho combinado; v0.18 usa H_folha = H_total - H_inferior - H_superior - 42",
                "GR!G27/G28 não representa o perímetro completo dos dois vãos quando AJ2=1; v0.19 corrige baguetes e vidros por abertura",
                "GR!G25/G26 não representa o perímetro completo dos três vãos quando AH2=2; v0.20 corrige baguetes e vidros por abertura",
                "GR!G118 não inclui travessas verticais internas da bandeira; v0.19-v0.22 incluem RAG-DE6072 e PAR2 físico",
                "GR!D73/E73 referencia células vazias; v0.22 usa a fórmula TL3 homologada na Fase 14"
            ]
        },
        "leaf_grid": {
            "supported": False,
            "status": "PROHIBITED_PHYSICAL",
            "historical_prohibited_cases": 1,
            "reference_orcs_rows": [9155],
            "reason": "AF/AG não pertencem à folha móvel GR; AF dos três casos mistos é representado por mixed_split_from_bottom_mm.",
        },
        "structural_reinforcement": {
            "supported": False,
            "status": "NO_HISTORICAL_EVIDENCE",
            "historical_cases": 0,
            "reason": "A ORCS oficial não contém GR com reforço estrutural opcional.",
        },
        "purchase_plan": {
            "supported": True,
            "endpoint": "/api/v1/engine/gr/purchase-plan",
            "stock_length_mm": 5900,
        },
        "coverage_audit": GR_COVERAGE_AUDIT,
        "technical_gate": {
            "status": GR_COVERAGE_AUDIT["gate"]["status"],
            "historical_coverage_closed": True,
            "main_ready": True,
            "open_questions": [],
            "manual_review_exceptions": GR_COVERAGE_AUDIT["manual_review_exceptions"],
        },
    }


@app.post("/api/v1/engine/gr/calculate")
def calculate_gr_endpoint(payload: GrItemRequest):
    try:
        cfg = _to_gr_config(payload)
        return _serialize_result(cfg, calculate_gr(cfg))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/engine/gr/purchase-plan")
def calculate_gr_purchase_plan(payload: GrPurchasePlanRequest):
    try:
        order_items = []
        serialized_items = []
        for item in payload.items:
            cfg = _to_gr_config(item)
            result = calculate_gr(cfg)
            order_items.append((cfg, result))
            serialized_items.append(_serialize_result(cfg, result))
        plan = build_order_purchase_plan(order_items, kerf_mm=payload.kerf_mm)
        return {
            "items": serialized_items,
            "purchase_plan": _serialize_purchase_plan(plan),
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/engine/maxim-ar/purchase-plan")
def calculate_maxim_ar_purchase_plan(payload: MaximArPurchasePlanRequest):
    try:
        order_items = []
        serialized_items = []
        for item in payload.items:
            cfg = _to_maxim_ar_config(item)
            result = calculate_maxim_ar(cfg)
            order_items.append((cfg, result))
            serialized_items.append(_serialize_result(cfg, result))
        plan = build_order_purchase_plan(order_items, kerf_mm=payload.kerf_mm)
        return {
            "items": serialized_items,
            "purchase_plan": _serialize_purchase_plan(plan),
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/purchase-plans/calculate-all")
def calculate_unified_purchase_plan(payload: UnifiedPurchasePlanRequest):
    return unified_plan(payload, {})


@app.post("/api/v1/company/calculate-all")
def company_plan(payload: UnifiedPurchasePlanRequest, member=Depends(session), db=Depends(connection)):
    return unified_plan(payload, read_config(db, member["company_id"]).materials)


def unified_plan(payload, prices):
    """Plano FFD único para pedidos mistos CR + Maxim-Ar."""
    try:
        order_items = []
        serialized_items = []
        for item in payload.items:
            if isinstance(item, FixoItemRequest):
                cfg = _to_fixo_config(item)
                result = calculate_fixo(cfg)
            elif isinstance(item, GrItemRequest):
                cfg = _to_gr_config(item)
                result = calculate_gr(cfg)
            elif isinstance(item, MaximArItemRequest):
                cfg = _to_maxim_ar_config(item)
                result = calculate_maxim_ar(cfg)
            else:
                cfg = _to_config(item)
                result = calculate_sliding(cfg)
            result = price_result(result, prices)
            order_items.append((cfg, result))
            serialized_items.append(_serialize_result(cfg, result))
        plan = build_order_purchase_plan(order_items, kerf_mm=payload.kerf_mm, prices=prices)
        return {
            "items": serialized_items,
            "purchase_plan": _serialize_purchase_plan(plan),
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/purchase-plans/calculate")
def calculate_purchase_plan(payload: PurchasePlanRequest):
    try:
        order_items = []
        serialized_items = []
        for item in payload.items:
            cfg = _to_config(item)
            result = calculate_sliding(cfg)
            order_items.append((cfg, result))
            serialized_items.append(_serialize_result(cfg, result))

        plan = build_order_purchase_plan(order_items, kerf_mm=payload.kerf_mm)
        return {
            "items": serialized_items,
            "purchase_plan": _serialize_purchase_plan(plan),
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/engine/fixo/options")
def fixo_options():
    return {
        "family": "FX", "engine_version": FIXO_ENGINE_VERSION,
        "glasses": list(FIXO_GLASS_OPTIONS),
        "internal_finishes": list(FIXO_FINISHES), "external_finishes": list(FIXO_FINISHES),
        "transoms": {"vertical": True, "horizontal": True, "custom_dimensions": False},
        "technical_gate": {"main_ready": True, "status": "HOMOLOGATED"},
    }


@app.post("/api/v1/engine/fixo/calculate")
def calculate_fixo_endpoint(payload: FixoItemRequest):
    try:
        cfg = _to_fixo_config(payload)
        return _serialize_result(cfg, calculate_fixo(cfg))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/engine/fixo/purchase-plan")
def calculate_fixo_purchase_plan(payload: FixoPurchasePlanRequest):
    try:
        order_items, serialized_items = [], []
        for item in payload.items:
            cfg = _to_fixo_config(item)
            result = calculate_fixo(cfg)
            order_items.append((cfg, result))
            serialized_items.append(_serialize_result(cfg, result))
        plan = build_order_purchase_plan(order_items, stock_length_mm=payload.stock_length_mm, kerf_mm=payload.kerf_mm)
        return {"items": serialized_items, "purchase_plan": _serialize_purchase_plan(plan)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
