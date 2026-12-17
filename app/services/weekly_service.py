from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Any

import pandas as pd


MONTH_NAMES = (
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
)


def _safe_number(value: Any) -> float:
    try:
        result = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if pd.isna(result) else result


def _ratio(numerator: Any, denominator: Any) -> float | None:
    denominator_value = _safe_number(denominator)
    if denominator_value == 0:
        return None
    return _safe_number(numerator) / denominator_value


def _iso(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    return pd.Timestamp(value).date().isoformat()


def _business_days(start: date, end: date, holidays: set[date] | None = None) -> list[date]:
    if end < start:
        return []
    # A tabela FERIADO já contém sábados, domingos e feriados. Quando ela
    # está disponível, o calendário útil é literalmente o período menos as
    # datas da tabela. O fallback preserva o comportamento de segunda a
    # sexta-feira quando a fonte não estiver disponível.
    excluded_dates = holidays
    return [
        start + timedelta(days=offset)
        for offset in range((end - start).days + 1)
        if (
            (start + timedelta(days=offset)) not in excluded_dates
            if excluded_dates is not None
            else (start + timedelta(days=offset)).weekday() < 5
        )
    ]


def _month_period(year: int, month: int) -> tuple[date, date]:
    last_day = calendar.monthrange(year, month)[1]
    end = date(year, month, last_day)
    return date(year, month, 1), end


def _holiday_dates(frame: pd.DataFrame | None, group_branches: set[int] | None = None) -> set[date] | None:
    if frame is None or frame.empty or "data" not in frame.columns:
        return None
    work = frame.copy()
    work["data"] = pd.to_datetime(work["data"], errors="coerce").dt.date
    work = work.dropna(subset=["data"])
    if work.empty:
        return None
    if not group_branches or "filial_codigo" not in work.columns:
        return set(work["data"].tolist())

    branch_values = pd.to_numeric(work["filial_codigo"], errors="coerce")
    required = {int(value) for value in group_branches if value is not None}
    if not required:
        return set(work["data"].tolist())

    # No consolidado, um feriado de uma única filial não fecha o grupo.
    # A data só sai do calendário quando todas as filiais do grupo estão
    # marcadas na tabela FERIADO (ou quando a filial não foi informada).
    work["filial_codigo"] = branch_values
    blocked: set[date] = set()
    for day, rows in work.groupby("data"):
        listed = set(rows["filial_codigo"].dropna().astype(int).tolist())
        has_general_row = rows["filial_codigo"].isna().any()
        if has_general_row or required.issubset(listed):
            blocked.add(day)
    return blocked


def _group_branch_codes(data: dict[str, pd.DataFrame], start: date, end: date) -> set[int]:
    """Retorna as filiais que compõem o consolidado do BI Semanal."""
    values: set[int] = set()
    for key in ("portfolio", "sales", "quotes", "returns"):
        frame = data.get(key)
        if frame is None or frame.empty or "filial_codigo" not in frame.columns:
            continue
        if key != "portfolio" and "data" in frame.columns:
            dates = pd.to_datetime(frame["data"], errors="coerce").dt.date
            frame = frame.loc[dates.between(start, end, inclusive="both")]
            if frame.empty:
                continue
        codes = pd.to_numeric(frame["filial_codigo"], errors="coerce").dropna()
        values.update(codes.astype(int).tolist())
    return values


def _weekly_periods(start: date, end: date, holidays: set[date] | None = None) -> list[dict[str, Any]]:
    """Cria semanas comerciais apenas com as datas úteis do período."""
    cursor = start
    periods: list[dict[str, Any]] = []
    number = 1
    while cursor <= end:
        natural_week_start = cursor - timedelta(days=cursor.weekday())
        calendar_week_start = max(start, natural_week_start)
        calendar_week_end = min(natural_week_start + timedelta(days=6), end)
        useful_days = _business_days(calendar_week_start, calendar_week_end, holidays)
        if useful_days:
            periods.append({
                "semana": number,
                "inicio": useful_days[0],
                "termino": useful_days[-1],
                "dias_uteis": len(useful_days),
            })
            number += 1
        cursor = calendar_week_end + timedelta(days=1)
    return periods


def _period_frame(frame: pd.DataFrame | None, start: date, end: date) -> pd.DataFrame:
    if frame is None or frame.empty or "data" not in frame.columns:
        return pd.DataFrame()
    work = frame if frame.attrs.get("weekly_dates_normalized") else frame.copy()
    if not frame.attrs.get("weekly_dates_normalized"):
        work["data"] = pd.to_datetime(work["data"], errors="coerce").dt.date
        work.attrs["weekly_dates_normalized"] = True
    return work.loc[work["data"].between(start, end, inclusive="both")].copy()


def _prepare_weekly_data(data: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Normaliza datas uma vez para evitar conversões em cada indicador."""
    prepared = dict(data)
    for key in ("sales", "quotes", "cov_quotes", "returns", "ofertado"):
        frame = prepared.get(key)
        if frame is None or frame.empty or "data" not in frame.columns or frame.attrs.get("weekly_dates_normalized"):
            continue
        normalized = frame.copy()
        normalized["data"] = pd.to_datetime(normalized["data"], errors="coerce").dt.date
        normalized.attrs["weekly_dates_normalized"] = True
        prepared[key] = normalized
    return prepared


def _quote_source(data: dict[str, pd.DataFrame], disaggregated: bool = False) -> pd.DataFrame:
    """Usa os orçamentos do ERP; BASE_COV é reservado para a visão de COV."""
    raw_quotes = data.get("quotes")
    return raw_quotes if raw_quotes is not None else pd.DataFrame()


def _client_codes(clients: pd.DataFrame) -> set[int]:
    if clients.empty or "cliente_codigo" not in clients.columns:
        return set()
    return set(pd.to_numeric(clients["cliente_codigo"], errors="coerce").dropna().astype(int).tolist())


def _restrict_clients(frame: pd.DataFrame, codes: set[int] | None) -> pd.DataFrame:
    if frame.empty or "cliente_codigo" not in frame.columns:
        return frame.copy()
    if codes is None:
        return frame.copy()
    values = pd.to_numeric(frame["cliente_codigo"], errors="coerce")
    return frame.loc[values.isin(codes)].copy()


def _client_info(clients: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "cliente_codigo", "cliente_nome", "grupo_economico", "vendedor_nome",
        "filial_codigo", "filial_nome", "filial_cidade", "segmento_cliente",
    ]
    if clients.empty:
        return pd.DataFrame(columns=columns)
    result = clients.copy()
    for column in columns:
        if column not in result.columns:
            result[column] = ""
    result["cliente_codigo"] = pd.to_numeric(result["cliente_codigo"], errors="coerce")
    return result[columns].drop_duplicates("cliente_codigo")


def _numeric_sum(frame: pd.DataFrame, column: str) -> float:
    if frame.empty or column not in frame.columns:
        return 0.0
    return float(pd.to_numeric(frame[column], errors="coerce").fillna(0).sum())


def _target_value_for_window(
    targets: pd.DataFrame | None,
    start: date,
    end: date,
    codes: set[int] | None,
    integral: bool = False,
    holidays: set[date] | None = None,
) -> float:
    """Soma metas no intervalo, opcionalmente preservando o valor mensal integral."""
    if targets is None or targets.empty or not {"data_inicio", "data_fim", "meta_valor"}.issubset(targets.columns):
        return 0.0
    work = targets.copy()
    if codes is not None and "cliente_codigo" in work.columns:
        work = work.loc[pd.to_numeric(work["cliente_codigo"], errors="coerce").isin(codes)].copy()
    if work.empty:
        return 0.0
    work["data_inicio"] = pd.to_datetime(work["data_inicio"], errors="coerce").dt.date
    work["data_fim"] = pd.to_datetime(work["data_fim"], errors="coerce").dt.date
    work["meta_valor"] = pd.to_numeric(work["meta_valor"], errors="coerce").fillna(0.0)
    total = 0.0
    for row in work.itertuples(index=False):
        row_start = getattr(row, "data_inicio", None)
        row_end = getattr(row, "data_fim", None) or row_start
        if row_start is None or row_end is None or row_start > end or row_end < start:
            continue
        overlap_start = max(start, row_start)
        overlap_end = min(end, row_end)
        if integral:
            total += _safe_number(getattr(row, "meta_valor", 0))
            continue
        overlap_days = len(_business_days(overlap_start, overlap_end, holidays))
        full_days = len(_business_days(row_start, row_end, holidays))
        if full_days:
            total += _safe_number(getattr(row, "meta_valor", 0)) * overlap_days / full_days
        elif overlap_start <= overlap_end:
            total += _safe_number(getattr(row, "meta_valor", 0))
    return total


def _target_by_client(
    targets: pd.DataFrame | None,
    start: date,
    end: date,
    codes: set[int],
    integral: bool = False,
    holidays: set[date] | None = None,
) -> pd.DataFrame:
    # Sem a chave do cliente não é seguro duplicar uma meta geral em cada
    # linha da carteira; nesse caso ela continua disponível no consolidado.
    if targets is None or targets.empty or "cliente_codigo" not in targets.columns:
        return pd.DataFrame(columns=["cliente_codigo", "meta_valor"])
    work = targets.copy()
    work["cliente_codigo"] = pd.to_numeric(work["cliente_codigo"], errors="coerce")
    work = work.loc[work["cliente_codigo"].isin(codes)].copy()
    if work.empty:
        return pd.DataFrame(columns=["cliente_codigo", "meta_valor"])
    work["data_inicio"] = pd.to_datetime(work["data_inicio"], errors="coerce").dt.date
    work["data_fim"] = pd.to_datetime(work["data_fim"], errors="coerce").dt.date
    work["meta_valor"] = pd.to_numeric(work["meta_valor"], errors="coerce").fillna(0.0)
    rows = []
    for row in work.itertuples(index=False):
        row_start = getattr(row, "data_inicio", None)
        row_end = getattr(row, "data_fim", None) or row_start
        if row_start is None or row_end is None or row_start > end or row_end < start:
            continue
        overlap_start = max(start, row_start)
        overlap_end = min(end, row_end)
        value = _safe_number(getattr(row, "meta_valor", 0))
        if not integral:
            overlap_days = len(_business_days(overlap_start, overlap_end, holidays))
            full_days = len(_business_days(row_start, row_end, holidays))
            if full_days:
                value *= overlap_days / full_days
            elif overlap_start > overlap_end:
                value = 0.0
        rows.append({"cliente_codigo": int(row.cliente_codigo), "meta_valor": value})
    result = pd.DataFrame(rows, columns=["cliente_codigo", "meta_valor"])
    if result.empty:
        return pd.DataFrame(columns=["cliente_codigo", "meta_valor"])
    return result.groupby("cliente_codigo", as_index=False)["meta_valor"].sum()


def _movement_summary(
    sales: pd.DataFrame,
    quotes: pd.DataFrame,
    returns: pd.DataFrame,
    offered: pd.DataFrame,
    clients: pd.DataFrame,
    targets: pd.DataFrame | None,
    start: date,
    end: date,
    integral_target: bool = False,
    holidays: set[date] | None = None,
) -> pd.DataFrame:
    codes = _client_codes(clients)
    info = _client_info(clients)
    base = info[["cliente_codigo", "cliente_nome", "grupo_economico", "vendedor_nome", "filial_nome", "segmento_cliente"]].copy()
    base["cliente_codigo"] = pd.to_numeric(base["cliente_codigo"], errors="coerce")

    sales_frame = _restrict_clients(_period_frame(sales, start, end), codes)
    quotes_frame = _restrict_clients(_period_frame(quotes, start, end), codes)
    returns_frame = _restrict_clients(_period_frame(returns, start, end), codes)
    offered_frame = _restrict_clients(_period_frame(offered, start, end), codes)

    if not sales_frame.empty:
        sale_aggregations = {
            "venda_bruta": ("venda_bruta", "sum"),
            "notas": ("nota", "nunique") if "nota" in sales_frame.columns else ("cliente_codigo", "size"),
        }
        if "produtos_vendidos" in sales_frame.columns:
            sale_aggregations["produtos_vendidos"] = ("produtos_vendidos", "sum")
        if "produto_codigo" in sales_frame.columns:
            sale_aggregations["numero_produtos"] = ("produto_codigo", "nunique")
        sale_by_client = sales_frame.groupby("cliente_codigo", as_index=False).agg(**sale_aggregations)
    else:
        sale_by_client = pd.DataFrame(columns=["cliente_codigo", "venda_bruta", "notas", "produtos_vendidos", "numero_produtos"])
    return_by_client = returns_frame.groupby("cliente_codigo", as_index=False).agg(
        devolucao=("devolucao", "sum"),
    ) if not returns_frame.empty else pd.DataFrame(columns=["cliente_codigo", "devolucao"])
    if not quotes_frame.empty:
        quote_aggregations = {"orcamento": ("valor_orcado", "sum")}
        quote_aggregations["orcamentos"] = ("orcamento", "nunique") if "orcamento" in quotes_frame.columns else ("cliente_codigo", "size")
        quote_by_client = quotes_frame.groupby("cliente_codigo", as_index=False).agg(**quote_aggregations)
    else:
        quote_by_client = pd.DataFrame(columns=["cliente_codigo", "orcamento", "orcamentos"])
    offered_by_client = offered_frame.groupby("cliente_codigo", as_index=False).agg(
        ofertado=("valor_ofertado", "sum"),
    ) if not offered_frame.empty else pd.DataFrame(columns=["cliente_codigo", "ofertado"])

    if not sales_frame.empty and "margem_contribuicao" in sales_frame.columns:
        margin_by_client = sales_frame.groupby("cliente_codigo", as_index=False)["margem_contribuicao"].sum()
    else:
        margin_by_client = pd.DataFrame(columns=["cliente_codigo", "margem_contribuicao"])

    result = base.merge(sale_by_client, on="cliente_codigo", how="left")
    for frame in (return_by_client, quote_by_client, offered_by_client, margin_by_client, _target_by_client(targets, start, end, codes, integral=integral_target, holidays=holidays)):
        result = result.merge(frame, on="cliente_codigo", how="left")
    for column in ["venda_bruta", "produtos_vendidos", "numero_produtos", "notas", "orcamentos", "devolucao", "orcamento", "ofertado", "margem_contribuicao", "meta_valor"]:
        if column not in result.columns:
            result[column] = 0.0
        result[column] = pd.to_numeric(result[column], errors="coerce").fillna(0.0)
    result["venda"] = result["venda_bruta"] - result["devolucao"]
    return result


def _group_rows(summary: pd.DataFrame, group_columns: list[str], label_column: str = "nome") -> list[dict[str, Any]]:
    if summary.empty:
        return []
    work = summary.copy()
    for column in group_columns:
        if column not in work.columns:
            work[column] = "Não informado"
        work[column] = work[column].fillna("").astype(str).str.strip().replace("", "Não informado")
    grouped = work.groupby(group_columns, as_index=False, dropna=False).agg(
        venda=("venda", "sum"),
        meta=("meta_valor", "sum"),
        orcamento=("orcamento", "sum"),
        ofertado=("ofertado", "sum"),
        devolucao=("devolucao", "sum"),
        margem_contribuicao=("margem_contribuicao", "sum"),
        produtos_vendidos=("produtos_vendidos", "sum"),
        clientes=("cliente_codigo", "nunique"),
        notas=("notas", "sum"),
    )
    rows = []
    for row in grouped.sort_values("venda", ascending=False).itertuples(index=False):
        data = {column: getattr(row, column) for column in group_columns}
        data.update({
            label_column: " · ".join(str(getattr(row, column)) for column in group_columns),
            "venda": _safe_number(getattr(row, "venda")),
            "meta": _safe_number(getattr(row, "meta")),
            "orcamento": _safe_number(getattr(row, "orcamento")),
            "ofertado": _safe_number(getattr(row, "ofertado")),
            "devolucao": _safe_number(getattr(row, "devolucao")),
            "margem_contribuicao": _safe_number(getattr(row, "margem_contribuicao")),
            "produtos_vendidos": _safe_number(getattr(row, "produtos_vendidos")),
            "clientes": int(_safe_number(getattr(row, "clientes"))),
            "notas": int(_safe_number(getattr(row, "notas"))),
        })
        data["realizado_meta"] = _ratio(data["venda"], data["meta"])
        data["conversao_orcamento"] = _ratio(data["venda"], data["orcamento"])
        data["conversao_ofertado"] = _ratio(data["venda"], data["ofertado"])
        data["percentual_mc"] = _ratio(data["margem_contribuicao"], data["venda"])
        rows.append(data)
    return rows


def _product_rows(product_data: dict[str, pd.DataFrame], codes: set[int] | None) -> list[dict[str, Any]]:
    source_definitions = {
        "venda": ("product_sales", "venda_bruta"),
        "consultado": ("product_quotes", "consultado_valor"),
        "devolucao": ("product_returns", "devolucao"),
        "meta": ("product_targets", "meta_valor"),
        "ofertado": ("product_offered", "ofertado_valor"),
    }
    frames: dict[str, pd.DataFrame] = {}
    for output, (key, value_column) in source_definitions.items():
        frame = product_data.get(key, pd.DataFrame()).copy()
        if frame.empty or "produto_codigo" not in frame.columns:
            frames[output] = pd.DataFrame(columns=["produto_codigo", output])
            continue
        if codes is not None and "cliente_codigo" in frame.columns:
            frame = frame.loc[pd.to_numeric(frame["cliente_codigo"], errors="coerce").isin(codes)]
        frame["produto_codigo"] = pd.to_numeric(frame["produto_codigo"], errors="coerce")
        frame[value_column] = pd.to_numeric(frame.get(value_column, 0), errors="coerce").fillna(0.0)
        frames[output] = frame.groupby("produto_codigo", as_index=False)[value_column].sum().rename(columns={value_column: output})

    keys = pd.DataFrame(columns=["produto_codigo"])
    for frame in frames.values():
        keys = pd.concat([keys, frame[["produto_codigo"]]], ignore_index=True)
    if keys.empty:
        return []
    result = keys.drop_duplicates("produto_codigo")
    for frame in frames.values():
        result = result.merge(frame, on="produto_codigo", how="left")

    catalog_parts = []
    for key in ("product_catalog", "product_offered"):
        frame = product_data.get(key, pd.DataFrame()).copy()
        if frame.empty or "produto_codigo" not in frame.columns:
            continue
        columns = [column for column in ["produto_codigo", "produto_nome", "marca", "familia", "grupo"] if column in frame.columns]
        catalog_parts.append(frame[columns])
    if catalog_parts:
        catalog = pd.concat(catalog_parts, ignore_index=True)
        for column in ["produto_nome", "marca", "familia", "grupo"]:
            if column not in catalog.columns:
                catalog[column] = ""
        catalog = catalog.groupby("produto_codigo", as_index=False).agg({column: lambda values: next((str(value).strip() for value in values if pd.notna(value) and str(value).strip()), "") for column in ["produto_nome", "marca", "familia", "grupo"]})
        result = result.merge(catalog, on="produto_codigo", how="left")
    for column in ["produto_nome", "marca", "familia", "grupo"]:
        if column not in result.columns:
            result[column] = ""
        result[column] = result[column].fillna("").astype(str).str.strip()
    for column in ["venda", "consultado", "devolucao", "meta", "ofertado"]:
        if column not in result.columns:
            result[column] = 0.0
        result[column] = pd.to_numeric(result[column], errors="coerce").fillna(0.0)
    result["venda"] = result["venda"] - result["devolucao"]
    result["realizado_meta"] = result.apply(lambda row: _ratio(row["venda"], row["meta"]), axis=1)
    result["conversao_orcamento"] = result.apply(lambda row: _ratio(row["venda"], row["consultado"]), axis=1)
    result["conversao_ofertado"] = result.apply(lambda row: _ratio(row["venda"], row["ofertado"]), axis=1)
    rows = []
    for row in result.sort_values("venda", ascending=False).itertuples(index=False):
        rows.append({
            "produto_codigo": int(row.produto_codigo) if pd.notna(row.produto_codigo) else None,
            "produto_nome": row.produto_nome or "Produto não identificado",
            "marca": row.marca or "Não informado",
            "familia": row.familia or "Não informado",
            "grupo": row.grupo or "Não informado",
            "venda": _safe_number(row.venda),
            "consultado": _safe_number(row.consultado),
            "ofertado": _safe_number(row.ofertado),
            "meta": _safe_number(row.meta),
            "realizado_meta": row.realizado_meta,
            "conversao_orcamento": row.conversao_orcamento,
            "conversao_ofertado": row.conversao_ofertado,
        })
    return rows


def _seller_group_frame(summary: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "vendedor_nome", "filial_nome", "venda", "meta", "orcamento", "orcamentos",
        "notas", "clientes_c_venda", "produtos_vendidos", "numero_produtos", "margem_contribuicao",
    ]
    if summary is None or summary.empty:
        return pd.DataFrame(columns=columns)
    work = summary.copy()
    for column in ["vendedor_nome", "filial_nome"]:
        if column not in work.columns:
            work[column] = "Não informado"
        work[column] = work[column].fillna("").astype(str).str.strip().replace("", "Não informado")
    for column in ["venda", "meta_valor", "orcamento", "orcamentos", "notas", "produtos_vendidos", "numero_produtos", "margem_contribuicao"]:
        if column not in work.columns:
            work[column] = 0.0
        work[column] = pd.to_numeric(work[column], errors="coerce").fillna(0.0)
    if "clientes_c_venda" in work.columns:
        work["clientes_c_venda"] = pd.to_numeric(work["clientes_c_venda"], errors="coerce").fillna(0.0)
        client_aggregation = ("clientes_c_venda", "sum")
    else:
        work["_cliente_c_venda"] = work["cliente_codigo"].where(work["venda"].gt(0))
        client_aggregation = ("_cliente_c_venda", "nunique")
    grouped = work.groupby(["vendedor_nome", "filial_nome"], as_index=False, dropna=False).agg(
        venda=("venda", "sum"),
        meta=("meta_valor", "sum"),
        orcamento=("orcamento", "sum"),
        orcamentos=("orcamentos", "sum"),
        notas=("notas", "sum"),
        clientes_c_venda=client_aggregation,
        produtos_vendidos=("produtos_vendidos", "sum"),
        numero_produtos=("numero_produtos", "sum"),
        margem_contribuicao=("margem_contribuicao", "sum"),
    )
    return grouped[columns]


def _seller_result_summary(
    data: dict[str, pd.DataFrame],
    start: date,
    end: date,
    vendedor: str | None = None,
    filial: str | None = None,
) -> pd.DataFrame:
    """Resume resultados por vendedor usando os movimentos brutos do ERP.

    Esta visão não usa a fotografia de clientes ativos da carteira. Vendas são
    atribuídas ao vendedor gravado na nota; orçamentos, devoluções e metas
    usam a dimensão completa de clientes apenas para recuperar o vendedor.
    """
    columns = [
        "vendedor_nome", "filial_nome", "venda", "meta_valor", "orcamento",
        "orcamentos", "notas", "clientes_c_venda", "produtos_vendidos",
        "numero_produtos", "margem_contribuicao",
    ]
    empty = pd.DataFrame(columns=columns)
    portfolio = data.get("portfolio")
    if portfolio is None or portfolio.empty or "cliente_codigo" not in portfolio.columns:
        client_dimension = pd.DataFrame(columns=["cliente_codigo", "vendedor_nome", "filial_nome"])
    else:
        client_dimension = portfolio.reindex(columns=["cliente_codigo", "vendedor_codigo", "vendedor_nome", "filial_nome"], fill_value=pd.NA).copy()
        client_dimension["cliente_codigo"] = pd.to_numeric(client_dimension["cliente_codigo"], errors="coerce")
        client_dimension = client_dimension.dropna(subset=["cliente_codigo"]).drop_duplicates("cliente_codigo")

    sales = _period_frame(data.get("sales"), start, end)
    if sales.empty or "vendedor_codigo" not in sales.columns:
        return empty
    sales = sales.copy()
    sales["vendedor_codigo"] = pd.to_numeric(sales["vendedor_codigo"], errors="coerce")
    sales = sales.dropna(subset=["vendedor_codigo"])
    seller_fallback = client_dimension.drop_duplicates("vendedor_codigo").set_index("vendedor_codigo") if "vendedor_codigo" in client_dimension.columns else pd.DataFrame()
    for column in ["vendedor_nome", "vendedor_filial_nome"]:
        if column not in sales.columns:
            sales[column] = pd.NA
    if not seller_fallback.empty:
        if sales["vendedor_nome"].isna().any() or sales["vendedor_nome"].astype(str).str.strip().eq("").any():
            sales["vendedor_nome"] = sales["vendedor_nome"].fillna(sales["vendedor_codigo"].map(seller_fallback["vendedor_nome"]))
        if sales["vendedor_filial_nome"].isna().any() or sales["vendedor_filial_nome"].astype(str).str.strip().eq("").any():
            sales["vendedor_filial_nome"] = sales["vendedor_filial_nome"].fillna(sales["vendedor_codigo"].map(seller_fallback["filial_nome"]))
    sales["vendedor_nome"] = sales["vendedor_nome"].fillna(sales["vendedor_codigo"].map(lambda value: f"Vendedor {int(value)}"))
    sales["vendedor_filial_nome"] = sales["vendedor_filial_nome"].fillna("Não informado")
    sales_group = sales.groupby(["vendedor_nome", "vendedor_filial_nome"], as_index=False, dropna=False).agg(
        venda_bruta=("venda_bruta", "sum"),
        notas=("nota", "nunique"),
        clientes_c_venda=("cliente_codigo", "nunique"),
        produtos_vendidos=("produtos_vendidos", "sum"),
        numero_produtos=("produtos_vendidos", "sum"),
        margem_contribuicao=("margem_contribuicao", "sum"),
    ).rename(columns={"vendedor_filial_nome": "filial_nome"})

    def attach_client_dimension(frame: pd.DataFrame | None) -> pd.DataFrame:
        if frame is None or frame.empty or client_dimension.empty or "cliente_codigo" not in frame.columns:
            return pd.DataFrame()
        work = frame.copy()
        work["cliente_codigo"] = pd.to_numeric(work["cliente_codigo"], errors="coerce")
        return work.merge(client_dimension[["cliente_codigo", "vendedor_nome", "filial_nome"]], on="cliente_codigo", how="inner")

    returns = attach_client_dimension(_period_frame(data.get("returns"), start, end))
    return_group = returns.groupby(["vendedor_nome", "filial_nome"], as_index=False).agg(devolucao=("devolucao", "sum")) if not returns.empty else pd.DataFrame(columns=["vendedor_nome", "filial_nome", "devolucao"])
    raw_quotes = _period_frame(_quote_source(data, disaggregated=True), start, end)
    if not raw_quotes.empty and {"vendedor_nome", "vendedor_filial_nome"}.issubset(raw_quotes.columns):
        raw_quotes = raw_quotes.copy()
        raw_quotes["vendedor_nome"] = raw_quotes["vendedor_nome"].fillna("Sem vendedor")
        raw_quotes["vendedor_filial_nome"] = raw_quotes["vendedor_filial_nome"].fillna("Não informado")
        quote_group = raw_quotes.groupby(["vendedor_nome", "vendedor_filial_nome"], as_index=False).agg(
            orcamento=("valor_orcado", "sum"),
            orcamentos=("orcamento", "nunique"),
        ).rename(columns={"vendedor_filial_nome": "filial_nome"})
    else:
        quotes = attach_client_dimension(raw_quotes)
        quote_group = quotes.groupby(["vendedor_nome", "filial_nome"], as_index=False).agg(
            orcamento=("valor_orcado", "sum"),
            orcamentos=("orcamento", "nunique"),
        ) if not quotes.empty else pd.DataFrame(columns=["vendedor_nome", "filial_nome", "orcamento", "orcamentos"])
    targets = data.get("targets")
    target_group = pd.DataFrame(columns=["vendedor_nome", "filial_nome", "meta_valor"])
    if targets is not None and not targets.empty and not client_dimension.empty:
        target_work = targets.copy()
        target_work["data_inicio"] = pd.to_datetime(target_work["data_inicio"], errors="coerce").dt.date
        target_work["data_fim"] = pd.to_datetime(target_work["data_fim"], errors="coerce").dt.date
        target_work = target_work.loc[(target_work["data_inicio"] <= end) & (target_work["data_fim"] >= start)].copy()
        target_work["cliente_codigo"] = pd.to_numeric(target_work["cliente_codigo"], errors="coerce")
        target_work = target_work.merge(client_dimension[["cliente_codigo", "vendedor_nome", "filial_nome"]], on="cliente_codigo", how="inner")
        target_work["meta_valor"] = pd.to_numeric(target_work["meta_valor"], errors="coerce").fillna(0.0)
        target_group = target_work.groupby(["vendedor_nome", "filial_nome"], as_index=False).agg(meta_valor=("meta_valor", "sum"))

    result = sales_group.merge(return_group, on=["vendedor_nome", "filial_nome"], how="left")
    result = result.merge(quote_group, on=["vendedor_nome", "filial_nome"], how="outer")
    result = result.merge(target_group, on=["vendedor_nome", "filial_nome"], how="outer")
    result["venda"] = pd.to_numeric(result.get("venda_bruta", 0), errors="coerce").fillna(0.0) - pd.to_numeric(result.get("devolucao", 0), errors="coerce").fillna(0.0)
    for column in ["meta_valor", "orcamento", "orcamentos", "notas", "clientes_c_venda", "produtos_vendidos", "numero_produtos", "margem_contribuicao"]:
        result[column] = pd.to_numeric(result.get(column, 0), errors="coerce").fillna(0.0)
    result = result.reindex(columns=columns, fill_value=0.0)
    if vendedor and vendedor != "Todos":
        result = result.loc[result["vendedor_nome"].eq(vendedor)].copy()
    if filial and filial != "Todos":
        result = result.loc[result["filial_nome"].eq(filial)].copy()
    return result


def _seller_rows(
    current: pd.DataFrame,
    previous: pd.DataFrame,
    workdays: list[date],
    elapsed_workdays: int,
) -> list[dict[str, Any]]:
    current_groups = _seller_group_frame(current)
    previous_groups = _seller_group_frame(previous)
    if current_groups.empty:
        return []
    previous_lookup = previous_groups.set_index(["vendedor_nome", "filial_nome"]).to_dict("index") if not previous_groups.empty else {}
    branch_totals = current_groups.groupby("filial_nome", dropna=False)["venda"].sum().to_dict()
    total_days = len(workdays)
    elapsed_days = max(elapsed_workdays, 1)
    rows: list[dict[str, Any]] = []
    for row in current_groups.sort_values(["venda", "vendedor_nome"], ascending=[False, True]).itertuples(index=False):
        key = (row.vendedor_nome, row.filial_nome)
        prior = previous_lookup.get(key, {})
        venda = _safe_number(row.venda)
        venda_anterior = _safe_number(prior.get("venda", 0))
        orcamento = _safe_number(row.orcamento)
        orcamento_anterior = _safe_number(prior.get("orcamento", 0))
        meta = _safe_number(row.meta)
        media_diaria = venda / elapsed_days
        projecao = media_diaria * total_days if total_days else venda
        produtos_vendidos = _safe_number(row.produtos_vendidos)
        produtos_vendidos_anterior = _safe_number(prior.get("produtos_vendidos", 0))
        numero_produtos = _safe_number(row.numero_produtos) or produtos_vendidos
        numero_produtos_anterior = _safe_number(prior.get("numero_produtos", 0)) or produtos_vendidos_anterior
        notas = _safe_number(row.notas)
        notas_anterior = _safe_number(prior.get("notas", 0))
        clientes = int(_safe_number(row.clientes_c_venda))
        clientes_anterior = int(_safe_number(prior.get("clientes_c_venda", 0)))
        rows.append({
            "vendedor_nome": row.vendedor_nome,
            "filial_nome": row.filial_nome,
            "venda_grupo": venda,
            "venda_filial": _safe_number(branch_totals.get(row.filial_nome, 0)),
            "venda_ano_anterior": venda_anterior,
            "evolucao_venda": _ratio(venda - venda_anterior, venda_anterior),
            "orcamento": orcamento,
            "evolucao_orcamento": _ratio(orcamento - orcamento_anterior, orcamento_anterior),
            "orcamentos": int(_safe_number(row.orcamentos)),
            "orcamentos_ano_anterior": int(_safe_number(prior.get("orcamentos", 0))),
            "conversao_orcamento": _ratio(venda, orcamento),
            "percentual_mc": _ratio(_safe_number(row.margem_contribuicao), venda),
            "meta": meta,
            "falta_meta": max(meta - venda, 0.0),
            "percentual_falta_meta": _ratio(max(meta - venda, 0.0), meta),
            "meta_dia": meta / total_days if total_days else 0.0,
            "media_diaria": media_diaria,
            "projecao": projecao,
            "percentual_projecao": _ratio(projecao, meta),
            "notas": int(notas),
            "notas_ano_anterior": int(notas_anterior),
            "evolucao_notas": _ratio(notas - notas_anterior, notas_anterior),
            "ticket_medio_nota": _ratio(venda, notas),
            "ticket_medio_nota_ano_anterior": _ratio(venda_anterior, notas_anterior),
            "evolucao_ticket_nota": _ratio(_safe_number(_ratio(venda, notas)) - _safe_number(_ratio(venda_anterior, notas_anterior)), _ratio(venda_anterior, notas_anterior)),
            "clientes": clientes,
            "clientes_ano_anterior": clientes_anterior,
            "evolucao_clientes": _ratio(clientes - clientes_anterior, clientes_anterior),
            "ticket_medio_cliente": _ratio(venda, clientes),
            "ticket_medio_cliente_ano_anterior": _ratio(venda_anterior, clientes_anterior),
            "evolucao_ticket_cliente": _ratio(_safe_number(_ratio(venda, clientes)) - _safe_number(_ratio(venda_anterior, clientes_anterior)), _ratio(venda_anterior, clientes_anterior)),
            "produtos_vendidos": produtos_vendidos,
            "produtos_vendidos_ano_anterior": produtos_vendidos_anterior,
            "numero_produtos": numero_produtos,
            "numero_produtos_ano_anterior": numero_produtos_anterior,
            "evolucao_produtos": _ratio(produtos_vendidos - produtos_vendidos_anterior, produtos_vendidos_anterior),
        })
    return rows


def _client_activity_summary(
    data: dict[str, pd.DataFrame],
    clients: pd.DataFrame,
    start: date,
    end: date,
) -> pd.DataFrame:
    """Resume venda, orçamento, devolução e margem por cliente no período."""
    info = _client_info(clients)
    codes = _client_codes(clients)
    sales = _restrict_clients(_period_frame(data.get("sales"), start, end), codes)
    quotes = _restrict_clients(_period_frame(_quote_source(data, disaggregated=True), start, end), codes)
    returns = _restrict_clients(_period_frame(data.get("returns"), start, end), codes)

    if not sales.empty:
        sale_aggregations = {"venda_bruta": ("venda_bruta", "sum")}
        if "margem_contribuicao" in sales.columns:
            sale_aggregations["margem_contribuicao"] = ("margem_contribuicao", "sum")
        sale_by_client = sales.groupby("cliente_codigo", as_index=False).agg(**sale_aggregations)
    else:
        sale_by_client = pd.DataFrame(columns=["cliente_codigo", "venda_bruta", "margem_contribuicao"])
    quote_by_client = quotes.groupby("cliente_codigo", as_index=False).agg(orcamento=("valor_orcado", "sum")) if not quotes.empty else pd.DataFrame(columns=["cliente_codigo", "orcamento"])
    return_by_client = returns.groupby("cliente_codigo", as_index=False).agg(devolucao=("devolucao", "sum")) if not returns.empty else pd.DataFrame(columns=["cliente_codigo", "devolucao"])

    result = info.merge(sale_by_client, on="cliente_codigo", how="left")
    result = result.merge(quote_by_client, on="cliente_codigo", how="left")
    result = result.merge(return_by_client, on="cliente_codigo", how="left")
    for column in ["venda_bruta", "margem_contribuicao", "orcamento", "devolucao"]:
        if column not in result.columns:
            result[column] = 0.0
        result[column] = pd.to_numeric(result[column], errors="coerce").fillna(0.0)
    result["venda"] = result["venda_bruta"] - result["devolucao"]
    return result


def _client_sales_for_periods(
    data: dict[str, pd.DataFrame],
    clients: pd.DataFrame,
    periods: list[tuple[int, int]],
) -> pd.Series:
    """Agrega todos os comparativos em uma única passagem pelos movimentos."""
    if not periods:
        return pd.Series(dtype=float)
    starts = [date(year, month, 1) for year, month in periods]
    ends = [_month_period(year, month)[1] for year, month in periods]
    codes = _client_codes(clients)
    sales = _restrict_clients(_period_frame(data.get("sales"), min(starts), max(ends)), codes)
    returns = _restrict_clients(_period_frame(data.get("returns"), min(starts), max(ends)), codes)
    selected_keys = {f"{year:04d}-{month:02d}" for year, month in periods}
    if sales.empty:
        sales_by_period = pd.DataFrame(columns=["period_key", "cliente_codigo", "venda_bruta"])
    else:
        sales = sales.copy()
        sales["period_key"] = pd.to_datetime(sales["data"], errors="coerce").dt.strftime("%Y-%m")
        sales_by_period = sales.groupby(["period_key", "cliente_codigo"], as_index=False).agg(venda_bruta=("venda_bruta", "sum"))
    if returns.empty:
        returns_by_period = pd.DataFrame(columns=["period_key", "cliente_codigo", "devolucao"])
    else:
        returns = returns.copy()
        returns["period_key"] = pd.to_datetime(returns["data"], errors="coerce").dt.strftime("%Y-%m")
        returns_by_period = returns.groupby(["period_key", "cliente_codigo"], as_index=False).agg(devolucao=("devolucao", "sum"))
    movement = sales_by_period.merge(returns_by_period, on=["period_key", "cliente_codigo"], how="outer").fillna(0.0)
    if movement.empty:
        return pd.Series(dtype=float)
    movement = movement.loc[movement["period_key"].isin(selected_keys)].copy()
    movement["venda"] = pd.to_numeric(movement["venda_bruta"], errors="coerce").fillna(0.0) - pd.to_numeric(movement["devolucao"], errors="coerce").fillna(0.0)
    return movement.groupby("cliente_codigo")["venda"].sum()


def _client_branch_counts(
    data: dict[str, pd.DataFrame],
    clients: pd.DataFrame,
    year: int,
    month: int,
    comparison_periods: list[tuple[int, int]] | None,
) -> pd.Series:
    """Conta as unidades do cliente que participam da agregação exibida."""
    period_keys = {(year, month), (year - 1, month)}
    period_keys.update(comparison_periods or [(year - 1, month)])
    codes = _client_codes(clients)
    branch_parts: list[pd.DataFrame] = []

    for period_year, period_month in sorted(period_keys):
        start, end = _month_period(period_year, period_month)
        sales = _restrict_clients(_period_frame(data.get("sales"), start, end), codes)
        if sales.empty or "filial_codigo" not in sales.columns:
            continue
        sales = sales.copy()
        sales["filial_codigo"] = pd.to_numeric(sales["filial_codigo"], errors="coerce")
        sales = sales.dropna(subset=["cliente_codigo", "filial_codigo"])
        if sales.empty:
            continue
        sales_by_branch = sales.groupby(["cliente_codigo", "filial_codigo"], as_index=False).agg(venda_bruta=("venda_bruta", "sum"))

        returns = _restrict_clients(_period_frame(data.get("returns"), start, end), codes)
        if not returns.empty and "filial_codigo" in returns.columns:
            returns = returns.copy()
            returns["filial_codigo"] = pd.to_numeric(returns["filial_codigo"], errors="coerce")
            returns = returns.dropna(subset=["cliente_codigo", "filial_codigo"])
            return_by_branch = returns.groupby(["cliente_codigo", "filial_codigo"], as_index=False).agg(devolucao=("devolucao", "sum"))
            movement = sales_by_branch.merge(return_by_branch, on=["cliente_codigo", "filial_codigo"], how="outer").fillna(0.0)
        else:
            movement = sales_by_branch
            movement["devolucao"] = 0.0
        movement["venda"] = pd.to_numeric(movement["venda_bruta"], errors="coerce").fillna(0.0) - pd.to_numeric(movement["devolucao"], errors="coerce").fillna(0.0)
        branch_parts.append(movement.loc[movement["venda"].gt(0), ["cliente_codigo", "filial_codigo"]])

    if not branch_parts:
        return pd.Series(dtype="int64")
    unique_branches = pd.concat(branch_parts, ignore_index=True).drop_duplicates(["cliente_codigo", "filial_codigo"])
    return unique_branches.groupby("cliente_codigo")["filial_codigo"].nunique()


def _client_matrix_rows(
    data: dict[str, pd.DataFrame],
    clients: pd.DataFrame,
    year: int,
    month: int,
    comparison_periods: list[tuple[int, int]] | None,
    current_summary: pd.DataFrame,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Monta a matriz de clientes sem devolver linhas sem movimento."""
    start, end = _month_period(year, month)
    previous_period_start, previous_period_end = _month_period(year - 1, month)
    previous_ytd_end = date(year - 1, month, min(end.day, calendar.monthrange(year - 1, month)[1]))
    current_ytd = _client_activity_summary(data, clients, date(year, 1, 1), end)
    previous_ytd = _client_activity_summary(data, clients, date(year - 1, 1, 1), previous_ytd_end)
    previous_period = _client_activity_summary(data, clients, previous_period_start, previous_period_end)

    selected_periods = comparison_periods if comparison_periods is not None else [(year - 1, month)]
    comparison_sales = _client_sales_for_periods(data, clients, selected_periods)
    branch_counts = _client_branch_counts(data, clients, year, month, selected_periods)

    current = current_summary.copy()
    ytd_values = current_ytd.set_index("cliente_codigo")["venda"] if not current_ytd.empty else pd.Series(dtype=float)
    previous_ytd_values = previous_ytd.set_index("cliente_codigo")["venda"] if not previous_ytd.empty else pd.Series(dtype=float)
    previous_period_values = previous_period.set_index("cliente_codigo")["venda"] if not previous_period.empty else pd.Series(dtype=float)
    current["acumulado"] = current["cliente_codigo"].map(ytd_values).fillna(0.0)
    current["acumulado_ano_anterior"] = current["cliente_codigo"].map(previous_ytd_values).fillna(0.0)
    current["venda_ano_anterior"] = current["cliente_codigo"].map(previous_period_values).fillna(0.0)
    current["comparativo_venda"] = current["cliente_codigo"].map(comparison_sales).fillna(0.0)
    current["diferenca_comparativo"] = current["venda"] - current["comparativo_venda"]
    current["quantidade_filiais"] = current["cliente_codigo"].map(branch_counts).fillna(0).astype(int)

    active = current["venda"].gt(0) | current["venda_ano_anterior"].gt(0) | current["comparativo_venda"].gt(0)
    current = current.loc[active].copy()
    current_total = _numeric_sum(current.loc[current["venda"].gt(0)], "venda")
    accumulated_total = _numeric_sum(current.loc[current["acumulado"].gt(0)], "acumulado")
    current = current.sort_values(["venda", "cliente_nome"], ascending=[False, True])

    rows = []
    for row in current.itertuples(index=False):
        venda = _safe_number(row.venda)
        acumulado = _safe_number(row.acumulado)
        acumulado_ano_anterior = _safe_number(row.acumulado_ano_anterior)
        orcamento = _safe_number(row.orcamento)
        margem = _safe_number(row.margem_contribuicao)
        rows.append({
            "cliente_nome": row.cliente_nome,
            "cliente_codigo": int(row.cliente_codigo) if pd.notna(row.cliente_codigo) else None,
            "quantidade_filiais": int(row.quantidade_filiais or 0),
            "segmento_cliente": row.segmento_cliente,
            "venda": venda,
            "acumulado": acumulado,
            "acumulado_ano_anterior": acumulado_ano_anterior,
            "comparativo_venda": _safe_number(row.comparativo_venda),
            "diferenca_comparativo": _safe_number(row.diferenca_comparativo),
            "percentual_participacao": _ratio(venda, current_total),
            "percentual_participacao_acumulado": _ratio(acumulado, accumulated_total),
            "evolucao_acumulado": _ratio(acumulado - acumulado_ano_anterior, acumulado_ano_anterior),
            "orcamento": orcamento,
            "conversao_orcamento": _ratio(venda, orcamento),
            "percentual_mc": _ratio(margem, venda),
            "vendedor_carteira": row.vendedor_nome,
        })
    selected_values = [f"{comparison_year:04d}-{comparison_month:02d}" for comparison_year, comparison_month in selected_periods]
    return rows, selected_values


def build_client_branch_rows(
    snapshot: dict[str, Any],
    clients: pd.DataFrame,
    client_code: int,
    year: int,
    month: int,
    comparison_periods: list[tuple[int, int]] | None = None,
) -> list[dict[str, Any]]:
    """Detalha um cliente por unidade cadastrada, preservando o contexto da matriz."""
    data = _prepare_weekly_data(snapshot.get("data", {}))
    info = _client_info(clients)
    info = info.loc[pd.to_numeric(info["cliente_codigo"], errors="coerce").eq(int(client_code))].copy()
    if info.empty:
        return []

    fallback_code_value = pd.to_numeric(info.iloc[0].get("filial_codigo"), errors="coerce")
    fallback_code = int(fallback_code_value) if pd.notna(fallback_code_value) else 0
    # O fallback não pode usar a filial da SUECA: o detalhe deve mostrar a
    # cidade do cadastro/endereço do cliente.
    fallback_city = "Não informado"

    def prepare(frame: pd.DataFrame | None, start: date, end: date) -> pd.DataFrame:
        work = _period_frame(frame, start, end)
        if work.empty:
            return pd.DataFrame(columns=["filial_codigo", "filial_cidade"])
        work = work.loc[pd.to_numeric(work.get("cliente_codigo"), errors="coerce").eq(int(client_code))].copy()
        if work.empty:
            return pd.DataFrame(columns=["filial_codigo", "filial_cidade"])
        if "filial_codigo" not in work.columns:
            work["filial_codigo"] = fallback_code
        work["filial_codigo"] = pd.to_numeric(work["filial_codigo"], errors="coerce").fillna(fallback_code).astype(int)
        if "filial_cidade" not in work.columns:
            work["filial_cidade"] = fallback_city
        work["filial_cidade"] = work["filial_cidade"].fillna("").astype(str).str.strip().replace("", fallback_city)
        return work

    def aggregate(start: date, end: date) -> pd.DataFrame:
        sales = prepare(data.get("sales"), start, end)
        quotes = prepare(_quote_source(data, disaggregated=True), start, end)
        returns = prepare(data.get("returns"), start, end)
        frames = [frame for frame in (sales, quotes, returns) if not frame.empty]
        if not frames:
            return pd.DataFrame(columns=["filial_codigo", "filial_cidade", "venda", "orcamento", "margem_contribuicao"])
        keys = pd.concat([frame[["filial_codigo", "filial_cidade"]] for frame in frames], ignore_index=True)
        keys = keys.sort_values(["filial_codigo", "filial_cidade"]).drop_duplicates("filial_codigo")
        if sales.empty:
            sale_values = pd.DataFrame(columns=["filial_codigo", "venda_bruta", "margem_contribuicao"])
        else:
            sales["venda_bruta"] = pd.to_numeric(sales.get("venda_bruta", 0), errors="coerce").fillna(0.0)
            sales["margem_contribuicao"] = pd.to_numeric(sales.get("margem_contribuicao", 0), errors="coerce").fillna(0.0)
            sale_values = sales.groupby("filial_codigo", as_index=False).agg(venda_bruta=("venda_bruta", "sum"), margem_contribuicao=("margem_contribuicao", "sum"))
        quote_values = quotes.groupby("filial_codigo", as_index=False).agg(orcamento=("valor_orcado", "sum")) if not quotes.empty else pd.DataFrame(columns=["filial_codigo", "orcamento"])
        return_values = returns.groupby("filial_codigo", as_index=False).agg(devolucao=("devolucao", "sum")) if not returns.empty else pd.DataFrame(columns=["filial_codigo", "devolucao"])
        result = keys.merge(sale_values, on="filial_codigo", how="left").merge(quote_values, on="filial_codigo", how="left").merge(return_values, on="filial_codigo", how="left")
        for column in ["venda_bruta", "margem_contribuicao", "orcamento", "devolucao"]:
            if column not in result.columns:
                result[column] = 0.0
            result[column] = pd.to_numeric(result[column], errors="coerce").fillna(0.0)
        result["venda"] = result["venda_bruta"] - result["devolucao"]
        return result[["filial_codigo", "filial_cidade", "venda", "orcamento", "margem_contribuicao"]]

    current_start, current_end = _month_period(year, month)
    previous_start, previous_end = _month_period(year - 1, month)
    previous_ytd_end = date(year - 1, month, min(current_end.day, calendar.monthrange(year - 1, month)[1]))
    selected_periods = comparison_periods if comparison_periods is not None else [(year - 1, month)]
    current = aggregate(current_start, current_end).rename(columns={"venda": "venda", "orcamento": "orcamento", "margem_contribuicao": "margem_contribuicao"})
    previous_period = aggregate(previous_start, previous_end).rename(columns={"venda": "venda_ano_anterior"})
    current_ytd = aggregate(date(year, 1, 1), current_end).rename(columns={"venda": "acumulado"})
    previous_ytd = aggregate(date(year - 1, 1, 1), previous_ytd_end).rename(columns={"venda": "acumulado_ano_anterior"})
    comparison_parts = [aggregate(*_month_period(period_year, period_month)) for period_year, period_month in selected_periods]
    comparison = pd.concat(comparison_parts, ignore_index=True) if comparison_parts else pd.DataFrame()
    if comparison.empty:
        comparison = pd.DataFrame(columns=["filial_codigo", "filial_cidade", "comparativo_venda"])
    else:
        comparison = comparison.groupby("filial_codigo", as_index=False).agg(comparativo_venda=("venda", "sum"), filial_cidade=("filial_cidade", "first"))

    key_parts = [frame[["filial_codigo", "filial_cidade"]] for frame in (current, previous_period, current_ytd, previous_ytd, comparison) if not frame.empty]
    if not key_parts:
        return []
    result = pd.concat(key_parts, ignore_index=True).sort_values(["filial_codigo", "filial_cidade"]).drop_duplicates("filial_codigo")
    for frame, columns in (
        (current, ["venda", "orcamento", "margem_contribuicao"]),
        (previous_period, ["venda_ano_anterior"]),
        (current_ytd, ["acumulado"]),
        (previous_ytd, ["acumulado_ano_anterior"]),
        (comparison, ["comparativo_venda"]),
    ):
        if frame.empty:
            continue
        available = ["filial_codigo", *[column for column in columns if column in frame.columns]]
        result = result.merge(frame[available].drop_duplicates("filial_codigo"), on="filial_codigo", how="left", suffixes=("", "_detail"))
        if "filial_cidade_detail" in result.columns:
            result["filial_cidade"] = result["filial_cidade"].replace("", pd.NA).fillna(result["filial_cidade_detail"])
            result = result.drop(columns=["filial_cidade_detail"])
    for column in ["venda", "orcamento", "margem_contribuicao", "venda_ano_anterior", "acumulado", "acumulado_ano_anterior", "comparativo_venda"]:
        if column not in result.columns:
            result[column] = 0.0
        result[column] = pd.to_numeric(result[column], errors="coerce").fillna(0.0)
    result["diferenca_comparativo"] = result["venda"] - result["comparativo_venda"]
    active = result["venda"].gt(0) | result["venda_ano_anterior"].gt(0) | result["comparativo_venda"].gt(0)
    result = result.loc[active].sort_values(["venda", "filial_codigo"], ascending=[False, True])
    rows: list[dict[str, Any]] = []
    for row in result.itertuples(index=False):
        venda = _safe_number(row.venda)
        rows.append({
            "filial_codigo": int(row.filial_codigo) if pd.notna(row.filial_codigo) and int(row.filial_codigo) else None,
            "filial_cidade": str(row.filial_cidade or "Não informado"),
            "venda": venda,
            "acumulado": _safe_number(row.acumulado),
            "acumulado_ano_anterior": _safe_number(row.acumulado_ano_anterior),
            "comparativo_venda": _safe_number(row.comparativo_venda),
            "diferenca_comparativo": _safe_number(row.diferenca_comparativo),
            "orcamento": _safe_number(row.orcamento),
            "conversao_orcamento": _ratio(venda, row.orcamento),
            "percentual_mc": _ratio(_safe_number(row.margem_contribuicao), venda),
        })
    return rows


def build_weekly_dashboard(
    snapshot: dict[str, Any],
    clients: pd.DataFrame,
    year: int,
    month: int,
    filters: dict[str, str | None],
    product_data_loader=None,
    include_products: bool = False,
    comparison_periods: list[tuple[int, int]] | None = None,
    include_client_matrix: bool = False,
    view: str = "weekly",
) -> dict[str, Any]:
    start, end = _month_period(year, month)
    data = _prepare_weekly_data(snapshot.get("data", {}))
    holidays = _holiday_dates(data.get("holidays"), _group_branch_codes(data, start, end))
    has_active_filter = any(value and value != "Todos" for value in filters.values())
    disaggregated = view in {"seller", "cross", "clients"}
    quote_data = _quote_source(data, disaggregated=disaggregated)
    result_clients = clients
    if view != "clients" and not has_active_filter:
        result_clients = data.get("portfolio", clients)
    result_codes = _client_codes(result_clients)
    movement_codes = result_codes if has_active_filter or view == "clients" else None
    sales = _restrict_clients(_period_frame(data.get("sales"), start, end), movement_codes)
    quotes = _restrict_clients(_period_frame(quote_data, start, end), movement_codes)
    returns = _restrict_clients(_period_frame(data.get("returns"), start, end), movement_codes)
    offered = _restrict_clients(_period_frame(data.get("ofertado"), start, end), movement_codes)
    summary_frame = _movement_summary(
        data.get("sales"),
        quote_data,
        data.get("returns"),
        data.get("ofertado"),
        result_clients,
        data.get("targets"),
        start,
        end,
        integral_target=True,
        holidays=holidays,
    )

    # O acumulado considera o ano até o mês selecionado, sem alterar os
    # demais indicadores que continuam restritos ao período mensal.
    ytd_start = date(year, 1, 1)
    ytd_sales_frame = _restrict_clients(_period_frame(data.get("sales"), ytd_start, end), movement_codes)
    ytd_returns_frame = _restrict_clients(_period_frame(data.get("returns"), ytd_start, end), movement_codes)
    venda_acumulada = _numeric_sum(ytd_sales_frame, "venda_bruta") - _numeric_sum(ytd_returns_frame, "devolucao")

    workdays = _business_days(start, end, holidays)
    elapsed_end = min(end, date.today())
    elapsed_workdays = len(_business_days(start, elapsed_end, holidays))
    sales_total = _numeric_sum(summary_frame, "venda")
    filter_codes = _client_codes(clients)
    target_codes = filter_codes if has_active_filter else None
    # A meta mensal é integral, mesmo quando as vendas estão limitadas à data
    # atual. O rateio continua sendo usado apenas para as linhas semanais.
    target_total = _target_value_for_window(data.get("targets"), start, end, target_codes, integral=True, holidays=holidays)
    projection = sales_total / elapsed_workdays * len(workdays) if elapsed_workdays and workdays else sales_total
    quote_total = _numeric_sum(summary_frame, "orcamento")
    offered_total = _numeric_sum(summary_frame, "ofertado")
    return_total = _numeric_sum(summary_frame, "devolucao")
    margin_available = "margem_contribuicao" in sales.columns
    margin_total = _numeric_sum(summary_frame, "margem_contribuicao") if margin_available else None

    previous_start, previous_end = _month_period(year - 1, month)
    previous_summary_frame = _seller_result_summary(data, previous_start, previous_end, filters.get("vendedor"), filters.get("filial")) if view == "seller" else pd.DataFrame()
    previous_sales_frame = _restrict_clients(_period_frame(data.get("sales"), previous_start, previous_end), movement_codes)
    previous_quotes_frame = _restrict_clients(_period_frame(quote_data, previous_start, previous_end), movement_codes)
    previous_returns_frame = _restrict_clients(_period_frame(data.get("returns"), previous_start, previous_end), movement_codes)
    previous_sales = _numeric_sum(previous_sales_frame, "venda_bruta")
    previous_returns = _numeric_sum(previous_returns_frame, "devolucao")
    previous_sales -= previous_returns
    previous_ytd_start = date(year - 1, 1, 1)
    previous_ytd_end = previous_end
    if (year, month) == (date.today().year, date.today().month):
        previous_ytd_end = date(year - 1, month, min(date.today().day, calendar.monthrange(year - 1, month)[1]))
    previous_ytd_sales_frame = _restrict_clients(_period_frame(data.get("sales"), previous_ytd_start, previous_ytd_end), movement_codes)
    previous_ytd_returns_frame = _restrict_clients(_period_frame(data.get("returns"), previous_ytd_start, previous_ytd_end), movement_codes)
    venda_acumulada_ano_anterior = _numeric_sum(previous_ytd_sales_frame, "venda_bruta") - _numeric_sum(previous_ytd_returns_frame, "devolucao")
    previous_quote_total = _numeric_sum(previous_quotes_frame, "valor_orcado")
    previous_quote_count = int(pd.to_numeric(previous_quotes_frame.get("orcamento", pd.Series(dtype=float)), errors="coerce").dropna().nunique())
    current_quote_count = int(pd.to_numeric(quotes.get("orcamento", pd.Series(dtype=float)), errors="coerce").dropna().nunique())
    previous_notes = int(pd.to_numeric(previous_sales_frame.get("nota", pd.Series(dtype=float)), errors="coerce").dropna().nunique())
    previous_clients_with_sale = int(pd.to_numeric(previous_sales_frame.get("cliente_codigo", pd.Series(dtype=float)), errors="coerce").dropna().nunique())
    previous_margin = _numeric_sum(previous_sales_frame, "margem_contribuicao") if margin_available else None
    current_margin_percent = _ratio(margin_total, sales_total) if margin_available else None
    previous_margin_percent = _ratio(previous_margin, previous_sales) if margin_available else None
    product_total = _numeric_sum(sales, "produtos_vendidos") if "produtos_vendidos" in sales.columns else None

    week_rows = []
    for week in _weekly_periods(start, end, holidays) if view == "weekly" else []:
        week_sales = _restrict_clients(_period_frame(data.get("sales"), week["inicio"], week["termino"]), movement_codes)
        week_returns = _restrict_clients(_period_frame(data.get("returns"), week["inicio"], week["termino"]), movement_codes)
        week_quotes = _restrict_clients(_period_frame(quote_data, week["inicio"], week["termino"]), movement_codes)
        week_offered = _restrict_clients(_period_frame(data.get("ofertado"), week["inicio"], week["termino"]), movement_codes)
        week_margin = _numeric_sum(week_sales, "margem_contribuicao") if margin_available else None
        week_sale = _numeric_sum(week_sales, "venda_bruta") - _numeric_sum(week_returns, "devolucao")
        week_target = _target_value_for_window(data.get("targets"), week["inicio"], week["termino"], target_codes, holidays=holidays)
        week_rows.append({
            "semana": week["semana"],
            "inicio": week["inicio"].isoformat(),
            "termino": week["termino"].isoformat(),
            "dias_uteis": week["dias_uteis"],
            "venda": week_sale,
            "orcamento": _numeric_sum(week_quotes, "valor_orcado"),
            "ofertado": _numeric_sum(week_offered, "valor_ofertado"),
            "meta": week_target,
            "realizado_meta": _ratio(week_sale, week_target),
            "conversao_orcamento": _ratio(week_sale, _numeric_sum(week_quotes, "valor_orcado")),
            "percentual_mc": _ratio(week_margin, week_sale) if margin_available else None,
            "produtos_vendidos": _numeric_sum(week_sales, "produtos_vendidos"),
            "clientes": int(pd.to_numeric(week_sales.get("cliente_codigo", pd.Series(dtype=float)), errors="coerce").dropna().nunique()),
            "notas": int(pd.to_numeric(week_sales.get("nota", pd.Series(dtype=float)), errors="coerce").dropna().nunique()),
        })

    info = _client_info(result_clients)
    segment_frame = summary_frame.copy()
    segment_frame["segmento_cliente"] = segment_frame["segmento_cliente"].fillna("").astype(str).str.strip().replace("", "Não informado")
    segment_sales = segment_frame.groupby("segmento_cliente", as_index=False).agg(
        venda=("venda", "sum"),
        clientes=("cliente_codigo", "nunique"),
    )
    segment_sales["venda"] = pd.to_numeric(segment_sales["venda"], errors="coerce").fillna(0.0)
    segment_sales = segment_sales.loc[segment_sales["venda"].gt(0)].copy()
    segment_total = _numeric_sum(segment_sales, "venda")
    segments = [
        {"segmento": row.segmento_cliente, "venda": _safe_number(row.venda), "clientes": int(row.clientes), "percentual": _ratio(row.venda, segment_total)}
        for row in segment_sales.sort_values("venda", ascending=False).itertuples(index=False)
    ]

    daily = []
    if view == "sales":
        target_per_day = target_total / len(workdays) if workdays else 0.0
        workday_set = set(workdays)
        for offset in range((end - start).days + 1):
            day = start + timedelta(days=offset)
            day_sales = _numeric_sum(sales.loc[sales["data"].eq(day)] if not sales.empty else sales, "venda_bruta")
            day_returns = _numeric_sum(returns.loc[returns["data"].eq(day)] if not returns.empty else returns, "devolucao")
            day_quotes = _numeric_sum(quotes.loc[quotes["data"].eq(day)] if not quotes.empty else quotes, "valor_orcado")
            daily.append({"data": day.isoformat(), "label": day.strftime("%d/%m"), "venda": day_sales - day_returns, "orcamento": day_quotes, "meta": target_per_day if day in workday_set else 0.0})

    evolution = [
        {"rotulo": f"{month:02d}/{year - 1}", "venda": previous_sales, "meta": None, "tipo": "ano_anterior"},
        {"rotulo": f"{month:02d}/{year}", "venda": sales_total, "meta": target_total, "tipo": "atual"},
        {"rotulo": "Projeção", "venda": projection, "meta": target_total, "tipo": "projecao"},
    ] if view == "evolution" else []
    seller_rows = _seller_rows(_seller_result_summary(data, start, end, filters.get("vendedor"), filters.get("filial")), previous_summary_frame, workdays, elapsed_workdays) if view == "seller" else []
    if include_client_matrix:
        client_rows, selected_comparison_periods = _client_matrix_rows(
            data,
            clients,
            year,
            month,
            comparison_periods,
            summary_frame,
        )
    else:
        client_rows = []
        selected_comparison_periods = []

    cross_rows = _group_rows(summary_frame, ["filial_nome", "vendedor_nome"]) if view == "cross" else []

    response: dict[str, Any] = {
        "periodo": {"ano": year, "mes": month, "rotulo": f"{MONTH_NAMES[month - 1]} / {year}", "inicio": start.isoformat(), "fim": end.isoformat()},
        "fonte": snapshot.get("source"),
        "aviso_fonte": snapshot.get("error"),
        "filtros": {key: (value or "Todos") for key, value in filters.items()},
        "resumo": {
            "venda": sales_total,
            "venda_acumulada": venda_acumulada,
            "venda_ano_anterior": previous_sales,
            "evolucao_venda": _ratio(sales_total - previous_sales, previous_sales),
            "venda_acumulada_ano_anterior": venda_acumulada_ano_anterior,
            "evolucao_venda_acumulada": _ratio(venda_acumulada - venda_acumulada_ano_anterior, venda_acumulada_ano_anterior),
            "meta": target_total,
            "meta_realizado": _ratio(sales_total, target_total),
            "meta_falta": max(target_total - sales_total, 0.0),
            "projecao": projection,
            "projecao_realizado": _ratio(projection, target_total),
            "orcamento": quote_total,
            "orcamento_ano_anterior": previous_quote_total,
            "evolucao_orcamento": _ratio(quote_total - previous_quote_total, previous_quote_total),
            "orcamentos": current_quote_count,
            "orcamentos_ano_anterior": previous_quote_count,
            "ofertado": offered_total,
            "conversao_orcamento": _ratio(sales_total, quote_total),
            "conversao_ofertado": _ratio(sales_total, offered_total),
            "devolucao": return_total,
            "margem_contribuicao": margin_total,
            "percentual_mc": _ratio(margin_total, sales_total) if margin_available else None,
            "percentual_mc_ano_anterior": previous_margin_percent,
            "evolucao_mc": _ratio(current_margin_percent - previous_margin_percent, previous_margin_percent) if current_margin_percent is not None and previous_margin_percent not in (None, 0) else None,
            "margem_disponivel": margin_available,
            "clientes": int(summary_frame["cliente_codigo"].nunique()) if not summary_frame.empty else 0,
            "clientes_com_venda": int(summary_frame.loc[summary_frame["venda"].gt(0), "cliente_codigo"].nunique()) if not summary_frame.empty else 0,
            "notas": int(pd.to_numeric(sales.get("nota", pd.Series(dtype=float)), errors="coerce").dropna().nunique()),
            "notas_ano_anterior": previous_notes,
            "produtos_vendidos": product_total,
            "dias_uteis": len(workdays),
            "dias_trabalhados": elapsed_workdays,
            "dias_restantes": max(len(workdays) - elapsed_workdays, 0),
            "meta_dia": target_total / len(workdays) if workdays else 0.0,
            "ticket_medio_cliente": _ratio(sales_total, summary_frame.loc[summary_frame["venda"].gt(0), "cliente_codigo"].nunique()) if not summary_frame.empty else None,
            "ticket_medio_nota": _ratio(sales_total, pd.to_numeric(sales.get("nota", pd.Series(dtype=float)), errors="coerce").dropna().nunique()),
            "ticket_medio_cliente_ano_anterior": _ratio(previous_sales, previous_clients_with_sale),
            "ticket_medio_nota_ano_anterior": _ratio(previous_sales, previous_notes),
        },
        "semanas": week_rows,
        "segmentos": segments,
        "vendedores": seller_rows,
        "cruzada": cross_rows,
        "clientes": client_rows,
        "cliente_comparativos": selected_comparison_periods,
        "grafico_vendas": daily,
        "evolucao": evolution,
        "produtos": [],
        "produtos_disponiveis": False,
    }
    if include_products and product_data_loader is not None:
        try:
            product_data, product_source, product_warning = product_data_loader(start, end)
            response["produtos"] = _product_rows(product_data, movement_codes)
            response["produtos_disponiveis"] = bool(response["produtos"])
            response["fonte_produtos"] = product_source
            if product_warning:
                response["aviso_fonte"] = " ".join(message for message in [response.get("aviso_fonte"), product_warning] if message)
        except Exception as exc:  # noqa: BLE001
            response["aviso_fonte"] = " ".join(message for message in [response.get("aviso_fonte"), f"Produtos indisponíveis: {exc}"] if message)
    return response


