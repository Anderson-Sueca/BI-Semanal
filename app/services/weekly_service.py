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


def _business_days(start: date, end: date) -> list[date]:
    if end < start:
        return []
    return [
        start + timedelta(days=offset)
        for offset in range((end - start).days + 1)
        if (start + timedelta(days=offset)).weekday() < 5
    ]


def _month_period(year: int, month: int) -> tuple[date, date]:
    last_day = calendar.monthrange(year, month)[1]
    end = date(year, month, last_day)
    today = date.today()
    if (year, month) == (today.year, today.month):
        end = min(end, today)
    return date(year, month, 1), end


def _weekly_periods(start: date, end: date) -> list[dict[str, Any]]:
    """Cria semanas comerciais de segunda a sexta, limitadas ao mês."""
    cursor = start
    if cursor.weekday() >= 5:
        cursor += timedelta(days=7 - cursor.weekday())
    periods: list[dict[str, Any]] = []
    number = 1
    while cursor <= end:
        week_end = min(cursor + timedelta(days=4), end)
        # O BI original não abre uma linha para uma semana comercial de
        # apenas um dia; o movimento continua compondo o Total do período.
        if len(_business_days(cursor, week_end)) <= 1:
            break
        periods.append({
            "semana": number,
            "inicio": cursor,
            "termino": week_end,
            "dias_uteis": len(_business_days(cursor, week_end)),
        })
        number += 1
        cursor += timedelta(days=7)
    return periods


def _period_frame(frame: pd.DataFrame | None, start: date, end: date) -> pd.DataFrame:
    if frame is None or frame.empty or "data" not in frame.columns:
        return pd.DataFrame()
    work = frame.copy()
    work["data"] = pd.to_datetime(work["data"], errors="coerce").dt.date
    return work.loc[work["data"].between(start, end, inclusive="both")].copy()


def _client_codes(clients: pd.DataFrame) -> set[int]:
    if clients.empty or "cliente_codigo" not in clients.columns:
        return set()
    return set(pd.to_numeric(clients["cliente_codigo"], errors="coerce").dropna().astype(int).tolist())


def _restrict_clients(frame: pd.DataFrame, codes: set[int]) -> pd.DataFrame:
    if frame.empty or "cliente_codigo" not in frame.columns:
        return frame.copy()
    values = pd.to_numeric(frame["cliente_codigo"], errors="coerce")
    return frame.loc[values.isin(codes)].copy()


