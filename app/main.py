from __future__ import annotations

import calendar
import logging
import time
from collections import OrderedDict
from datetime import date
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.services.portfolio_service import PortfolioService
from app.services.weekly_service import build_client_branch_rows, build_weekly_dashboard
from app.settings import get_settings


BASE_DIR = Path(__file__).resolve().parents[1]
WEB_DIR = BASE_DIR / "web"
SHARED_WEB_DIR = BASE_DIR.parent / "Painel Carteira de Clientes" / "web"
DEFAULT_YEAR = 2026
service = PortfolioService()
settings = get_settings()
logger = logging.getLogger("uvicorn.error")
logger.setLevel(logging.INFO)

app = FastAPI(title="BI Semanal", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
app.mount("/static/assets", StaticFiles(directory=SHARED_WEB_DIR / "assets"), name="shared-assets")
app.mount("/shared", StaticFiles(directory=SHARED_WEB_DIR), name="shared-web")
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.on_event("startup")
def warm_repository_cache() -> None:
    """Carrega dimensões uma vez na inicialização para não penalizar a primeira tela."""
    if settings.use_sample_data:
        return
    started = time.perf_counter()
    try:
        service.repository.warm_static_data()
        logger.info("repository static_cache_warmed elapsed_ms=%d", round((time.perf_counter() - started) * 1000))
    except Exception as exc:  # noqa: BLE001
        # O fallback configurado no serviço continua disponível se a fonte
        # estiver temporariamente indisponível durante a inicialização.
        logger.warning("repository static_cache_warm_failed error=%s", exc)


def _period(year: int | None, month: int | None) -> tuple[int, int]:
    today = date.today()
    return year or DEFAULT_YEAR, month or today.month


_client_matrix_cache: dict[tuple[date, date], tuple[float, dict[str, object]]] = {}
_client_matrix_cache_lock = Lock()
_dashboard_response_cache: OrderedDict[tuple[object, ...], tuple[float, dict[str, object]]] = OrderedDict()
_dashboard_response_cache_lock = Lock()
_dashboard_response_cache_maxsize = 32


def _parse_client_comparison_periods(raw: str | None) -> list[tuple[int, int]] | None:
    """Converte YYYY-MM[,YYYY-MM] em períodos válidos e sem duplicidade."""
    if raw is None:
        return None
    result: list[tuple[int, int]] = []
    for token in raw.split(","):
        parts = token.strip().split("-")
        if len(parts) != 2:
            continue
        try:
            year_value, month_value = int(parts[0]), int(parts[1])
        except ValueError:
            continue
        if not 1900 <= year_value <= 2200 or not 1 <= month_value <= 12:
            continue
        period = (year_value, month_value)
        if period not in result:
            result.append(period)
    return result


def _month_end(year: int, month: int) -> date:
    end = date(year, month, calendar.monthrange(year, month)[1])
    today = date.today()
    return min(end, today) if (year, month) == (today.year, today.month) else end


def _snapshot_for_client_matrix(
    snapshot: dict[str, object],
    year: int,
    month: int,
    comparison_periods: list[tuple[int, int]] | None,
    refresh: bool = False,
) -> dict[str, object]:
    """Garante histórico suficiente para o acumulado e comparativos da matriz."""
    periods = [(year, month), (year - 1, month)]
    periods.extend(comparison_periods if comparison_periods is not None else [(year - 1, month)])
    starts = [date(year, 1, 1), date(year - 1, 1, 1)] + [date(period_year, period_month, 1) for period_year, period_month in periods]
    ends = [_month_end(period_year, period_month) for period_year, period_month in periods]
    range_start, range_end = min(starts), max(ends)
    now = time.monotonic()
    ttl = getattr(settings, "data_cache_seconds", 300)
    if not refresh:
        with _client_matrix_cache_lock:
            cached = _client_matrix_cache.get((range_start, range_end))
            if cached and now - cached[0] < ttl:
                return cached[1]
    target_period_starts = None if month == 0 else [date(year, month, 1), date(year - 1, month, 1)]
    data, source, error = service.repository.load(
        range_start,
        range_end,
        include_offered=False,
        target_period_starts=target_period_starts,
    )
    expanded = dict(snapshot)
    expanded["data"] = data
    expanded["source"] = source
    expanded["error"] = "; ".join(message for message in [snapshot.get("error"), error] if message)
    with _client_matrix_cache_lock:
        _client_matrix_cache[(range_start, range_end)] = (now, expanded)
    return expanded


def _dashboard_cache_key(
    year: int,
    month: int,
    view: str,
    vendedor: str | None,
    filial: str | None,
    status: str | None,
    cliente: str | None,
    flag: str | None,
    comparison_periods: list[tuple[int, int]] | None,
) -> tuple[object, ...]:
    selected_comparisons = tuple(comparison_periods if comparison_periods is not None else [(year - 1, month)]) if view == "clients" else ()
    return (year, month, view, vendedor or "", filial or "", status or "", cliente or "", flag or "", selected_comparisons)


def _dashboard_cache_get(key: tuple[object, ...]) -> dict[str, object] | None:
    now = time.monotonic()
    with _dashboard_response_cache_lock:
        cached = _dashboard_response_cache.get(key)
        if not cached:
            return None
        if now - cached[0] >= getattr(settings, "data_cache_seconds", 300):
            _dashboard_response_cache.pop(key, None)
            return None
        _dashboard_response_cache.move_to_end(key)
        return cached[1]


def _dashboard_cache_put(key: tuple[object, ...], response: dict[str, object]) -> None:
    with _dashboard_response_cache_lock:
        _dashboard_response_cache[key] = (time.monotonic(), response)
        _dashboard_response_cache.move_to_end(key)
        while len(_dashboard_response_cache) > _dashboard_response_cache_maxsize:
            _dashboard_response_cache.popitem(last=False)


def _dashboard_cache_drop(key: tuple[object, ...]) -> None:
    with _dashboard_response_cache_lock:
        _dashboard_response_cache.pop(key, None)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "database": "sample" if settings.use_sample_data else "shared-carteira-credentials"}


