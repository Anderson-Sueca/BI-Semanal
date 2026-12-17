(() => {
  const state = {
    view: "weekly",
    data: null,
    loading: false,
    request: 0,
    sellerColumns: null,
    sellerSortKey: "venda_grupo",
    sellerSortDirection: "desc",
    clientColumns: null,
    clientSortKey: "venda",
    clientSortDirection: "desc",
    clientComparisonPeriods: null,
    clientDrilldowns: new Map(),
    availableYears: [],
    availableMonths: [],
    viewCache: new Map(),
  };
  const monthNames = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"];
  const defaultPeriod = { year: 2026, month: 11 };
  const palette = ["#a2171c", "#c58c2c", "#4b8e68", "#547ca3", "#8065a8", "#8a6f5b"];
  const $ = (id) => document.getElementById(id);

  function readScrollPosition(node) {
    return node ? { top: node.scrollTop, left: node.scrollLeft } : null;
  }

  function restoreScrollPosition(node, position) {
    if (!node || !position) return;
    const restore = () => {
      if (!node.isConnected) return;
      node.scrollTop = position.top;
      node.scrollLeft = position.left;
    };
    restore();
    if (typeof window.requestAnimationFrame === "function") window.requestAnimationFrame(restore);
    if (typeof window.setTimeout === "function") window.setTimeout(restore, 0);
  }

  const sellerColumnDefinitions = [
    ["vendedor_nome", "Vendedor", "text"],
    ["filial_nome", "Filial do Vendedor", "text"],
    ["venda_grupo", "Venda Grupo", "money"],
    ["venda_filial", "Venda Filial", "money"],
    ["venda_ano_anterior", "Ano Anterior", "money"],
    ["evolucao_venda", "Evolução Venda", "percent"],
    ["orcamento", "Orçamento", "money"],
    ["evolucao_orcamento", "Evolução Orçamento", "percent"],
    ["orcamentos", "N° Orçamentos", "number"],
    ["orcamentos_ano_anterior", "N° Orçamentos Ano Anterior", "number"],
    ["conversao_orcamento", "% Conversão", "percent"],
    ["percentual_mc", "%MC", "percent"],
    ["meta", "Meta", "money"],
    ["falta_meta", "Falta Meta", "money"],
    ["percentual_falta_meta", "%Falta Meta", "percent"],
    ["meta_dia", "Meta dia", "money"],
    ["media_diaria", "Média Diaria", "money"],
    ["projecao", "Projeção", "money"],
    ["percentual_projecao", "%Projeção", "percent"],
    ["notas", "N° Notas Emitidas", "number"],
    ["notas_ano_anterior", "N° Notas Emitidas Ano Anterior", "number"],
    ["evolucao_notas", "Evolução N° Notas Emitidas", "percent"],
    ["ticket_medio_nota", "TM por Nota", "money"],
    ["ticket_medio_nota_ano_anterior", "TM por Nota Ano Anterior", "money"],
    ["evolucao_ticket_nota", "TM por Nota Evolução", "percent"],
    ["clientes", "N° Clientes C/Venda", "number"],
    ["clientes_ano_anterior", "N° Clientes C/Venda Ano Ant", "number"],
    ["evolucao_clientes", "Evolução N° Clientes", "percent"],
    ["ticket_medio_cliente", "TM por Cliente", "money"],
    ["ticket_medio_cliente_ano_anterior", "TM por Cliente Ano Anterior", "money"],
    ["evolucao_ticket_cliente", "TM por Cliente Evolução", "percent"],
    ["produtos_vendidos", "Qtd Produtos Vendidos", "number"],
    ["produtos_vendidos_ano_anterior", "Qtd Produtos Vendidos Ano Anterior", "number"],
    ["numero_produtos", "N° Produtos", "number"],
    ["numero_produtos_ano_anterior", "N° Produtos Ano Anterior", "number"],
    ["evolucao_produtos", "Evolução Produtos", "percent"],
  ];
  const clientColumnDefinitions = [
    ["cliente_nome", "Cliente", "text"],
    ["segmento_cliente", "Segmento", "text"],
    ["venda", "Venda", "money"],
    ["acumulado", "Acumulado", "money"],
    ["acumulado_ano_anterior", "Acumulado Ano Anterior", "money"],
    ["comparativo_venda", "Comparativo Venda", "money"],
    ["diferenca_comparativo", "Diferença Comparativo", "money"],
    ["percentual_participacao", "% Participação", "percent"],
    ["percentual_participacao_acumulado", "% Participação Acumulado", "percent"],
    ["evolucao_acumulado", "Evolução Acumulado", "percent"],
    ["orcamento", "Orçamento", "money"],
    ["conversao_orcamento", "% Conversão", "percent"],
    ["percentual_mc", "%MC", "percent"],
    ["vendedor_carteira", "Vendedor Carteira", "text"],
  ];

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[character]));
  }

  function money(value) {
    if (value == null || !Number.isFinite(Number(value))) return "—";
    return new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 }).format(Number(value));
  }

  function compactMoney(value) {
    if (value == null || !Number.isFinite(Number(value))) return "—";
    const numeric = Number(value);
    const absolute = Math.abs(numeric);
    if (absolute >= 1e9) return `R$ ${(numeric / 1e9).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} bi`;
    if (absolute >= 1e6) return `R$ ${(numeric / 1e6).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} mi`;
    if (absolute >= 1e3) return `R$ ${(numeric / 1e3).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} mil`;
    return money(numeric);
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
    if (kind === "evolution") return numberValue >= .2 ? "is-positive" : numberValue >= 0 ? "is-warning" : "is-negative";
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

  function signalMarkup(value, kind, visual = "triangle") {
    const stateClass = signalState(value, kind);
    const arrowPaths = {
      "is-positive": "M12 19V5M12 5l-5 5M12 5l5 5",
      "is-warning": "M5 12h14M19 12l-5-5M19 12l-5 5",
      "is-negative": "M12 5v14M12 19l-5-5M12 19l5-5",
      "is-neutral": "M12 6v12",
    };
    const trianglePaths = {
      "is-positive": "M12 3L20 18H4L12 3Z",
      "is-warning": "M4 9H20V15H4V9Z",
      "is-negative": "M4 6H20L12 21L4 6Z",
      "is-neutral": "M12 5v14",
    };
    const path = (visual === "arrow" ? arrowPaths : trianglePaths)[stateClass];
    const icon = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"></path></svg>`;
    const meaning = stateClass === "is-positive" ? "Condição positiva" : stateClass === "is-warning" ? "Condição de atenção" : stateClass === "is-negative" ? "Condição crítica" : "Sem informação suficiente";
    const metric = kind === "margin" ? "Margem de contribuição" : kind === "conversion" ? "Conversão" : kind === "evolution" ? "Evolução" : "Indicador";
    const visualClass = visual === "arrow" ? "weekly-signal-arrow" : "weekly-signal-triangle";
    return `<span class="weekly-signal ${visualClass} ${stateClass}" title="${metric}: ${meaning}" aria-label="${metric}: ${meaning}">${icon}</span>`;
  }

  function dataBar(value, maximum) {
    const width = maximum > 0 ? Math.max(3, Math.min(100, Number(value || 0) / maximum * 100)) : 0;
    return `<span class="weekly-bar-cell" title="${money(value)}"><span class="weekly-data-bar" style="width:${width.toFixed(1)}%"></span><span class="weekly-bar-value">${money(value)}</span></span>`;
  }

  function active() {
    return true;
  }

  function query(view, refresh = false) {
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
    if ((view || state.view) === "clients" && Array.isArray(state.clientComparisonPeriods)) {
      params.set("cliente_comparativos", state.clientComparisonPeriods.join(","));
    }
    if (refresh) params.set("refresh", "1");
    return params;
  }

  async function fetchData(view, refresh = false) {
    const response = await fetch("/api/bi-semanal?" + query(view, refresh).toString(), { cache: "no-store" });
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
    state.availableYears = (data.anos || []).map((value) => Number(value)).filter((value) => Number.isFinite(value));
    state.availableMonths = (data.meses || []).filter((option) => Number(option?.value ?? option) > 0).map((option) => ({ value: Number(option.value ?? option), label: option.label || monthNames[Number(option.value ?? option) - 1] }));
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
    const periodLabel = data.periodo?.rotulo || "Período selecionado";
    const percentOrDash = (value) => percent(value);
    setText("cov2-period", periodLabel);
    setText("cov2-consulted-value", money(consulted));
    setText("cov2-offered-value", money(offered));
    setText("cov2-sold-value", money(sold));
    setText("cov2-ratio-oc", percentOrDash(offeredToConsulted));
    setText("cov2-ratio-vo", percentOrDash(soldToOffered));
    setText("cov2-ratio-vc", percentOrDash(soldToConsulted));
    setText("cov2-unoffered-value", money(unoffered));
    setText("cov2-unoffered-rate", `${percentOrDash(unofferedRate)} do consultado`);
    setText("cov2-unconverted-value", money(unconverted));
    setText("cov2-unconverted-rate", `${percentOrDash(unconvertedRate)} do ofertado`);

    const svg = $("cov2-funnel-svg");
    if (svg) {
      const centerX = 250;
      const maxWidth = 450;
      const labelX = 510;
      const top = 22;
      const stageHeight = 78;
      const stageGap = 28;
      const maxValue = Math.max(consulted, offered, sold, 1);
      const stages = [
        { label: "Consultado", value: consulted, rate: consulted ? "100%" : "—", color: "#C28B2C" },
        { label: "Ofertado", value: offered, rate: percentOrDash(offeredToConsulted), color: "#A2171C" },
        { label: "Vendido", value: sold, rate: percentOrDash(soldToConsulted), color: "#4B8E68" },
      ];
      const widthFor = (value) => value > 0 ? (value / maxValue) * maxWidth : 0;
      const funnelPath = (x, y, width, height) => {
        const inset = Math.min(22, Math.max(12, width * .08));
        return `M ${x + 12} ${y} H ${x + width - 12} Q ${x + width} ${y} ${x + width - 6} ${y + 12} L ${x + width - inset} ${y + height - 12} Q ${x + width - inset - 4} ${y + height} ${x + width - inset - 14} ${y + height} H ${x + inset + 14} Q ${x + inset + 4} ${y + height} ${x + inset} ${y + height - 12} L ${x + 6} ${y + 12} Q ${x} ${y} ${x + 12} ${y} Z`;
      };
      svg.innerHTML = stages.map((stage, index) => {
        const y = top + index * (stageHeight + stageGap);
        const width = widthFor(stage.value);
        const x = centerX - width / 2;
        const path = width ? funnelPath(x, y, width, stageHeight) : "";
        const connectorStart = x + width + 4;
        const connectorEnd = labelX - 12;
        return `<g class="cov2-funnel-stage" aria-label="${escapeHtml(stage.label + ": " + money(stage.value) + ", " + stage.rate)}"><title>${escapeHtml(stage.label + ": " + money(stage.value) + " (" + stage.rate + ")")}</title><path class="cov2-funnel-shape" d="${path}" fill="${stage.color}"></path><text class="cov2-funnel-label" x="${centerX}" y="${y + 34}">${escapeHtml(stage.label)}</text><text class="cov2-funnel-rate" x="${centerX}" y="${y + 59}">${escapeHtml(stage.rate)}</text><path class="cov2-funnel-connector" d="M ${connectorStart} ${y + stageHeight / 2} H ${connectorEnd}"></path><circle cx="${connectorEnd}" cy="${y + stageHeight / 2}" r="3" fill="#aeb5bd"></circle><text class="cov2-funnel-value-label" x="${labelX}" y="${y + 30}">Valor</text><text class="cov2-funnel-value" x="${labelX}" y="${y + 53}">${escapeHtml(money(stage.value))}</text>${index < stages.length - 1 ? `<path class="cov2-funnel-arrow" d="M ${centerX - 7} ${y + stageHeight + 9} H ${centerX + 7} L ${centerX} ${y + stageHeight + 17} Z"></path>` : ""}</g>`;
      }).join("");
    }

    const primaryBottleneckIsCoverage = unoffered >= unconverted;
    const currentTitle = `O/C ${percentOrDash(offeredToConsulted)} · V/C ${percentOrDash(soldToConsulted)}`;
    const currentText = `No período, ${percentOrDash(offeredToConsulted)} do consultado virou oferta e ${percentOrDash(soldToConsulted)} virou venda. A conversão das ofertas ficou em ${percentOrDash(soldToOffered)}.`;
    const bottleneckTitle = primaryBottleneckIsCoverage ? "Cobertura de oferta" : "Conversão da oferta";
    const bottleneckText = primaryBottleneckIsCoverage
      ? `O maior intervalo financeiro está entre consultado e ofertado: ${money(unoffered)} (${percentOrDash(unofferedRate)} do consultado).`
      : `O maior intervalo financeiro está entre ofertado e vendido: ${money(unconverted)} (${percentOrDash(unconvertedRate)} do ofertado).`;
    const nextTitle = primaryBottleneckIsCoverage ? "Ampliar cobertura de ofertas" : "Acompanhar conversão das ofertas";
    const nextText = primaryBottleneckIsCoverage
      ? "Priorizar as oportunidades consultadas sem oferta e acompanhar a evolução da cobertura."
      : "Priorizar as ofertas abertas, acompanhar os motivos de não conversão e recuperar o valor disponível no funil.";
    setText("cov2-story-current-title", currentTitle);
    setText("cov2-story-current-text", currentText);
    setText("cov2-story-bottleneck-title", bottleneckTitle);
    setText("cov2-story-bottleneck-text", bottleneckText);
    setText("cov2-story-next-title", nextTitle);
    setText("cov2-story-next-text", nextText);
  }

  function renderFunnelView(data) {
    const content = $("weekly-view-content");
    const template = $("weekly-funnel-template-v2");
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
    const periodStart = data.periodo?.inicio || (rows.length ? rows[0].inicio : null);
    const totalRow = `<tr class="weekly-total-row"><td>Total</td><td>${dateLabel(periodStart)}</td><td>${dateLabel(periodEnd)}</td><td>${dataBar(totalSale, maxSale)}</td><td>${dataBar(totalBudget, maxBudget)}</td><td class="weekly-signal-cell">${signalMarkup(totalConversion, "conversion")}<strong>${percent(totalConversion)}</strong></td><td class="weekly-signal-cell">${signalMarkup(totalMargin, "margin")}<strong>${percent(totalMargin)}</strong></td></tr>`;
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
    const total = rows.reduce((sum, row) => sum + Number(row.venda || 0), 0);
    let cursor = 0;
    const stops = rows.map((row, index) => {
      const start = cursor;
      cursor += total ? Number(row.venda || 0) / total * 360 : 0;
      return `${palette[index % palette.length]} ${start}deg ${cursor}deg`;
    });
    const donut = $("weekly-segment-donut");
    donut.style.background = `conic-gradient(${stops.length ? stops.join(", ") : "#dfe2e6 0deg 360deg"})`;
    donut.innerHTML = `<div class="weekly-donut-center"><strong>${compactMoney(total)}</strong><span>vendas</span></div>`;
    donut.title = rows.length ? rows.map((row) => `${row.segmento}: ${money(row.venda)} (${percent(row.percentual)})`).join(" · ") : "Sem vendas por segmento no contexto selecionado";
    $("weekly-segment-legend").innerHTML = rows.length ? rows.map((row, index) => `<div class="weekly-legend-item" title="${escapeHtml(row.segmento)}: ${money(row.venda)} (${percent(row.percentual)})"><span><i style="background:${palette[index % palette.length]}"></i>${escapeHtml(row.segmento)}</span><b><span class="weekly-legend-value">${money(row.venda)}</span><span class="weekly-legend-percent">${percent(row.percentual)}</span></b></div>`).join("") : `<div class="weekly-empty">Sem vendas por segmento no contexto selecionado.</div>`;
  }

  function detailColumns(view) {
    if (view === "products") return [["produto_nome", "Produto"], ["marca", "Marca"], ["familia", "Família"], ["venda", "Venda"], ["meta", "Meta"], ["realizado_meta", "% Meta"], ["consultado", "Consultado"], ["ofertado", "Ofertado"], ["conversao_ofertado", "% V/O"]];
    return [["nome", view === "cross" ? "Filial · Vendedor" : view === "clients" ? "Cliente" : "Vendedor"], ["venda", "Venda"], ["meta", "Meta"], ["realizado_meta", "% Meta"], ["orcamento", "Orçamento"], ["ofertado", "Ofertado"], ["conversao_orcamento", "% V/Oç"], ["clientes", "Clientes"], ["notas", "Notas"], ["percentual_mc", "% MC"]];
  }

  function sellerSignalVisual(key) {
    if (["evolucao_venda", "evolucao_orcamento"].includes(key)) return { kind: "evolution", visual: "arrow" };
    if (["evolucao_notas", "evolucao_clientes", "evolucao_produtos"].includes(key)) return { kind: "evolution", visual: "triangle" };
    if (key === "conversao_orcamento") return { kind: "conversion", visual: "triangle" };
    if (key === "percentual_mc") return { kind: "margin", visual: "triangle" };
    return null;
  }

  function sellerValue(row, definition) {
    const [key, , kind] = definition;
    let value;
    if (kind === "money") value = money(row[key]);
    else if (kind === "percent") value = percent(row[key]);
    else if (kind === "number") value = number(row[key]);
    else value = escapeHtml(row[key] || "Não informado");
    const visual = sellerSignalVisual(key);
    if (visual && row[key] != null && Number.isFinite(Number(row[key]))) {
      return `${signalMarkup(row[key], visual.kind, visual.visual)}<span class="weekly-seller-value">${value}</span>`;
    }
    return value;
  }

  function sellerSortRows(rows) {
    const definition = sellerColumnDefinitions.find(([key]) => key === state.sellerSortKey);
    const isNumeric = definition && definition[2] !== "text";
    const multiplier = state.sellerSortDirection === "asc" ? 1 : -1;
    return [...rows].sort((left, right) => {
      const leftRaw = left[state.sellerSortKey];
      const rightRaw = right[state.sellerSortKey];
      if (leftRaw == null && rightRaw == null) return 0;
      if (leftRaw == null) return 1;
      if (rightRaw == null) return -1;
      if (isNumeric) {
        const leftValue = Number(leftRaw);
        const rightValue = Number(rightRaw);
        if (leftValue < rightValue) return -1 * multiplier;
        if (leftValue > rightValue) return 1 * multiplier;
        return 0;
      }
      return String(leftRaw).localeCompare(String(rightRaw), "pt-BR", { numeric: true, sensitivity: "base" }) * multiplier;
    });
  }

  function sellerSortHeader(key, label) {
    const active = state.sellerSortKey === key;
    const direction = active ? (state.sellerSortDirection === "asc" ? "ascending" : "descending") : "none";
    const arrow = active ? (state.sellerSortDirection === "asc" ? "↑" : "↓") : "↕";
    return `<th scope="col" aria-sort="${direction}"><button type="button" data-seller-sort-key="${key}" aria-label="Classificar por ${escapeHtml(label)}"><span class="sort-label">${escapeHtml(label)}</span><span class="sort-arrow${active ? " is-active" : ""}" aria-hidden="true">${arrow}</span></button></th>`;
  }

  function renderSellerTable(data, keepPickerOpen = false, pickerScroll = null) {
    const content = $("weekly-view-content");
    const rows = data.vendedores || [];
    if (!content) return;
    if (!rows.length) {
      content.innerHTML = `<div class="weekly-empty">Nenhum vendedor encontrado para os filtros selecionados.</div>`;
      return;
    }
    const fixedColumnKey = "vendedor_nome";
    const availableKeys = new Set(sellerColumnDefinitions.map(([key]) => key));
    const requestedKeys = Array.isArray(state.sellerColumns)
      ? state.sellerColumns.filter((key) => availableKeys.has(key) && key !== fixedColumnKey)
      : sellerColumnDefinitions.map(([key]) => key).filter((key) => key !== fixedColumnKey);
    const selectedKeys = [fixedColumnKey, ...requestedKeys];
    state.sellerColumns = selectedKeys;
    const selected = sellerColumnDefinitions.filter(([key]) => selectedKeys.includes(key));
    const configurableDefinitions = sellerColumnDefinitions.filter(([key]) => key !== fixedColumnKey);
    const pickerOptions = configurableDefinitions.map(([key, label]) => `<label class="weekly-column-option"><input type="checkbox" value="${key}" ${selectedKeys.includes(key) ? "checked" : ""} ${requestedKeys.length === 0 && selectedKeys.includes(key) ? "disabled" : ""}><span>${label}</span></label>`).join("");
    const pickerActions = `<div class="weekly-columns-actions"><button type="button" class="weekly-columns-action" data-seller-columns-action="all">Selecionar tudo</button><button type="button" class="weekly-columns-action" data-seller-columns-action="none">Desmarcar tudo</button></div><div class="weekly-columns-options">${pickerOptions}</div>`;
    const head = selected.map(([key, label]) => sellerSortHeader(key, label)).join("");
    const sortedRows = sellerSortRows(rows);
    const body = sortedRows.map((row) => `<tr>${selected.map((definition) => {
      const signalClass = sellerSignalVisual(definition[0]) ? " class=\"weekly-seller-signal-cell\"" : "";
      return `<td${signalClass}>${sellerValue(row, definition)}</td>`;
    }).join("")}</tr>`).join("");
    content.innerHTML = `<div class="weekly-detail-heading"><div><h3>Performance por vendedor</h3><p>Selecione as colunas que deseja analisar; os valores respeitam o período e os filtros atuais.</p></div><div class="weekly-detail-actions"><span class="context-chip">${number(rows.length)} vendedores</span><details class="weekly-columns-picker"><summary>Colunas <span>${requestedKeys.length}/${configurableDefinitions.length}</span></summary><div class="weekly-columns-menu">${pickerActions}</div></details></div></div><div class="weekly-seller-scrollbar" aria-label="Rolagem horizontal auxiliar da matriz"><div></div></div><div class="weekly-detail-table-wrap weekly-seller-table-wrap"><table class="weekly-detail-table weekly-seller-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
    const picker = content.querySelector(".weekly-columns-picker");
    if (picker && keepPickerOpen) picker.open = true;
    restoreScrollPosition(content.querySelector(".weekly-columns-options"), pickerScroll);
    if (!content.dataset.sellerPickerOutsideBound) {
      document.addEventListener("click", (event) => {
        const currentPicker = content.querySelector(".weekly-columns-picker");
        if (currentPicker?.open && !currentPicker.contains(event.target)) currentPicker.open = false;
      });
      content.dataset.sellerPickerOutsideBound = "true";
    }
    const sellerTableWrap = content.querySelector(".weekly-seller-table-wrap");
    const sellerScrollbar = content.querySelector(".weekly-seller-scrollbar");
    const sellerScrollbarInner = sellerScrollbar?.firstElementChild;
    if (sellerTableWrap && sellerScrollbar && sellerScrollbarInner) {
      let syncingScroll = false;
      const syncScrollbarWidth = () => {
        sellerScrollbarInner.style.width = `${sellerTableWrap.scrollWidth}px`;
        sellerScrollbar.scrollLeft = sellerTableWrap.scrollLeft;
      };
      sellerScrollbar.addEventListener("scroll", () => {
        if (syncingScroll) return;
        syncingScroll = true;
        sellerTableWrap.scrollLeft = sellerScrollbar.scrollLeft;
        syncingScroll = false;
      });
      sellerTableWrap.addEventListener("scroll", () => {
        if (syncingScroll) return;
        syncingScroll = true;
        sellerScrollbar.scrollLeft = sellerTableWrap.scrollLeft;
        syncingScroll = false;
      });
      if (typeof ResizeObserver === "function") new ResizeObserver(syncScrollbarWidth).observe(sellerTableWrap);
      requestAnimationFrame(syncScrollbarWidth);
    }
    let sellerPickerScrollBeforeChange = null;
    content.querySelectorAll(".weekly-columns-picker input").forEach((input) => input.addEventListener("pointerdown", () => {
      sellerPickerScrollBeforeChange = readScrollPosition(content.querySelector(".weekly-columns-options"));
    }));
    content.querySelectorAll(".weekly-columns-picker input").forEach((input) => input.addEventListener("click", (event) => event.stopPropagation()));
    content.querySelectorAll(".weekly-columns-picker input").forEach((input) => input.addEventListener("change", () => {
      const pickerScroll = sellerPickerScrollBeforeChange || readScrollPosition(content.querySelector(".weekly-columns-options"));
      sellerPickerScrollBeforeChange = null;
      state.sellerColumns = Array.from(content.querySelectorAll(".weekly-columns-picker input:checked")).map((item) => item.value);
      renderSellerTable(data, true, pickerScroll);
    }));
    content.querySelectorAll("[data-seller-columns-action]").forEach((button) => button.addEventListener("click", (event) => {
      event.stopPropagation();
      const pickerScroll = readScrollPosition(content.querySelector(".weekly-columns-options"));
      const selectAll = button.dataset.sellerColumnsAction === "all";
      state.sellerColumns = [fixedColumnKey, ...(selectAll ? configurableDefinitions.map(([key]) => key) : [])];
      renderSellerTable(data, true, pickerScroll);
    }));
    content.querySelectorAll("[data-seller-sort-key]").forEach((button) => button.addEventListener("click", () => {
      const key = button.dataset.sellerSortKey;
      if (state.sellerSortKey === key) state.sellerSortDirection = state.sellerSortDirection === "asc" ? "desc" : "asc";
      else {
        state.sellerSortKey = key;
        state.sellerSortDirection = "asc";
      }
      renderSellerTable(data);
    }));
  }

  function clientSignalVisual(key) {
    if (key === "evolucao_acumulado") return { kind: "evolution", visual: "triangle" };
    if (key === "conversao_orcamento") return { kind: "conversion", visual: "triangle" };
    if (key === "percentual_mc") return { kind: "margin", visual: "triangle" };
    return null;
  }

  function clientValue(row, definition) {
    const [key, , kind] = definition;
    let value;
    if (kind === "money") value = money(row[key]);
    else if (kind === "percent") value = percent(row[key]);
    else if (kind === "number") value = number(row[key]);
    else value = escapeHtml(row[key] || "Não informado");
    const visual = clientSignalVisual(key);
    if (visual && row[key] != null && Number.isFinite(Number(row[key]))) {
      return `${signalMarkup(row[key], visual.kind, visual.visual)}<span class="weekly-seller-value">${value}</span>`;
    }
    return value;
  }

  const clientDrilldownDefinitions = [
    ["filial_codigo", "Unidade (código)", "number"],
    ["filial_cidade", "Cidade do cliente", "text"],
    ["venda", "Venda", "money"],
    ["acumulado", "Acumulado", "money"],
    ["acumulado_ano_anterior", "Acumulado Ano Anterior", "money"],
    ["comparativo_venda", "Comparativo Venda", "money"],
    ["diferenca_comparativo", "Diferença Comparativo", "money"],
    ["orcamento", "Orçamento", "money"],
    ["conversao_orcamento", "% Conversão", "percent"],
    ["percentual_mc", "%MC", "percent"],
  ];

  function clientDrilldownKey(clientCode) {
    return `${query("clients").toString()}|cliente:${clientCode}`;
  }

  function clientDrilldownUrl(clientCode) {
    const params = query("clients");
    params.delete("view");
    return `/api/bi-semanal/clientes/${encodeURIComponent(clientCode)}/filiais?${params.toString()}`;
  }

  function clientDrilldownValue(row, definition) {
    const [key, , kind] = definition;
    if (kind === "money") return money(row[key]);
    if (kind === "percent") return percent(row[key]);
    if (kind === "number") return row[key] == null ? "Não informado" : number(row[key]);
    return escapeHtml(row[key] || "Não informado");
  }

  function clientNameValue(row) {
    const code = row.cliente_codigo == null ? "" : String(row.cliente_codigo);
    const entry = state.clientDrilldowns.get(clientDrilldownKey(code));
    const expanded = Boolean(entry?.open);
    const label = escapeHtml(row.cliente_nome || "Não informado");
    const branchCount = Number(row.quantidade_filiais || 0);
    const branchLabel = branchCount === 1 ? "filial" : "filiais";
    const marker = branchCount > 1
      ? `<button type="button" class="weekly-client-drill-toggle" data-client-drill-toggle="${escapeHtml(code)}" aria-label="${expanded ? "Recolher" : "Expandir"} ${number(branchCount)} filiais de ${label}" aria-expanded="${expanded ? "true" : "false"}">${expanded ? "−" : "+"}</button>`
      : `<span class="weekly-client-drill-placeholder" aria-hidden="true"></span>`;
    const countLabel = branchCount > 0 ? `<small class="weekly-client-branch-count">${number(branchCount)} ${branchLabel}</small>` : "";
    return `<span class="weekly-client-name-cell">${marker}<span class="weekly-client-name-text"><strong>${label}</strong>${countLabel}</span></span>`;
  }

  function renderClientDrilldownRow(row, columnCount) {
    const code = row.cliente_codigo == null ? "" : String(row.cliente_codigo);
    const entry = state.clientDrilldowns.get(clientDrilldownKey(code));
    if (!entry?.open) return "";
    if (entry.loading) return `<tr class="weekly-client-drilldown-row"><td colspan="${columnCount}"><div class="weekly-client-drilldown-loading">Consultando filiais do cliente...</div></td></tr>`;
    if (entry.error) return `<tr class="weekly-client-drilldown-row"><td colspan="${columnCount}"><div class="weekly-client-drilldown-error">${escapeHtml(entry.error)}</div></td></tr>`;
    const branchRows = entry.rows || [];
    if (!branchRows.length) return `<tr class="weekly-client-drilldown-row"><td colspan="${columnCount}"><div class="weekly-client-drilldown-empty">Nenhuma unidade com venda no período, no ano anterior ou no comparativo selecionado.</div></td></tr>`;
    const head = clientDrilldownDefinitions.map(([, label]) => `<th>${escapeHtml(label)}</th>`).join("");
    const body = branchRows.map((branch) => `<tr>${clientDrilldownDefinitions.map((definition) => `<td>${clientDrilldownValue(branch, definition)}</td>`).join("")}</tr>`).join("");
    return `<tr class="weekly-client-drilldown-row"><td colspan="${columnCount}"><div class="weekly-client-drilldown"><div class="weekly-client-drilldown-heading"><strong>Unidades do cliente</strong><span>${number(branchRows.length)} ${branchRows.length === 1 ? "filial" : "filiais"}</span></div><div class="weekly-client-drilldown-table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div></div></td></tr>`;
  }

  function clientSortRows(rows) {
    const definition = clientColumnDefinitions.find(([key]) => key === state.clientSortKey);
    const isNumeric = definition && definition[2] !== "text";
    const multiplier = state.clientSortDirection === "asc" ? 1 : -1;
    return [...rows].sort((left, right) => {
      const leftRaw = left[state.clientSortKey];
      const rightRaw = right[state.clientSortKey];
      if (leftRaw == null && rightRaw == null) return 0;
      if (leftRaw == null) return 1;
      if (rightRaw == null) return -1;
      if (isNumeric) {
        const leftValue = Number(leftRaw);
        const rightValue = Number(rightRaw);
        if (leftValue < rightValue) return -1 * multiplier;
        if (leftValue > rightValue) return 1 * multiplier;
        return 0;
      }
      return String(leftRaw).localeCompare(String(rightRaw), "pt-BR", { numeric: true, sensitivity: "base" }) * multiplier;
    });
  }

  function clientSortHeader(key, label) {
    const active = state.clientSortKey === key;
    const direction = active ? (state.clientSortDirection === "asc" ? "ascending" : "descending") : "none";
    const arrow = active ? (state.clientSortDirection === "asc" ? "↑" : "↓") : "↕";
    return `<th scope="col" aria-sort="${direction}"><button type="button" data-client-sort-key="${key}" aria-label="Classificar por ${escapeHtml(label)}"><span class="sort-label">${escapeHtml(label)}</span><span class="sort-arrow${active ? " is-active" : ""}" aria-hidden="true">${arrow}</span></button></th>`;
  }

  function clientPeriodOptions(data) {
    const currentYear = Number(data.periodo?.ano) || defaultPeriod.year;
    const years = [...new Set([...(state.availableYears || []), currentYear, currentYear - 1])]
      .filter((year) => Number.isFinite(Number(year)))
      .sort((left, right) => right - left);
    const months = state.availableMonths?.length ? state.availableMonths : monthNames.map((label, index) => ({ value: index + 1, label }));
    const available = years.flatMap((year) => months.map((month) => {
      const monthValue = Number(month.value);
      return { value: `${year}-${String(monthValue).padStart(2, "0")}`, label: `${month.label} / ${year}` };
    }));
    const selected = Array.isArray(state.clientComparisonPeriods) ? state.clientComparisonPeriods : [];
    selected.forEach((value) => {
      if (!available.some((option) => option.value === value)) available.push({ value, label: value });
    });
    return available;
  }

  function renderClientTable(data, keepPickerOpen = false, keepPeriodPickerOpen = false, pickerScroll = null) {
    const content = $("weekly-view-content");
    const rows = data.clientes || [];
    if (!content) return;
    if (!rows.length) {
      content.innerHTML = `<div class="weekly-empty">Nenhum cliente com venda no período principal, no ano anterior ou no comparativo selecionado.</div>`;
      return;
    }
    if (state.clientComparisonPeriods === null) state.clientComparisonPeriods = Array.isArray(data.cliente_comparativos) ? [...data.cliente_comparativos] : [];
    const fixedColumnKey = "cliente_nome";
    const availableKeys = new Set(clientColumnDefinitions.map(([key]) => key));
    const requestedKeys = Array.isArray(state.clientColumns)
      ? state.clientColumns.filter((key) => availableKeys.has(key) && key !== fixedColumnKey)
      : clientColumnDefinitions.map(([key]) => key).filter((key) => key !== fixedColumnKey);
    const selectedKeys = [fixedColumnKey, ...requestedKeys];
    state.clientColumns = selectedKeys;
    const selected = clientColumnDefinitions.filter(([key]) => selectedKeys.includes(key));
    const configurableDefinitions = clientColumnDefinitions.filter(([key]) => key !== fixedColumnKey);
    const pickerOptions = configurableDefinitions.map(([key, label]) => `<label class="weekly-column-option"><input type="checkbox" value="${key}" ${selectedKeys.includes(key) ? "checked" : ""}><span>${label}</span></label>`).join("");
    const pickerActions = `<div class="weekly-columns-actions"><button type="button" class="weekly-columns-action" data-client-columns-action="all">Selecionar tudo</button><button type="button" class="weekly-columns-action" data-client-columns-action="none">Desmarcar tudo</button></div><div class="weekly-columns-options">${pickerOptions}</div>`;
    const periodOptions = clientPeriodOptions(data);
    const selectedPeriods = new Set(state.clientComparisonPeriods || []);
    const periodPickerOptions = periodOptions.map((option) => `<label class="weekly-client-period-option"><input type="checkbox" value="${option.value}" data-client-period ${selectedPeriods.has(option.value) ? "checked" : ""}><span>${escapeHtml(option.label)}</span></label>`).join("");
    const periodActions = `<div class="weekly-columns-actions"><button type="button" class="weekly-columns-action" data-client-period-action="all">Selecionar tudo</button><button type="button" class="weekly-columns-action" data-client-period-action="none">Desmarcar tudo</button></div><div class="weekly-client-period-options">${periodPickerOptions}</div><button type="button" class="weekly-client-period-apply" data-client-period-apply>Aplicar comparação</button>`;
    const head = selected.map(([key, label]) => clientSortHeader(key, label)).join("");
    const body = clientSortRows(rows).map((row) => {
      const cells = selected.map((definition) => {
        const signalClass = clientSignalVisual(definition[0]) ? " class=\"weekly-seller-signal-cell\"" : "";
        const value = definition[0] === "cliente_nome" ? clientNameValue(row) : clientValue(row, definition);
        return `<td${signalClass}>${value}</td>`;
      }).join("");
      return `<tr class="weekly-client-data-row">${cells}</tr>${renderClientDrilldownRow(row, selected.length)}`;
    }).join("");
    const comparisonCount = selectedPeriods.size;
    content.innerHTML = `<div class="weekly-detail-heading"><div><h3>Performance por cliente</h3><p>Clientes com venda no período, no ano anterior ou no comparativo selecionado.</p></div><div class="weekly-detail-actions"><span class="context-chip">${number(rows.length)} clientes</span><details class="weekly-client-period-picker"><summary>Comparar <span>${comparisonCount} selecionados</span></summary><div class="weekly-client-period-menu">${periodActions}</div></details><details class="weekly-columns-picker"><summary>Colunas <span>${requestedKeys.length}/${configurableDefinitions.length}</span></summary><div class="weekly-columns-menu">${pickerActions}</div></details></div></div><div class="weekly-seller-scrollbar" aria-label="Rolagem horizontal auxiliar da matriz de clientes"><div></div></div><div class="weekly-detail-table-wrap weekly-seller-table-wrap"><table class="weekly-detail-table weekly-seller-table weekly-client-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
    const picker = content.querySelector(".weekly-columns-picker");
    if (picker && keepPickerOpen) picker.open = true;
    const periodPicker = content.querySelector(".weekly-client-period-picker");
    if (periodPicker && keepPeriodPickerOpen) periodPicker.open = true;
    restoreScrollPosition(content.querySelector(".weekly-columns-options"), pickerScroll?.columns);
    restoreScrollPosition(content.querySelector(".weekly-client-period-options"), pickerScroll?.periods);
    if (!content.dataset.clientPickerOutsideBound) {
      document.addEventListener("click", (event) => {
        const currentPicker = content.querySelector(".weekly-columns-picker");
        if (currentPicker?.open && !currentPicker.contains(event.target)) currentPicker.open = false;
      });
      content.dataset.clientPickerOutsideBound = "true";
    }
    if (!content.dataset.clientPeriodPickerOutsideBound) {
      document.addEventListener("click", (event) => {
        const currentPicker = content.querySelector(".weekly-client-period-picker");
        if (currentPicker?.open && !currentPicker.contains(event.target)) currentPicker.open = false;
      });
      content.dataset.clientPeriodPickerOutsideBound = "true";
    }
    const tableWrap = content.querySelector(".weekly-seller-table-wrap");
    const scrollbar = content.querySelector(".weekly-seller-scrollbar");
    const scrollbarInner = scrollbar?.firstElementChild;
    if (tableWrap && scrollbar && scrollbarInner) {
      let syncingScroll = false;
      const syncScrollbarWidth = () => {
        scrollbarInner.style.width = `${tableWrap.scrollWidth}px`;
        scrollbar.scrollLeft = tableWrap.scrollLeft;
      };
      scrollbar.addEventListener("scroll", () => {
        if (syncingScroll) return;
        syncingScroll = true;
        tableWrap.scrollLeft = scrollbar.scrollLeft;
        syncingScroll = false;
      });
      tableWrap.addEventListener("scroll", () => {
        if (syncingScroll) return;
        syncingScroll = true;
        scrollbar.scrollLeft = tableWrap.scrollLeft;
        syncingScroll = false;
      });
      if (typeof ResizeObserver === "function") new ResizeObserver(syncScrollbarWidth).observe(tableWrap);
      requestAnimationFrame(syncScrollbarWidth);
    }
    let clientPickerScrollBeforeChange = null;
    content.querySelectorAll(".weekly-columns-picker input").forEach((input) => input.addEventListener("pointerdown", () => {
      clientPickerScrollBeforeChange = {
        columns: readScrollPosition(content.querySelector(".weekly-columns-options")),
        periods: readScrollPosition(content.querySelector(".weekly-client-period-options")),
      };
    }));
    content.querySelectorAll(".weekly-columns-picker input").forEach((input) => input.addEventListener("click", (event) => event.stopPropagation()));
    content.querySelectorAll(".weekly-columns-picker input").forEach((input) => input.addEventListener("change", () => {
      const pickerScroll = clientPickerScrollBeforeChange || {
        columns: readScrollPosition(content.querySelector(".weekly-columns-options")),
        periods: readScrollPosition(content.querySelector(".weekly-client-period-options")),
      };
      clientPickerScrollBeforeChange = null;
      state.clientColumns = Array.from(content.querySelectorAll(".weekly-columns-picker input:checked")).map((item) => item.value);
      renderClientTable(data, true, periodPicker?.open === true, pickerScroll);
    }));
    content.querySelectorAll("[data-client-columns-action]").forEach((button) => button.addEventListener("click", (event) => {
      event.stopPropagation();
      const pickerScroll = {
        columns: readScrollPosition(content.querySelector(".weekly-columns-options")),
        periods: readScrollPosition(content.querySelector(".weekly-client-period-options")),
      };
      const selectAll = button.dataset.clientColumnsAction === "all";
      state.clientColumns = [fixedColumnKey, ...(selectAll ? configurableDefinitions.map(([key]) => key) : [])];
      renderClientTable(data, true, periodPicker?.open === true, pickerScroll);
    }));
    content.querySelectorAll("[data-client-drill-toggle]").forEach((button) => button.addEventListener("click", async (event) => {
      event.stopPropagation();
      const clientCode = button.dataset.clientDrillToggle || "";
      if (!clientCode) return;
      const key = clientDrilldownKey(clientCode);
      const existing = state.clientDrilldowns.get(key);
      if (existing?.open) {
        state.clientDrilldowns.set(key, { ...existing, open: false });
        renderClientTable(data);
        return;
      }
      if (existing?.rows || existing?.error) {
        state.clientDrilldowns.set(key, { ...existing, open: true });
        renderClientTable(data);
        return;
      }
      state.clientDrilldowns.set(key, { open: true, loading: true });
      renderClientTable(data);
      try {
        const response = await fetch(clientDrilldownUrl(clientCode), { cache: "no-store" });
        if (!response.ok) throw new Error(`Não foi possível carregar as filiais do cliente (${response.status})`);
        const detail = await response.json();
        state.clientDrilldowns.set(key, { open: true, loading: false, rows: detail.filiais || [] });
      } catch (error) {
        state.clientDrilldowns.set(key, { open: true, loading: false, error: error.message || "Não foi possível carregar o detalhamento." });
      }
      renderClientTable(data);
    }));
    content.querySelectorAll(".weekly-client-period-picker input").forEach((input) => input.addEventListener("click", (event) => event.stopPropagation()));
    content.querySelectorAll("[data-client-period-action]").forEach((button) => button.addEventListener("click", (event) => {
      event.stopPropagation();
      const checked = button.dataset.clientPeriodAction === "all";
      content.querySelectorAll("[data-client-period]").forEach((input) => { input.checked = checked; });
    }));
    content.querySelector("[data-client-period-apply]")?.addEventListener("click", (event) => {
      event.stopPropagation();
      state.clientComparisonPeriods = Array.from(content.querySelectorAll("[data-client-period]:checked")).map((input) => input.value);
      state.clientDrilldowns.clear();
      periodPicker.open = false;
      state.data = null;
      state.viewCache.clear();
      setLoading(true, "Atualizando os comparativos...");
      load("clients", true, true).finally(() => setLoading(false));
    });
    content.querySelectorAll("[data-client-sort-key]").forEach((button) => button.addEventListener("click", () => {
      const key = button.dataset.clientSortKey;
      if (state.clientSortKey === key) state.clientSortDirection = state.clientSortDirection === "asc" ? "desc" : "asc";
      else {
        state.clientSortKey = key;
        state.clientSortDirection = "asc";
      }
      renderClientTable(data);
    }));
  }

  function detailValue(row, key) {
    if (key.includes("percentual") || key.startsWith("realizado") || key.startsWith("conversao")) return percent(row[key]);
    if (["venda", "meta", "orcamento", "ofertado", "consultado", "devolucao"].includes(key)) return money(row[key]);
    if (["clientes", "notas", "produto_codigo"].includes(key)) return number(row[key]);
    return escapeHtml(row[key] || "Não informado");
  }

  function renderDetailTable(data) {
    if (state.view === "seller") {
      renderSellerTable(data);
      return;
    }
    if (state.view === "clients") {
      renderClientTable(data);
      return;
    }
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

  async function load(view = state.view, force = false, refresh = false) {
    if (!active()) return;
    state.view = view;
    const cacheKey = query(view).toString();
    if (!force && !refresh && state.viewCache.has(cacheKey)) {
      const cachedData = state.viewCache.get(cacheKey);
      state.data = cachedData;
      render(cachedData);
      return;
    }
    const request = ++state.request;
    $("weekly-view-content").innerHTML = `<div class="product-detail-loading">Consultando os dados do BI Semanal...</div>`;
    try {
      const data = await fetchData(view, refresh);
      if (request !== state.request || !active()) return;
      state.viewCache.set(query(view).toString(), data);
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
        state.viewCache.clear();
        state.clientDrilldowns.clear();
        if (state.view === "clients") state.clientComparisonPeriods = null;
        setLoading(true, "Atualizando o período...");
        load(state.view, true, true).finally(() => setLoading(false));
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
      state.viewCache.clear();
      state.clientDrilldowns.clear();
      closeFilters();
      setLoading(true, "Aplicando os filtros...");
      load(state.view, true, true).finally(() => setLoading(false));
    });
    $("filter-client")?.addEventListener("keydown", (event) => {
      if (event.key === "Enter") $("apply-button")?.click();
    });
    setLoading(true, "Consultando os dados...");
    Promise.all([loadFilters(), load(state.view, true)]).catch((error) => {
      showWarning(error.message);
    }).finally(() => setLoading(false));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();


