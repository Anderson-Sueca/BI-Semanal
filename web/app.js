(() => {
  const state = { view: "weekly", data: null, loading: false, request: 0 };
  const monthNames = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"];
  const defaultPeriod = { year: 2026, month: 11 };
  const palette = ["#a2171c", "#c58c2c", "#4b8e68", "#547ca3", "#8065a8", "#8a6f5b"];
  const $ = (id) => document.getElementById(id);

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[character]));
  }

  function money(value) {
    if (value == null || !Number.isFinite(Number(value))) return "—";
    return new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 }).format(Number(value));
  }

  function number(value) {
    return new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 }).format(Number(value || 0));
  }

  function percent(value) {
    if (value == null || !Number.isFinite(Number(value))) return "—";
    return new Intl.NumberFormat("pt-BR", { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(Number(value));
  }

  function dateLabel(value) {
    if (!value) return "—";
    const parts = String(value).slice(0, 10).split("-");
    return parts.length === 3 ? `${parts[2]}/${parts[1]}/${parts[0].slice(-2)}` : String(value);
  }

  function setText(id, value) {
    const node = $(id);
    if (node) node.textContent = value;
  }

  function setLoading(active, message = "Consultando os dados...") {
    const screen = $("loading-screen");
    if (!screen) return;
    const messageNode = $("loading-message");
    if (messageNode) messageNode.textContent = message;
    screen.classList.toggle("is-hidden", !active);
    document.body.classList.toggle("is-loading", active);
  }

  function signalState(value, kind) {
    if (value == null || !Number.isFinite(Number(value))) return "is-neutral";
    const numberValue = Number(value);
    if (kind === "conversion") return numberValue >= .3 ? "is-positive" : numberValue >= .2 ? "is-warning" : "is-negative";
    if (kind === "margin") return numberValue >= .05 ? "is-positive" : numberValue >= 0 ? "is-warning" : "is-negative";
    if (kind === "target") return numberValue >= 1 ? "is-positive" : numberValue >= .7 ? "is-warning" : "is-negative";
    return numberValue >= 0 ? "is-positive" : "is-negative";
  }

  function setSignal(id, value, kind) {
    const node = $(id);
    if (!node) return;
    node.className = `weekly-light ${signalState(value, kind)}`;
  }

  function setTone(id, value, kind) {
    const node = $(id);
    if (!node) return;
    node.classList.remove("is-positive", "is-warning", "is-negative", "is-neutral");
    node.classList.add(signalState(value, kind));
  }

  function signalMarkup(value, kind) {
    const stateClass = signalState(value, kind);
    const glyph = stateClass === "is-positive" ? "▲" : stateClass === "is-warning" ? "■" : stateClass === "is-negative" ? "▼" : "•";
    const meaning = stateClass === "is-positive" ? "Condição positiva" : stateClass === "is-warning" ? "Condição de atenção" : stateClass === "is-negative" ? "Condição crítica" : "Sem informação suficiente";
    const metric = kind === "margin" ? "Margem de contribuição" : kind === "conversion" ? "Conversão" : "Evolução";
    return `<span class="weekly-signal ${stateClass}" title="${metric}: ${meaning}" aria-label="${metric}: ${meaning}">${glyph}</span>`;
  }

  function dataBar(value, maximum) {
    const width = maximum > 0 ? Math.max(3, Math.min(100, Number(value || 0) / maximum * 100)) : 0;
    return `<span class="weekly-bar-cell" title="${money(value)}"><span class="weekly-data-bar" style="width:${width.toFixed(1)}%"></span><span class="weekly-bar-value">${money(value)}</span></span>`;
  }

  function active() {
    return true;
  }

  function query(view) {
    const params = new URLSearchParams();
    const year = Number($("filter-year")?.value) || defaultPeriod.year;
    const month = Number($("filter-month")?.value) || defaultPeriod.month;
    params.set("year", String(year));
    params.set("month", String(month));
    params.set("view", view || state.view);
    [["vendedor", "filter-seller"], ["filial", "filter-branch"], ["status", "filter-status"], ["flag", "filter-flag"]].forEach(([key, id]) => {
      const value = $(id)?.value;
      if (value && value !== "Todos") params.set(key, value);
    });
    const client = $("filter-client")?.value.trim();
    if (client) params.set("cliente", client);
    return params;
  }

  async function fetchData(view) {
    const response = await fetch("/api/bi-semanal?" + query(view).toString(), { cache: "no-store" });
    if (!response.ok) throw new Error("Não foi possível carregar o BI Semanal (" + response.status + ")");
    return response.json();
  }

  function fillSelect(id, options) {
    const select = $(id);
    if (!select || !Array.isArray(options)) return;
    const current = select.value;
    select.innerHTML = options.map((option) => {
      const value = typeof option === "object" ? option.value : option;
      const label = typeof option === "object" ? option.label : option;
      return `<option value="${escapeHtml(value)}">${escapeHtml(label)}</option>`;
    }).join("");
    if (options.some((option) => String(typeof option === "object" ? option.value : option) === current)) {
      select.value = current;
      return;
    }
    const defaultValue = id === "filter-year" ? String(defaultPeriod.year) : id === "filter-month" ? String(defaultPeriod.month) : "";
    if (options.some((option) => String(typeof option === "object" ? option.value : option) === defaultValue)) select.value = defaultValue;
  }

  async function loadFilters() {
    const year = Number($("filter-year")?.value) || defaultPeriod.year;
    const month = Number($("filter-month")?.value) || defaultPeriod.month;
    const response = await fetch(`/api/filters?year=${year}&month=${month}`, { cache: "no-store" });
    if (!response.ok) throw new Error("Não foi possível carregar os filtros (" + response.status + ")");
    const data = await response.json();
    fillSelect("filter-year", (data.anos || []).map((value) => ({ value, label: String(value) })));
    fillSelect("filter-month", data.meses || []);
    fillSelect("filter-seller", (data.vendedores || []).map((value) => ({ value, label: value })));
    fillSelect("filter-branch", (data.filiais || []).map((value) => ({ value, label: value })));
    fillSelect("filter-status", (data.status || []).map((value) => ({ value, label: value })));
    fillSelect("filter-flag", data.flags || []);
  }

  function showWarning(message) {
    const warning = $("weekly-warning");
    if (!warning) return;
    warning.hidden = !message;
    warning.textContent = message || "";
  }

  function renderKpis(data) {
    const summary = data.resumo || {};
    setText("weekly-period", data.periodo?.rotulo || "—");
    setText("weekly-source", "Fonte: " + (data.fonte || "—"));
    setText("weekly-month-context", data.periodo?.mes ? monthNames[Number(data.periodo.mes) - 1] : "—");
    setText("weekly-year-context", data.periodo?.ano || "—");
    setText("weekly-days-useful", number(summary.dias_uteis));
    setText("weekly-days-worked", number(summary.dias_trabalhados));
    setText("weekly-days-remaining", number(summary.dias_restantes));
    setText("weekly-kpi-sales", money(summary.venda));
    setText("weekly-kpi-sales-previous", money(summary.venda_ano_anterior));
    setText("weekly-kpi-sales-evolution", percent(summary.evolucao_venda));
    setText("weekly-kpi-accumulated", money(summary.venda_acumulada));
    setText("weekly-kpi-accumulated-previous", money(summary.venda_acumulada_ano_anterior ?? summary.venda_ano_anterior));
    setText("weekly-kpi-accumulated-evolution", percent(summary.evolucao_venda_acumulada ?? summary.evolucao_venda));
    setText("weekly-kpi-target", money(summary.meta));
    setText("weekly-kpi-target-realized", percent(summary.meta_realizado));
    setText("weekly-kpi-target-gap", money(summary.meta_falta));
    setText("weekly-kpi-projection", money(summary.projecao));
    setText("weekly-kpi-projection-realized", percent(summary.projecao_realizado));
    setText("weekly-kpi-budget", money(summary.orcamento));
    setText("weekly-kpi-budget-conversion", percent(summary.conversao_orcamento));
    setText("weekly-kpi-budget-previous", money(summary.orcamento_ano_anterior));
    setText("weekly-kpi-budget-evolution", percent(summary.evolucao_orcamento));
    setText("weekly-kpi-mc", summary.margem_disponivel ? percent(summary.percentual_mc) : "—");
    setText("weekly-kpi-mc-previous", summary.margem_disponivel ? percent(summary.percentual_mc_ano_anterior) : "—");
    setText("weekly-kpi-mc-evolution", summary.margem_disponivel ? percent(summary.evolucao_mc) : "—");
    setText("weekly-days-context", `${number(summary.dias_trabalhados)} dias trabalhados · ${number(summary.dias_restantes)} restantes`);
    setSignal("weekly-kpi-sales-light", summary.evolucao_venda, "evolution");
    setSignal("weekly-kpi-accumulated-light", summary.evolucao_venda_acumulada ?? summary.evolucao_venda, "evolution");
    setSignal("weekly-kpi-target-light", summary.meta_realizado, "target");
    setSignal("weekly-kpi-projection-light", summary.projecao_realizado, "target");
    setSignal("weekly-kpi-budget-light", summary.conversao_orcamento, "conversion");
    setSignal("weekly-kpi-mc-light", summary.percentual_mc, "margin");
    setTone("weekly-kpi-sales-evolution", summary.evolucao_venda, "evolution");
    setTone("weekly-kpi-accumulated-evolution", summary.evolucao_venda_acumulada ?? summary.evolucao_venda, "evolution");
    setTone("weekly-kpi-budget-conversion", summary.conversao_orcamento, "conversion");
    setTone("weekly-kpi-budget-evolution", summary.evolucao_orcamento, "evolution");
    setTone("weekly-kpi-mc", summary.percentual_mc, "margin");
    setTone("weekly-kpi-mc-evolution", summary.evolucao_mc, "evolution");

    setText("weekly-side-sales", money(summary.venda));
    setText("weekly-side-sales-previous", money(summary.venda_ano_anterior));
    setText("weekly-side-sales-evolution", percent(summary.evolucao_venda));
    setText("weekly-side-target", money(summary.meta));
    setText("weekly-side-target-realized", percent(summary.meta_realizado));
    setText("weekly-side-target-gap", money(summary.meta_falta));
    const targetProgress = $("weekly-side-target-progress");
    if (targetProgress) {
      const realized = Number(summary.meta_realizado);
      targetProgress.style.width = `${Number.isFinite(realized) ? Math.max(0, Math.min(100, realized * 100)).toFixed(1) : 0}%`;
      targetProgress.title = `Realizado: ${percent(summary.meta_realizado)}`;
    }
    setText("weekly-side-projection", money(summary.projecao));
    setText("weekly-side-projection-realized", percent(summary.projecao_realizado));
    setText("weekly-side-budget", money(summary.orcamento));
    setText("weekly-side-budget-previous", money(summary.orcamento_ano_anterior));
    setText("weekly-side-budget-evolution", percent(summary.evolucao_orcamento));
    setText("weekly-side-mc", summary.margem_disponivel ? percent(summary.percentual_mc) : "—");
    setText("weekly-side-mc-previous", summary.margem_disponivel ? percent(summary.percentual_mc_ano_anterior) : "—");
    setText("weekly-side-mc-evolution", summary.margem_disponivel ? percent(summary.evolucao_mc) : "—");
    setText("weekly-side-conversion", percent(summary.conversao_orcamento));
    setSignal("weekly-side-sales-light", summary.evolucao_venda, "evolution");
    setSignal("weekly-side-target-light", summary.meta_realizado, "target");
    setSignal("weekly-side-projection-light", summary.projecao_realizado, "target");
    setSignal("weekly-side-budget-light", summary.conversao_orcamento, "conversion");
    setSignal("weekly-side-mc-light", summary.percentual_mc, "margin");
    setSignal("weekly-side-conversion-light", summary.conversao_orcamento, "conversion");
    setTone("weekly-side-sales-evolution", summary.evolucao_venda, "evolution");
    setTone("weekly-side-budget-evolution", summary.evolucao_orcamento, "evolution");
    setTone("weekly-side-mc", summary.percentual_mc, "margin");
    setTone("weekly-side-mc-evolution", summary.evolucao_mc, "evolution");
    setTone("weekly-side-conversion", summary.conversao_orcamento, "conversion");

    setText("weekly-stat-returns", money(summary.devolucao));
    setText("weekly-stat-quotes-count", number(summary.orcamentos));
    setText("weekly-stat-quotes-previous", number(summary.orcamentos_ano_anterior));
    setText("weekly-stat-products-count", number(summary.produtos_vendidos));
    setText("weekly-stat-clients-count", number(summary.clientes_com_venda));
    setText("weekly-stat-notes-count", number(summary.notas));
    setText("weekly-stat-notes-previous", number(summary.notas_ano_anterior));
    setText("weekly-stat-ticket-client", money(summary.ticket_medio_cliente));
    setText("weekly-stat-ticket-client-previous", money(summary.ticket_medio_cliente_ano_anterior));
    setText("weekly-stat-ticket-note", money(summary.ticket_medio_nota));
    setText("weekly-stat-ticket-note-previous", money(summary.ticket_medio_nota_ano_anterior));
    setText("weekly-stat-daily-target", money(summary.meta_dia));
  }

  function updateFunnel(data) {
    const summary = data.resumo || {};
    const consulted = Number(summary.orcamento || 0);
    const offered = Number(summary.ofertado || 0);
    const sold = Number(summary.venda || 0);
    const ratio = (numerator, denominator) => denominator > 0 ? numerator / denominator : null;
    const offeredToConsulted = ratio(offered, consulted);
    const soldToOffered = ratio(sold, offered);
    const soldToConsulted = ratio(sold, consulted);
    const unoffered = Math.max(consulted - offered, 0);
    const unconverted = Math.max(offered - sold, 0);
    const unofferedRate = ratio(unoffered, consulted);
    const unconvertedRate = ratio(unconverted, offered);
    const maxValue = Math.max(consulted, offered, sold, 1);
    const setBar = (id, value) => {
      const node = $(id);
      if (node) node.style.width = `${Math.max(0, Math.min(100, value / maxValue * 100)).toFixed(1)}%`;
    };
    setText("weekly-funnel-period", data.periodo?.rotulo || "Período selecionado");
    setText("weekly-funnel-consulted-value", money(consulted));
    setText("weekly-funnel-offered-value", money(offered));
    setText("weekly-funnel-sold-value", money(sold));
    setText("weekly-funnel-consulted-rate", consulted ? "100%" : "—");
    setText("weekly-funnel-offered-rate", percent(offeredToConsulted));
    setText("weekly-funnel-sold-rate", percent(soldToConsulted));
    setText("weekly-funnel-ratio-oc", percent(offeredToConsulted));
    setText("weekly-funnel-ratio-vo", percent(soldToOffered));
    setText("weekly-funnel-ratio-vc", percent(soldToConsulted));
    setText("weekly-funnel-unoffered-value", money(unoffered));
    setText("weekly-funnel-unoffered-rate", `${percent(unofferedRate)} do consultado`);
    setText("weekly-funnel-unconverted-value", money(unconverted));
    setText("weekly-funnel-unconverted-rate", `${percent(unconvertedRate)} do ofertado`);
    setBar("weekly-funnel-consulted-bar", consulted);
    setBar("weekly-funnel-offered-bar", offered);
    setBar("weekly-funnel-sold-bar", sold);
  }

  function renderFunnelView(data) {
    const content = $("weekly-view-content");
    const template = $("weekly-funnel-template");
    if (!content || !template) return;
    content.innerHTML = template.innerHTML;
    updateFunnel(data);
  }

  function renderWeeklyTable(data) {
    const content = $("weekly-view-content");
    if (!content) return;
    const rows = data.semanas || [];
    const summary = data.resumo || {};
    const maxSale = Math.max(1, ...rows.map((row) => Number(row.venda || 0)));
    const maxBudget = Math.max(1, ...rows.map((row) => Number(row.orcamento || 0)));
    const total = rows.reduce((acc, row) => {
      ["venda", "meta", "orcamento", "ofertado"].forEach((key) => { acc[key] += Number(row[key] || 0); });
      acc.mc = acc.mc == null || row.percentual_mc == null ? null : acc.mc + Number(row.percentual_mc || 0) * Number(row.venda || 0);
      acc.vendaBase += Number(row.venda || 0);
      return acc;
    }, { venda: 0, meta: 0, orcamento: 0, ofertado: 0, mc: 0, vendaBase: 0 });
    const body = rows.map((row) => `<tr><td class="weekly-week-label">${number(row.semana)}</td><td>${dateLabel(row.inicio)}</td><td>${dateLabel(row.termino)}</td><td>${dataBar(row.venda, maxSale)}</td><td>${dataBar(row.orcamento, maxBudget)}</td><td class="weekly-signal-cell">${signalMarkup(row.conversao_orcamento, "conversion")}<strong>${percent(row.conversao_orcamento)}</strong></td><td class="weekly-signal-cell">${signalMarkup(row.percentual_mc, "margin")}<strong>${percent(row.percentual_mc)}</strong></td></tr>`).join("");
    const totalSale = Number(summary.venda ?? total.venda);
    const totalBudget = Number(summary.orcamento ?? total.orcamento);
    const totalMargin = summary.percentual_mc ?? (total.vendaBase ? total.mc / total.vendaBase : null);
    const totalConversion = summary.conversao_orcamento ?? (totalBudget ? totalSale / totalBudget : null);
    const periodEnd = data.periodo?.fim || (rows.length ? rows[rows.length - 1].termino : null);
    const totalRow = `<tr class="weekly-total-row"><td>Total</td><td>${rows.length ? dateLabel(rows[0].inicio) : "—"}</td><td>${dateLabel(periodEnd)}</td><td>${dataBar(totalSale, maxSale)}</td><td>${dataBar(totalBudget, maxBudget)}</td><td class="weekly-signal-cell">${signalMarkup(totalConversion, "conversion")}<strong>${percent(totalConversion)}</strong></td><td class="weekly-signal-cell">${signalMarkup(totalMargin, "margin")}<strong>${percent(totalMargin)}</strong></td></tr>`;
    const periodLabel = escapeHtml(data.periodo?.rotulo || "Período selecionado");
    const daysLabel = `${number(summary.dias_trabalhados)} dias trabalhados · ${number(summary.dias_restantes)} restantes`;
    content.innerHTML = `<div class="weekly-panel-heading"><div><span class="section-kicker">Resultado por período</span><h3>Performance da semana</h3><p>Vendas e meta distribuídas nos dias úteis do mês.</p></div><div class="weekly-panel-context"><span class="context-chip">${periodLabel}</span><span class="context-chip">${daysLabel}</span></div></div><div class="weekly-table-wrap"><table class="weekly-table"><thead><tr><th>Semana</th><th>Início</th><th>Término</th><th>Venda</th><th>Orçamento</th><th>% Conversão</th><th>% MC</th></tr></thead><tbody>${body}${totalRow}</tbody></table></div>`;
  }

  function renderWeeklyDetail(data) {
    const rows = data.semanas || [];
    if (!rows.length) {
      $("weekly-view-content").innerHTML = `<div class="weekly-empty">Nenhuma semana comercial encontrada para o período selecionado.</div>`;
      return;
    }
    const body = rows.map((row) => `<tr><td>Semana ${number(row.semana)}</td><td>${number(row.dias_uteis)}</td><td>${money(row.venda)}</td><td>${money(row.orcamento)}</td><td>${money(row.ofertado)}</td><td>${money(row.meta)}</td><td>${number(row.clientes)}</td><td>${number(row.notas)}</td></tr>`).join("");
    $("weekly-view-content").innerHTML = `<div class="weekly-detail-heading"><div><h3>Detalhamento semanal</h3><p>Resumo operacional por semana comercial, com clientes positivados e notas emitidas.</p></div><span class="context-chip">${number(rows.length)} semanas</span></div><div class="weekly-detail-table-wrap"><table class="weekly-detail-table"><thead><tr><th>Semana</th><th>Dias úteis</th><th>Venda</th><th>Orçamento</th><th>Ofertado</th><th>Meta</th><th>Clientes</th><th>Notas</th></tr></thead><tbody>${body}</tbody></table></div>`;
  }

  function renderSegments(data) {
    const rows = data.segmentos || [];
    const total = rows.reduce((sum, row) => sum + Number(row.clientes || 0), 0);
    let cursor = 0;
    const stops = rows.map((row, index) => {
      const start = cursor;
      cursor += total ? Number(row.clientes || 0) / total * 360 : 0;
      return `${palette[index % palette.length]} ${start}deg ${cursor}deg`;
    });
    const donut = $("weekly-segment-donut");
    donut.style.background = `conic-gradient(${stops.length ? stops.join(", ") : "#dfe2e6 0deg 360deg"})`;
    donut.innerHTML = `<div class="weekly-donut-center"><strong>${number(total)}</strong><span>clientes</span></div>`;
    donut.title = rows.length ? rows.map((row) => `${row.segmento}: ${number(row.clientes)} (${percent(row.percentual)})`).join(" · ") : "Sem segmentos no contexto selecionado";
    $("weekly-segment-legend").innerHTML = rows.length ? rows.map((row, index) => `<div class="weekly-legend-item" title="${escapeHtml(row.segmento)}: ${number(row.clientes)} clientes (${percent(row.percentual)})"><span><i style="background:${palette[index % palette.length]}"></i>${escapeHtml(row.segmento)}</span><b>${number(row.clientes)} · ${percent(row.percentual)}</b></div>`).join("") : `<div class="weekly-empty">Sem segmentos no contexto selecionado.</div>`;
  }

  function detailColumns(view) {
    if (view === "products") return [["produto_nome", "Produto"], ["marca", "Marca"], ["familia", "Família"], ["venda", "Venda"], ["meta", "Meta"], ["realizado_meta", "% Meta"], ["consultado", "Consultado"], ["ofertado", "Ofertado"], ["conversao_ofertado", "% V/O"]];
    return [["nome", view === "cross" ? "Filial · Vendedor" : view === "clients" ? "Cliente" : "Vendedor"], ["venda", "Venda"], ["meta", "Meta"], ["realizado_meta", "% Meta"], ["orcamento", "Orçamento"], ["ofertado", "Ofertado"], ["conversao_orcamento", "% V/Oç"], ["clientes", "Clientes"], ["notas", "Notas"], ["percentual_mc", "% MC"]];
  }

  function detailValue(row, key) {
    if (key.includes("percentual") || key.startsWith("realizado") || key.startsWith("conversao")) return percent(row[key]);
    if (["venda", "meta", "orcamento", "ofertado", "consultado", "devolucao"].includes(key)) return money(row[key]);
    if (["clientes", "notas", "produto_codigo"].includes(key)) return number(row[key]);
    return escapeHtml(row[key] || "Não informado");
  }

  function renderDetailTable(data) {
    const rows = state.view === "seller" ? data.vendedores : state.view === "cross" ? data.cruzada : state.view === "clients" ? data.clientes : data.produtos;
    if (!rows?.length) {
      const message = state.view === "products" ? "A base de produtos não retornou movimento para os filtros selecionados." : "Nenhum movimento encontrado para os filtros selecionados.";
      $("weekly-view-content").innerHTML = `<div class="weekly-empty">${message}</div>`;
      return;
    }
    const columns = detailColumns(state.view);
    const head = columns.map(([, label]) => `<th>${label}</th>`).join("");
    const body = rows.map((row) => `<tr>${columns.map(([key]) => `<td>${detailValue(row, key)}</td>`).join("")}</tr>`).join("");
    const title = state.view === "products" ? "Produtos vendidos e no funil" : state.view === "seller" ? "Performance por vendedor" : state.view === "cross" ? "Performance por filial e vendedor" : "Performance da carteira";
    $("weekly-view-content").innerHTML = `<div class="weekly-detail-heading"><div><h3>${title}</h3><p>Valores respeitando o período, a carteira e os filtros selecionados.</p></div><span class="context-chip">${number(rows.length)} linhas</span></div><div class="weekly-detail-table-wrap"><table class="weekly-detail-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
  }

  function chartPath(values, x, y) {
    return values.map((value, index) => `${index ? "L" : "M"}${x(index).toFixed(1)} ${y(value).toFixed(1)}`).join(" ");
  }

  function renderSalesChart(data) {
    const rows = data.grafico_vendas || [];
    if (!rows.length) { $("weekly-view-content").innerHTML = `<div class="weekly-empty">Não há dados diários para desenhar o gráfico.</div>`; return; }
    const width = 920; const height = 270; const left = 48; const right = 18; const top = 18; const bottom = 35; const plotWidth = width - left - right; const plotHeight = height - top - bottom;
    const max = Math.max(1, ...rows.flatMap((row) => [Number(row.venda || 0), Number(row.orcamento || 0), Number(row.meta || 0)]));
    const x = (index) => left + (rows.length === 1 ? plotWidth / 2 : index * plotWidth / (rows.length - 1));
    const y = (value) => top + plotHeight - Number(value || 0) / max * plotHeight;
    const grid = [0, .25, .5, .75, 1].map((ratio) => `<line class="weekly-chart-grid" x1="${left}" y1="${y(max * ratio)}" x2="${width - right}" y2="${y(max * ratio)}"></line><text class="weekly-chart-label" x="5" y="${y(max * ratio) + 4}">${escapeHtml(money(max * ratio))}</text>`).join("");
    const labels = rows.map((row, index) => index % Math.max(1, Math.ceil(rows.length / 10)) === 0 ? `<text class="weekly-chart-label" x="${x(index)}" y="${height - 10}" text-anchor="middle">${escapeHtml(row.label)}</text>` : "").join("");
    const points = rows.map((row, index) => `<circle class="weekly-chart-point-sales" cx="${x(index)}" cy="${y(row.venda)}" r="3"><title>${escapeHtml(row.label)} · Venda ${escapeHtml(money(row.venda))}</title></circle>`).join("");
    const budgetPoints = rows.map((row, index) => `<circle class="weekly-chart-point-budget" cx="${x(index)}" cy="${y(row.orcamento)}" r="2"><title>${escapeHtml(row.label)} · Orçamento ${escapeHtml(money(row.orcamento))}</title></circle>`).join("");
    $("weekly-view-content").innerHTML = `<div class="weekly-detail-heading"><div><h3>Evolução diária de vendas</h3><p>Venda líquida estimada e orçamento registrado por dia.</p></div><span class="context-chip">${number(rows.length)} dias</span></div><div class="weekly-chart-wrap"><svg class="weekly-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="Gráfico diário de vendas e orçamento"><g>${grid}</g><line class="weekly-chart-axis" x1="${left}" y1="${top + plotHeight}" x2="${width - right}" y2="${top + plotHeight}"></line><path class="weekly-chart-line-sales" d="${chartPath(rows.map((row) => row.venda), x, y)}"></path><path class="weekly-chart-line-budget" d="${chartPath(rows.map((row) => row.orcamento), x, y)}"></path>${points}${budgetPoints}${labels}</svg><div class="weekly-chart-legend"><span><i class="sales"></i>Venda</span><span><i class="budget"></i>Orçamento</span></div></div>`;
  }

  function renderEvolution(data) {
    const rows = data.evolucao || [];
    $("weekly-view-content").innerHTML = `<div class="weekly-detail-heading"><div><h3>Evolução e projeção</h3><p>Comparação do mês atual, ano anterior e ritmo projetado para o fechamento.</p></div></div><div class="weekly-evolution-cards">${rows.map((row) => `<article class="weekly-evolution-card ${row.tipo === "atual" ? "is-current" : row.tipo === "projecao" ? "is-projection" : ""}"><span>${escapeHtml(row.rotulo)}</span><strong>${money(row.venda)}</strong><small>${row.meta == null ? "Referência histórica" : `Meta ${money(row.meta)} · ${percent(row.meta ? row.venda / row.meta : null)}`}</small></article>`).join("")}</div>`;
  }

  function renderView(data) {
    if (state.view === "weekly") renderWeeklyTable(data);
    else if (state.view === "funnel") renderFunnelView(data);
    else if (["seller", "cross", "clients", "products"].includes(state.view)) renderDetailTable(data);
    else if (state.view === "sales") renderSalesChart(data);
    else renderEvolution(data);
  }

  function render(data) {
    state.data = data;
    renderKpis(data);
    renderSegments(data);
    renderView(data);
    showWarning(data.aviso_fonte || "");
  }

  async function load(view = state.view, force = false) {
    if (!active()) return;
    if (state.data && !force && state.view === view && view !== "products") { renderView(state.data); return; }
    state.view = view;
    const request = ++state.request;
    $("weekly-view-content").innerHTML = `<div class="product-detail-loading">Consultando os dados do BI Semanal...</div>`;
    try {
      const data = await fetchData(view);
      if (request !== state.request || !active()) return;
      render(data);
    } catch (error) {
      if (request !== state.request) return;
      showWarning(error.message);
      $("weekly-view-content").innerHTML = `<div class="weekly-empty">${escapeHtml(error.message)}</div>`;
    }
  }

  function setView(view) {
    state.view = view || "weekly";
    document.querySelector(".weekly-card")?.classList.toggle("is-alt-view", state.view !== "weekly");
    document.querySelectorAll("[data-weekly-view]").forEach((button) => {
      const isActive = button.dataset.weeklyView === state.view;
      button.classList.toggle("is-active", isActive);
      button.setAttribute("aria-selected", isActive ? "true" : "false");
    });
    load(state.view);
  }

  function boot() {
    document.querySelector(".weekly-card")?.classList.toggle("is-alt-view", state.view !== "weekly");
    document.querySelectorAll("[data-weekly-view]").forEach((button) => button.addEventListener("click", () => setView(button.dataset.weeklyView)));
    ["filter-year", "filter-month"].forEach((id) => {
      $(id)?.addEventListener("change", () => {
        state.data = null;
        setLoading(true, "Atualizando o período...");
        load(state.view, true).finally(() => setLoading(false));
      });
    });
    let filterReturnFocus = null;
    const openFilters = () => {
      filterReturnFocus = document.activeElement;
      $("filters-modal").hidden = false;
      $("filters-open").setAttribute("aria-expanded", "true");
      window.requestAnimationFrame(() => $("filters-close")?.focus());
    };
    const closeFilters = () => {
      $("filters-modal").hidden = true;
      $("filters-open").setAttribute("aria-expanded", "false");
      if (filterReturnFocus && typeof filterReturnFocus.focus === "function") filterReturnFocus.focus();
    };
    $("filters-open")?.addEventListener("click", openFilters);
    $("filters-close")?.addEventListener("click", closeFilters);
    $("filters-backdrop")?.addEventListener("click", closeFilters);
    $("apply-button")?.addEventListener("click", () => {
      state.data = null;
      closeFilters();
      setLoading(true, "Aplicando os filtros...");
      load(state.view, true).finally(() => setLoading(false));
    });
    $("filter-client")?.addEventListener("keydown", (event) => {
      if (event.key === "Enter") $("apply-button")?.click();
    });
    setLoading(true, "Consultando os dados...");
    loadFilters().then(() => load(state.view, true)).catch((error) => {
      showWarning(error.message);
      return load(state.view, true);
    }).finally(() => setLoading(false));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();