@app.get("/api/filters")
def filters(year: int | None = None, month: int | None = None) -> dict[str, object]:
    selected_year, selected_month = _period(year, month)
    result = service.filters(
        selected_year,
        selected_month,
        include_general=False,
        lightweight=True,
        include_offered=False,
        client_scope="all",
    )
    # O BI Semanal é orientado a resultados do ERP. Complementa os filtros
    # da carteira com vendedores e filiais que aparecem nas notas do período.
    try:
        snapshot = service.snapshot(
            selected_year,
            selected_month,
            include_general=False,
            lightweight=True,
            include_offered=False,
            client_scope="all",
        )
        sales = snapshot.get("data", {}).get("sales")
        if sales is not None and not sales.empty:
            seller_names = set(result.get("vendedores", ["Todos"])[1:])
            branch_names = set(result.get("filiais", ["Todos"])[1:])
            if "vendedor_nome" in sales.columns:
                seller_names.update(sales["vendedor_nome"].dropna().astype(str).str.strip().tolist())
            if "vendedor_filial_nome" in sales.columns:
                branch_names.update(sales["vendedor_filial_nome"].dropna().astype(str).str.strip().tolist())
            result["vendedores"] = ["Todos", *sorted(value for value in seller_names if value)]
            result["filiais"] = ["Todos", *sorted(value for value in branch_names if value)]
    except Exception as exc:  # noqa: BLE001
        logger.warning("weekly filters result_dimensions_failed error=%s", exc)
    return result