def _client_info(clients: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "cliente_codigo", "cliente_nome", "grupo_economico", "vendedor_nome",
        "filial_nome", "segmento_cliente",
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


def _target_value_for_window(targets: pd.DataFrame | None, start: date, end: date, codes: set[int]) -> float:
    if targets is None or targets.empty or not {"data_inicio", "data_fim", "meta_valor"}.issubset(targets.columns):
        return 0.0
    work = targets.copy()
    if "cliente_codigo" in work.columns:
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
        overlap_days = len(_business_days(overlap_start, overlap_end))
        full_days = len(_business_days(row_start, row_end))
        if full_days:
            total += _safe_number(getattr(row, "meta_valor", 0)) * overlap_days / full_days
        elif overlap_start <= overlap_end:
            total += _safe_number(getattr(row, "meta_valor", 0))
    return total


def _target_by_client(targets: pd.DataFrame | None, start: date, end: date, codes: set[int]) -> pd.DataFrame:
    # Sem a chave do cliente não é seguro duplicar uma meta geral em cada
    # linha da carteira; nesse caso ela continua disponível no consolidado.
    if targets is None or targets.empty or "cliente_codigo" not in targets.columns:
        return pd.DataFrame(columns=["cliente_codigo", "meta_valor"])
    rows = []
    for code in sorted(codes):
        rows.append({
            "cliente_codigo": code,
            "meta_valor": _target_value_for_window(targets, start, end, {code}),
        })
    return pd.DataFrame(rows)


def _movement_summary(
    sales: pd.DataFrame,
    quotes: pd.DataFrame,
    returns: pd.DataFrame,
    offered: pd.DataFrame,
    clients: pd.DataFrame,
    targets: pd.DataFrame | None,
    start: date,
    end: date,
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
        sale_by_client = sales_frame.groupby("cliente_codigo", as_index=False).agg(**sale_aggregations)
    else:
        sale_by_client = pd.DataFrame(columns=["cliente_codigo", "venda_bruta", "notas", "produtos_vendidos"])
    return_by_client = returns_frame.groupby("cliente_codigo", as_index=False).agg(
        devolucao=("devolucao", "sum"),
    ) if not returns_frame.empty else pd.DataFrame(columns=["cliente_codigo", "devolucao"])
    quote_by_client = quotes_frame.groupby("cliente_codigo", as_index=False).agg(
        orcamento=("valor_orcado", "sum"),
    ) if not quotes_frame.empty else pd.DataFrame(columns=["cliente_codigo", "orcamento"])
    offered_by_client = offered_frame.groupby("cliente_codigo", as_index=False).agg(
        ofertado=("valor_ofertado", "sum"),
    ) if not offered_frame.empty else pd.DataFrame(columns=["cliente_codigo", "ofertado"])

    if not sales_frame.empty and "margem_contribuicao" in sales_frame.columns:
        margin_by_client = sales_frame.groupby("cliente_codigo", as_index=False)["margem_contribuicao"].sum()
    else:
        margin_by_client = pd.DataFrame(columns=["cliente_codigo", "margem_contribuicao"])

    result = base.merge(sale_by_client, on="cliente_codigo", how="left")
    for frame in (return_by_client, quote_by_client, offered_by_client, margin_by_client, _target_by_client(targets, start, end, codes)):
        result = result.merge(frame, on="cliente_codigo", how="left")
    for column in ["venda_bruta", "produtos_vendidos", "notas", "devolucao", "orcamento", "ofertado", "margem_contribuicao", "meta_valor"]:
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


def _product_rows(product_data: dict[str, pd.DataFrame], codes: set[int]) -> list[dict[str, Any]]:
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
        if "cliente_codigo" in frame.columns:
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


def build_weekly_dashboard(
    snapshot: dict[str, Any],
    clients: pd.DataFrame,
    year: int,
    month: int,
    filters: dict[str, str | None],
    product_data_loader=None,
    include_products: bool = False,
) -> dict[str, Any]:
    start, end = _month_period(year, month)
    data = snapshot.get("data", {})
    codes = _client_codes(clients)
    sales = _restrict_clients(_period_frame(data.get("sales"), start, end), codes)
    quotes = _restrict_clients(_period_frame(data.get("quotes"), start, end), codes)
    returns = _restrict_clients(_period_frame(data.get("returns"), start, end), codes)
    offered = _restrict_clients(_period_frame(data.get("ofertado"), start, end), codes)
    summary_frame = _movement_summary(data.get("sales"), data.get("quotes"), data.get("returns"), data.get("ofertado"), clients, data.get("targets"), start, end)

    workdays = _business_days(start, end)
    elapsed_workdays = len([day for day in workdays if day <= end])
    sales_total = _numeric_sum(summary_frame, "venda")
    target_total = _target_value_for_window(data.get("targets"), start, end, codes)
    projection = sales_total / elapsed_workdays * len(workdays) if elapsed_workdays and workdays else sales_total
    quote_total = _numeric_sum(summary_frame, "orcamento")
    offered_total = _numeric_sum(summary_frame, "ofertado")
    return_total = _numeric_sum(summary_frame, "devolucao")
    margin_available = "margem_contribuicao" in sales.columns
    margin_total = _numeric_sum(summary_frame, "margem_contribuicao") if margin_available else None

    previous_start, previous_end = _month_period(year - 1, month)
    previous_sales_frame = _restrict_clients(_period_frame(data.get("sales"), previous_start, previous_end), codes)
    previous_quotes_frame = _restrict_clients(_period_frame(data.get("quotes"), previous_start, previous_end), codes)
    previous_returns_frame = _restrict_clients(_period_frame(data.get("returns"), previous_start, previous_end), codes)
    previous_sales = _numeric_sum(previous_sales_frame, "venda_bruta")
    previous_returns = _numeric_sum(previous_returns_frame, "devolucao")
    previous_sales -= previous_returns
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
    for week in _weekly_periods(start, end):
        week_sales = _restrict_clients(_period_frame(data.get("sales"), week["inicio"], week["termino"]), codes)
        week_returns = _restrict_clients(_period_frame(data.get("returns"), week["inicio"], week["termino"]), codes)
        week_quotes = _restrict_clients(_period_frame(data.get("quotes"), week["inicio"], week["termino"]), codes)
        week_offered = _restrict_clients(_period_frame(data.get("ofertado"), week["inicio"], week["termino"]), codes)
        week_margin = _numeric_sum(week_sales, "margem_contribuicao") if margin_available else None
        week_sale = _numeric_sum(week_sales, "venda_bruta") - _numeric_sum(week_returns, "devolucao")
        week_target = _target_value_for_window(data.get("targets"), week["inicio"], week["termino"], codes)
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

    info = _client_info(clients)
    segment_frame = info.copy()
    segment_frame["segmento_cliente"] = segment_frame["segmento_cliente"].fillna("").astype(str).str.strip().replace("", "Não informado")
    segment_counts = segment_frame.groupby("segmento_cliente", as_index=False)["cliente_codigo"].nunique().rename(columns={"cliente_codigo": "clientes"})
    segment_total = int(segment_counts["clientes"].sum()) if not segment_counts.empty else 0
    segments = [
        {"segmento": row.segmento_cliente, "clientes": int(row.clientes), "percentual": _ratio(row.clientes, segment_total)}
        for row in segment_counts.sort_values("clientes", ascending=False).itertuples(index=False)
    ]

    daily = []
    target_per_day = target_total / len(workdays) if workdays else 0.0
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        day_sales = _numeric_sum(sales.loc[sales["data"].eq(day)] if not sales.empty else sales, "venda_bruta")
        day_returns = _numeric_sum(returns.loc[returns["data"].eq(day)] if not returns.empty else returns, "devolucao")
        day_quotes = _numeric_sum(quotes.loc[quotes["data"].eq(day)] if not quotes.empty else quotes, "valor_orcado")
        daily.append({"data": day.isoformat(), "label": day.strftime("%d/%m"), "venda": day_sales - day_returns, "orcamento": day_quotes, "meta": target_per_day if day.weekday() < 5 else 0.0})

    evolution = [
        {"rotulo": f"{month:02d}/{year - 1}", "venda": previous_sales, "meta": None, "tipo": "ano_anterior"},
        {"rotulo": f"{month:02d}/{year}", "venda": sales_total, "meta": target_total, "tipo": "atual"},
        {"rotulo": "Projeção", "venda": projection, "meta": target_total, "tipo": "projecao"},
    ]

    response: dict[str, Any] = {
        "periodo": {"ano": year, "mes": month, "rotulo": f"{MONTH_NAMES[month - 1]} / {year}", "inicio": start.isoformat(), "fim": end.isoformat()},
        "fonte": snapshot.get("source"),
        "aviso_fonte": snapshot.get("error"),
        "filtros": {key: (value or "Todos") for key, value in filters.items()},
        "resumo": {
            "venda": sales_total,
            "venda_acumulada": sales_total,
            "venda_ano_anterior": previous_sales,
            "evolucao_venda": _ratio(sales_total - previous_sales, previous_sales),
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
        "vendedores": _group_rows(summary_frame, ["vendedor_nome"]),
        "cruzada": _group_rows(summary_frame, ["filial_nome", "vendedor_nome"]),
        "clientes": _group_rows(summary_frame, ["cliente_nome"]),
        "grafico_vendas": daily,
        "evolucao": evolution,
        "produtos": [],
        "produtos_disponiveis": False,
    }
    if include_products and product_data_loader is not None:
        try:
            product_data, product_source, product_warning = product_data_loader(start, end)
            response["produtos"] = _product_rows(product_data, codes)
            response["produtos_disponiveis"] = bool(response["produtos"])
            response["fonte_produtos"] = product_source
            if product_warning:
                response["aviso_fonte"] = " ".join(message for message in [response.get("aviso_fonte"), product_warning] if message)
        except Exception as exc:  # noqa: BLE001
            response["aviso_fonte"] = " ".join(message for message in [response.get("aviso_fonte"), f"Produtos indisponíveis: {exc}"] if message)
    return response


