from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.services.portfolio_service import PortfolioService
from app.services.weekly_service import build_weekly_dashboard
from app.settings import get_settings


BASE_DIR = Path(__file__).resolve().parents[1]
WEB_DIR = BASE_DIR / "web"
SHARED_WEB_DIR = BASE_DIR.parent / "Painel Carteira de Clientes" / "web"
DEFAULT_YEAR = 2026
service = PortfolioService()
settings = get_settings()

app = FastAPI(title="BI Semanal", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
app.mount("/static/assets", StaticFiles(directory=SHARED_WEB_DIR / "assets"), name="shared-assets")
app.mount("/shared", StaticFiles(directory=SHARED_WEB_DIR), name="shared-web")
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


def _period(year: int | None, month: int | None) -> tuple[int, int]:
    today = date.today()
    return year or DEFAULT_YEAR, month or today.month


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "database": "sample" if settings.use_sample_data else "shared-carteira-credentials"}


@app.get("/api/filters")
def filters(year: int | None = None, month: int | None = None) -> dict[str, object]:
    selected_year, selected_month = _period(year, month)
    return service.filters(selected_year, selected_month)


@app.get("/api/bi-semanal")
def bi_semanal(
    year: int | None = None,
    month: int | None = None,
    vendedor: str | None = None,
    filial: str | None = None,
    status: str | None = None,
    cliente: str | None = None,
    flag: str | None = None,
    view: Literal["weekly", "seller", "funnel", "cross", "clients", "products", "sales", "evolution"] = "weekly",
) -> dict[str, object]:
    selected_year, selected_month = _period(year, month)
    snapshot = service.snapshot(selected_year, selected_month)
    clients = service._filtered(snapshot, vendedor, filial, status, cliente, flag)
    return build_weekly_dashboard(
        snapshot,
        clients,
        selected_year,
        selected_month,
        {"vendedor": vendedor, "filial": filial, "status": status, "cliente": cliente, "flag": flag},
        product_data_loader=service.repository.load_product_cov,
        include_products=view == "products",
    )