@app.get("/api/bi-semanal")
def bi_semanal(
    year: int | None = None,
    month: int | None = None,
    vendedor: str | None = None,
    filial: str | None = None,
    status: str | None = None,
    cliente: str | None = None,
    flag: str | None = None,
    cliente_comparativos: str | None = None,
    refresh: bool = False,
    view: Literal["weekly", "seller", "funnel", "cross", "clients", "products", "sales", "evolution"] = "weekly",
) -> dict[str, object]:
    request_started = time.perf_counter()
    selected_year, selected_month = _period(year, month)
    comparison_periods = _parse_client_comparison_periods(cliente_comparativos)
    cache_key = _dashboard_cache_key(
        selected_year,
        selected_month,
        view,
        vendedor,
        filial,
        status,
        cliente,
        flag,
        comparison_periods,
    )
    if refresh:
        _dashboard_cache_drop(cache_key)
    else:
        cached_response = _dashboard_cache_get(cache_key)
        if cached_response is not None:
            logger.info("dashboard cache_hit view=%s elapsed_ms=%d", view, round((time.perf_counter() - request_started) * 1000))
            return cached_response
    snapshot_started = time.perf_counter()
    # A visão semanal não exibe a etapa "Ofertado"; ela é carregada sob
    # demanda nas visões que realmente a apresentam na matriz/funil.
    include_offered = view in {"seller", "funnel", "cross"}
    snapshot = service.snapshot(
        selected_year,
        selected_month,
        include_general=False,
        lightweight=True,
        refresh=refresh,
        include_offered=include_offered,
        client_scope="all",
    )
    if view == "clients":
        snapshot = _snapshot_for_client_matrix(snapshot, selected_year, selected_month, comparison_periods, refresh=refresh)
    clients = service._filtered(snapshot, vendedor, filial, status, cliente, flag)
    snapshot_ms = round((time.perf_counter() - snapshot_started) * 1000)
    build_started = time.perf_counter()
    response = build_weekly_dashboard(
        snapshot,
        clients,
        selected_year,
        selected_month,
        {"vendedor": vendedor, "filial": filial, "status": status, "cliente": cliente, "flag": flag},
        product_data_loader=service.repository.load_product_cov,
        include_products=view == "products",
        comparison_periods=comparison_periods,
        include_client_matrix=view == "clients",
        view=view,
    )
    _dashboard_cache_put(cache_key, response)
    logger.info(
        "dashboard cache_miss view=%s snapshot_ms=%d build_ms=%d total_ms=%d response_keys=%d",
        view,
        snapshot_ms,
        round((time.perf_counter() - build_started) * 1000),
        round((time.perf_counter() - request_started) * 1000),
        len(response),
    )
    return response


@app.get("/api/bi-semanal/clientes/{cliente_codigo}/filiais")
def bi_semanal_cliente_filiais(
    cliente_codigo: int,
    year: int | None = None,
    month: int | None = None,
    vendedor: str | None = None,
    filial: str | None = None,
    status: str | None = None,
    flag: str | None = None,
    cliente_comparativos: str | None = None,
    refresh: bool = False,
) -> dict[str, object]:
    """Retorna o mergulho de um cliente por unidade/filial, sob demanda."""
    selected_year, selected_month = _period(year, month)
    comparison_periods = _parse_client_comparison_periods(cliente_comparativos)
    snapshot = service.snapshot(
        selected_year,
        selected_month,
        include_general=False,
        lightweight=True,
        refresh=refresh,
        include_offered=False,
        client_scope="all",
    )
    snapshot = _snapshot_for_client_matrix(snapshot, selected_year, selected_month, comparison_periods, refresh=refresh)
    clients = service._filtered(snapshot, vendedor, filial, status, None, flag)
    if "cliente_codigo" in clients.columns:
        client_values = clients["cliente_codigo"].astype("string")
        clients = clients.loc[client_values.eq(str(cliente_codigo))].copy()
    rows = build_client_branch_rows(snapshot, clients, cliente_codigo, selected_year, selected_month, comparison_periods)
    client_name = str(clients.iloc[0].get("cliente_nome") or "") if not clients.empty else ""
    return {
        "cliente_codigo": int(cliente_codigo),
        "cliente_nome": client_name,
        "periodo": {"ano": selected_year, "mes": selected_month},
        "filiais": rows,
    }
