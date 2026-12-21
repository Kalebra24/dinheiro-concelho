"use strict";
const $app = document.getElementById("app");
const eur = (v) => v >= 1e6 ? (v / 1e6).toFixed(v >= 1e7 ? 0 : 1).replace(".", ",") + " M€"
  : v >= 1e3 ? Math.round(v / 1e3).toLocaleString("pt-PT") + " mil €" : Math.round(v).toLocaleString("pt-PT") + " €";
const pct = (x) => Math.round(x * 100) + "%";
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const baseUrl = (id) => /^\d+$/.test(id) ? `https://www.base.gov.pt/Base4/pt/detalhe/?type=contratos&id=${id}` : "";
const soma = (arr, f) => arr.reduce((s, x) => s + f(x), 0);
// Nas páginas por entidade (e/<slug>/) os ficheiros ficam dois níveis acima: window.RAIZ = "../../".
const RAIZ = window.RAIZ || "";
const mediana = (a) => { const o = [...a].sort((x, y) => x - y), n = o.length; return n ? (n % 2 ? o[(n - 1) / 2] : (o[n - 1 >> 1] + o[n >> 1]) / 2) : 0; };
const dinheiroPublico = (e) => (e.v_fundos || 0) + e.v_vende; // fundos aprovados + contratos públicos ganhos
const ligacaoEntidade = (idx, slug) => idx.paginas ? `${RAIZ}e/${encodeURIComponent(slug)}/` : `${RAIZ}?e=${encodeURIComponent(slug)}`;

function agrupar(contratos, chave, nomeDe) {
  const m = new Map();
  for (const c of contratos) {
    const k = chave(c);
    const o = m.get(k) || { k, nome: nomeDe(c), v: 0, n: 0 };
    o.v += c[1]; o.n++; m.set(k, o);
  }
  return [...m.values()].sort((a, b) => b.v - a.v);
}

function barrasAno(contratos) {
  const por = new Map();
  for (const c of contratos) {
    const a = c[0].slice(0, 4), o = por.get(a) || { t: 0, ad: 0 };
    o.t += c[1]; if (c[2] === "Ajuste direto") o.ad += c[1]; por.set(a, o);
  }
  const anos = [...por.keys()].sort();
  if (!anos.length) return '<p class="vazio">Sem contratos.</p>';
  const max = Math.max(...anos.map((a) => por.get(a).t)) || 1, W = 560, H = 190, bw = W / anos.length;
  let s = `<svg viewBox="0 0 ${W} ${H + 22}" role="img" aria-label="Valor contratado por ano">`;
  anos.forEach((a, i) => {
    const o = por.get(a), h = (o.t / max) * H, h2 = (o.ad / max) * H, x = i * bw + bw * 0.12, w = bw * 0.76;
    s += `<g><title>${a}: ${eur(o.t)} (${eur(o.ad)} por ajuste direto)</title>` +
      `<rect x="${x}" y="${H - h}" width="${w}" height="${h}" fill="var(--verde)" rx="2"/>` +
      `<rect x="${x}" y="${H - h2}" width="${w}" height="${h2}" fill="var(--ambar)" rx="2"/>` +
      `<text x="${x + w / 2}" y="${H + 14}" text-anchor="middle">${anos.length > 12 ? a.slice(2) : a}</text></g>`;
  });
  return s + "</svg><small>Verde: valor contratado. Âmbar: parte por ajuste direto.</small>";
}

function ranking(itens, n = 8) {
  const topo = itens.slice(0, n), max = topo[0]?.v || 1;
  if (!topo.length) return '<p class="vazio">Sem dados.</p>';
  return '<ul class="lista">' + topo.map((o) =>
    `<li><span>${esc(o.nome)}</span><b>${eur(o.v)}</b><span class="fio"><i style="width:${(o.v / max) * 100}%"></i></span></li>`).join("") + "</ul>";
}

async function inicio() {
  const idx = await (await fetch(RAIZ + "data/index.json")).json();
  document.getElementById("atualizado").textContent = idx.atualizado;
  const ents = idx.entidades;
  let tipo = "", q = "", ordem = "dinheiro";
  const totC = soma(ents, (e) => e.v_compra), totV = soma(ents, (e) => e.v_vende), totF = soma(ents, (e) => e.v_fundos || 0);
  const temFundos = ents.some((e) => e.v_fundos > 0);
  $app.innerHTML = `
    <h1>Para onde vai o dinheiro da ciência aplicada?</h1>
    <p class="lead">Quanto compram, a quem e como contratam os Laboratórios Colaborativos (CoLABs) e os Centros de Tecnologia e Inovação (CTIs), e que contratos públicos ganham.</p>
    <div class="kpis">
      <div class="kpi"><b>${ents.length}</b><span>entidades com contratos no BASE</span></div>
      ${temFundos ? `<div class="kpi"><b>${eur(totF)}</b><span>de fundos aprovados (PRR, Portugal 2030 e 2020, Horizonte)</span></div>` : ""}
      <div class="kpi"><b>${eur(totV)}</b><span>ganho em contratos públicos (como adjudicatária)</span></div>
      <div class="kpi"><b>${eur(totC)}</b><span>comprado (como adjudicante)</span></div>
      <div class="kpi"><b>${pct(totC ? soma(ents, (e) => e.ad * e.v_compra) / totC : 0)}</b><span>das compras por ajuste direto</span></div>
    </div>
    <div class="filtros" role="group" aria-label="Filtros">
      <button data-t="" aria-pressed="true">Todas</button><button data-t="CoLAB" aria-pressed="false">CoLABs</button><button data-t="CTI" aria-pressed="false">CTIs</button>
      <input type="search" placeholder="Procurar entidade…" aria-label="Procurar entidade">
      <label class="ordem">Ordenar por <select id="ordem" aria-label="Ordenar entidades">
        <option value="dinheiro">Dinheiro público recebido</option><option value="compra">Valor comprado</option>
        <option value="ad">Mais ajuste direto nas compras</option><option value="sinais">Mais contratos com sinais</option><option value="nome">Nome</option></select></label>
    </div>
    <div class="grelha" id="grelha"></div>`;
  const desenhar = () => {
    const lista = ents.filter((e) => (!tipo || e.tipos.includes(tipo)) && (!q || e.nome.toLowerCase().includes(q)))
      .sort(ordem === "nome" ? (a, b) => a.nome.localeCompare(b.nome, "pt")
        : ordem === "compra" ? (a, b) => b.v_compra - a.v_compra
        : ordem === "ad" ? (a, b) => (b.v_compra >= 1e5) - (a.v_compra >= 1e5) || b.ad - a.ad
        : ordem === "sinais" ? (a, b) => (b.sinais || 0) - (a.sinais || 0)
        : (a, b) => dinheiroPublico(b) - dinheiroPublico(a));
    document.getElementById("grelha").innerHTML = lista.map((e) => `
      <a class="ent" href="${ligacaoEntidade(idx, e.slug)}">
        <span class="etq ${e.tipos[0] === "CTI" ? "cti" : ""}">${esc(e.tipo)}</span>
        <h3>${esc(e.nome)}</h3>
        ${e.v_fundos > 0 ? `<b class="ent-fundos">${eur(dinheiroPublico(e))}</b><small class="ent-rot">de dinheiro público recebido: ${eur(e.v_fundos)} em fundos e ${eur(e.v_vende)} em contratos</small>` : ""}
        <small>Compra ${eur(e.v_compra)} · ${e.n_compra} contratos<br>Ganha ${eur(e.v_vende)} · ${e.n_vende} contratos</small>
        <div class="barra" title="Ajuste direto: ${pct(e.ad)} do valor comprado"><i style="width:${pct(e.ad)}"></i></div>
        <small>${pct(e.ad)} por ajuste direto · ${esc(e.anos[0])}–${esc(e.anos[1])}</small>
        <small class="nsinais" data-s="${esc(e.slug)}">${e.sinais ? `⚑ ${e.sinais} com sinais a investigar` : ""}</small>
      </a>`).join("") || '<p class="vazio">Nenhuma entidade encontrada.</p>';
  };
  document.querySelectorAll(".filtros button").forEach((b) => b.addEventListener("click", () => {
    tipo = b.dataset.t;
    document.querySelectorAll(".filtros button").forEach((x) => x.setAttribute("aria-pressed", x === b));
    desenhar();
  }));
  document.querySelector(".filtros input").addEventListener("input", (ev) => { q = ev.target.value.toLowerCase(); desenhar(); });
  document.getElementById("ordem").addEventListener("change", (ev) => { ordem = ev.target.value; desenhar(); });
  desenhar();
  if (ents.every((e) => e.sinais === undefined)) sinaisNoNavegador(ents);
}
// Só se o índice vier sem "sinais" (colabs/pipeline/indice.js não correu): calcula no navegador, a partir do ficheiro de cada entidade.
function sinaisNoNavegador(ents) {
  for (const e of ents) {
    fetch(`${RAIZ}data/${encodeURIComponent(e.slug)}.json`).then((r) => r.json()).then((d) => {
      e.sinais = totalSinais(calcularSinais(d.compra, "compra")) + totalSinais(calcularSinais(d.vende, "vende"));
      const el = document.querySelector(`.nsinais[data-s="${CSS.escape(e.slug)}"]`);
      if (el) el.textContent = e.sinais ? `⚑ ${e.sinais} com sinais a investigar` : "";
    }).catch(() => {});
  }
}

let listaAtual = [];
async function entidade(slug) {
  const [r, idx] = await Promise.all([fetch(`${RAIZ}data/${encodeURIComponent(slug)}.json`), fetch(RAIZ + "data/index.json").then((x) => x.json()).catch(() => null)]);
  if (!r.ok) { $app.innerHTML = `<p>Entidade não encontrada. <a href="${RAIZ || "./"}">Voltar</a></p>`; return; }
  const d = await r.json();
  const eIdx = idx?.entidades.find((x) => x.slug === slug);
  document.title = `${d.nome}: contratos públicos`;
  const pedido = new URLSearchParams(location.search).get("contrato");
  document.getElementById("atualizado").textContent = d.atualizado;
  let papel = d.compra.length >= d.vende.length ? "compra" : "vende", limite = 25, ordem = [0, -1], busca = "";
  if (pedido) { papel = d.compra.some((c) => c[6] === pedido) ? "compra" : d.vende.some((c) => c[6] === pedido) ? "vende" : papel; busca = pedido; }
  const anos = [...new Set([...d.compra, ...d.vende].map((c) => c[0].slice(0, 4)))].sort();
  let de = anos[0], ate = anos[anos.length - 1];
  const noPeriodo = (c) => c[0].slice(0, 4) >= de && c[0].slice(0, 4) <= ate;
  const desenhar = () => {
    const todos = d[papel], cs = todos.filter(noPeriodo), outra = papel === "compra" ? "Fornecedores" : "Entidades públicas que contrataram";
    const total = soma(cs, (c) => c[1]), ad = soma(cs.filter((c) => c[2] === "Ajuste direto"), (c) => c[1]);
    const unico = cs.filter((c) => c[12] === 1).length;
    const porOutra = agrupar(cs, (c) => c[3] || c[4], (c) => c[4]);
    const topo3 = soma(porOutra.slice(0, 3), (o) => o.v);
    const proc = agrupar(cs, (c) => c[2], (c) => c[2]);
    const areas = agrupar(cs, (c) => c[7], (c) => c[7]);
    const bq = busca.trim().toLowerCase();
    const porId = bq && cs.some((c) => c[6] === busca.trim()); // ligação a um contrato: só esse
    const filtrados = porId ? cs.filter((c) => c[6] === busca.trim()) : bq ? cs.filter((c) => `${c[4]} ${c[5]} ${c[3]} ${c[6]} ${c[9] || ""}`.toLowerCase().includes(bq)) : cs;
    listaAtual = filtrados;
    const ordenados = [...filtrados].sort((a, b) => (a[ordem[0]] > b[ordem[0]] ? 1 : -1) * ordem[1]);
    // Os sinais olham para trás (limite de 3 anos): calculam-se sobre todos os contratos e mostram-se os do período.
    const sn = calcularSinais(todos, papel);
    sn.limite113 = sn.limite113.filter((x) => noPeriodo(x.c));
    sn.fracionamento = sn.fracionamento.filter((f) => noPeriodo(f.contratos[0]));
    sn.derrapagem = sn.derrapagem.filter(noPeriodo);
    sn.unico = sn.unico.filter(noPeriodo);
    sn.concentracao = calcularSinais(cs, papel).concentracao;
    const marcados = new Set([...sn.limite113.map((x) => x.c), ...sn.fracionamento.flatMap((x) => x.contratos), ...sn.derrapagem, ...sn.unico]);
    const li = (c, extra) => `<li>${esc(c[4])}: ${eur(c[1])} em ${esc(c[0].slice(0, 4))}${extra ? ", " + extra : ""} ${baseUrl(c[6]) ? `<a href="${baseUrl(c[6])}" target="_blank" rel="noopener">BASE</a>` : ""}</li>`;
    const cartao = (t, desc, n, itens) => n ? `<details class="sinal"><summary><b>${n}</b> ${t}</summary><p>${desc}</p><ul>${itens}</ul></details>` : "";
    const painelSinais = totalSinais(sn) ? `<section class="painel sinais" id="sinais"><h2>Sinais a investigar</h2>
      <p class="aviso">Um sinal não prova irregularidade. Em I&amp;D há fornecedores únicos de equipamento e exceções legais; serve para dar uma segunda leitura a estes contratos.</p>
      ${cartao("acima do limite de 3 anos (art. 113.º CCP)", "Ajustes diretos ou consultas prévias a fornecedores que já tinham recebido, no ano e nos dois anteriores, contratos que somavam o limite do procedimento.", sn.limite113.length,
        sn.limite113.slice(0, 6).map((x) => li(x.c, `quando já tinha ${eur(x.acumulado)} (limite ${eur(x.limite)})`)).join(""))}
      ${cartao("possíveis fracionamentos", "Dois ou mais ajustes diretos ao mesmo fornecedor, na mesma classe de produtos, em 60 dias, cada um abaixo do limite mas que juntos o ultrapassam.", sn.fracionamento.length,
        sn.fracionamento.slice(0, 6).map((f) => `<li>${esc(f.nome)}: ${f.contratos.length} contratos, ${eur(f.soma)} no total (limite ${eur(f.limite)})</li>`).join(""))}
      ${cartao("custaram mais do que o contratado", "Preço efetivo mais de 10% (e 5 000 €) acima do contratado.", sn.derrapagem.length,
        sn.derrapagem.slice(0, 6).map((c) => li(c, `+${eur(c[11] - c[1])}`)).join(""))}
      ${cartao("concursos com um só concorrente", "Concursos de 20 000 € ou mais em que só uma proposta foi registada.", sn.unico.length,
        sn.unico.slice(0, 6).map((c) => li(c, esc(c[2]))).join(""))}
      ${sn.concentracao ? `<details class="sinal" open><summary><b>1</b> fornecedor concentra ${pct(sn.concentracao.parte)} do valor</summary><p>${esc(sn.concentracao.nome)}: ${sn.concentracao.n} contratos, ${eur(sn.concentracao.v)}.</p></details>` : ""}
    </section>` : "";
    document.getElementById("corpo").innerHTML = !cs.length ? '<p class="vazio">Sem contratos neste papel.</p>' : `
      <div class="kpis">
        <div class="kpi"><b>${eur(total)}</b><span>${cs.length} contratos</span></div>
        <div class="kpi"><b>${pct(total ? ad / total : 0)}</b><span>por ajuste direto</span></div>
        <div class="kpi"><b>${pct(total ? topo3 / total : 0)}</b><span>nas 3 maiores contrapartes</span></div>
        <div class="kpi"><b>${pct(unico / cs.length)}</b><span>sem concorrência registada</span></div>
      </div>
      <div class="cols">
        <section class="painel"><h2>Por ano</h2>${barrasAno(cs)}</section>
        <section class="painel"><h2>${outra}</h2>${ranking(porOutra)}</section>
        <section class="painel"><h2>Tipo de procedimento</h2>${ranking(proc)}</section>
        <section class="painel"><h2>Áreas (CPV)</h2>${ranking(areas)}</section>
      </div>
      ${painelSinais}
      <h2 id="contratos">Contratos</h2>
      <div class="tabela-wrap"><table><thead><tr>
        <th data-c="0">Data</th><th data-c="1">Valor</th><th data-c="2">Procedimento</th><th data-c="4">${papel === "compra" ? "Fornecedor" : "Entidade"}</th><th>Objeto</th><th></th><th></th></tr></thead><tbody>
        ${ordenados.slice(0, limite).map((c) => `<tr class="${marcados.has(c) ? "marcado" : ""}"><td>${esc(c[0])}${marcados.has(c) ? ' <span title="Tem sinais a investigar">⚑</span>' : ""}</td><td class="n">${eur(c[1])}</td>
          <td class="${c[2] === "Ajuste direto" ? "ad" : ""}">${esc(c[2])}</td><td>${esc(c[4])}</td><td>${esc(c[5])}</td>
          <td>${baseUrl(c[6]) ? `<a href="${baseUrl(c[6])}" rel="noopener" target="_blank">BASE</a>` : ""}</td>
          <td>${c[6] ? `<button type="button" class="lig" data-id="${esc(c[6])}" title="Copiar ligação para este contrato">Ligação</button>` : ""}</td></tr>`).join("")}
      </tbody></table></div>
      ${limite < filtrados.length ? `<button class="mais">Mostrar mais (${filtrados.length - limite})</button>` : ""}`;
    document.getElementById("n-busca").textContent = bq ? `${filtrados.length} de ${cs.length} contratos` : "";
    document.querySelectorAll(".lig").forEach((b) => b.addEventListener("click", () => copiarLigacao(b)));
    document.querySelectorAll("th[data-c]").forEach((th) => th.addEventListener("click", () => {
      const c = +th.dataset.c; ordem = ordem[0] === c ? [c, -ordem[1]] : [c, -1]; desenhar();
    }));
    document.querySelector(".mais")?.addEventListener("click", () => { limite += 50; desenhar(); });
  };
  $app.innerHTML = `
    <a class="voltar" href="${RAIZ || "./"}">← Todas as entidades</a>
    <span class="etq ${d.tipos[0] === "CTI" ? "cti" : ""}">${esc(d.tipo)}</span>
    <h1>${esc(d.nome)}</h1>
    <p class="lead">${d.nome_legal && d.nome_legal.toLowerCase() !== d.nome.toLowerCase() ? esc(d.nome_legal) + ". " : ""}${d.nif ? "NIF " + esc(d.nif) + ". " : ""}${d.ani ? `<a href="${esc(d.ani)}" target="_blank" rel="noopener">Ficha na ANI</a>. ` : ""}</p>
    ${resumoEntidade(d, eIdx, idx, slug)}
    <div id="financiamento">${blocoFinanciamento(d.financiamento)}</div>
    <h2 id="contratos-base">Contratos públicos no Portal BASE</h2>
    <p class="lead peq">Em dois papéis: o que a entidade compra e o que ganha como fornecedora.</p>
    <div class="abas" role="tablist">
      <button role="tab" data-p="compra" aria-selected="${papel === "compra"}">O que compra (${d.compra.length})</button>
      <button role="tab" data-p="vende" aria-selected="${papel === "vende"}">O que ganha (${d.vende.length})</button>
    </div>
    <div class="filtros periodo"><label>De <select id="de"></select></label><label>até <select id="ate"></select></label>
      <input type="search" id="busca" placeholder="Pesquisar fornecedor, objeto ou NIF" aria-label="Pesquisar nos contratos" value="${esc(busca)}">
      <button type="button" id="csv" class="mais" title="Ficheiro CSV para Excel: separador ponto e vírgula, valores com vírgula decimal">Descarregar CSV</button>
      <span id="n-busca" class="vazio"></span></div>
    <div id="corpo"></div>`;
  document.getElementById("busca").addEventListener("input", (ev) => { busca = ev.target.value; limite = 25; desenhar(); });
  document.getElementById("csv").addEventListener("click", () => descarregarCSV(d, listaAtual, papel));
  const copiarLigacao = (b) => {
    const u = new URL(location.href); u.search = ""; u.hash = "contratos"; u.searchParams.set("contrato", b.dataset.id);
    navigator.clipboard?.writeText(u.href).then(() => { const t = b.textContent; b.textContent = "Copiada"; setTimeout(() => (b.textContent = t), 1500); }).catch(() => {});
  };
  const opts = (sel, v) => { sel.innerHTML = anos.map((a) => `<option ${a === v ? "selected" : ""}>${a}</option>`).join(""); };
  opts(document.getElementById("de"), de); opts(document.getElementById("ate"), ate);
  document.getElementById("de").addEventListener("change", (ev) => { de = ev.target.value; if (de > ate) { ate = de; opts(document.getElementById("ate"), ate); } limite = 25; desenhar(); });
  document.getElementById("ate").addEventListener("change", (ev) => { ate = ev.target.value; if (ate < de) { de = ate; opts(document.getElementById("de"), de); } limite = 25; desenhar(); });
  document.querySelectorAll(".abas button").forEach((b) => b.addEventListener("click", () => {
    papel = b.dataset.p; limite = 25;
    document.querySelectorAll(".abas button").forEach((x) => x.setAttribute("aria-selected", x === b));
    desenhar();
  }));
  desenhar();
  if (pedido) document.getElementById("contratos")?.scrollIntoView();
}

// Ficheiro CSV (Excel em português): ";" como separador, vírgula decimal, UTF-8 com BOM.
function descarregarCSV(d, lista, papel) {
  const cel = (v) => {
    if (v == null) return "";
    if (typeof v === "number") return String(v).replace(".", ",");
    const t = String(v).replace(/\r?\n/g, " ");
    return /[;"]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t;
  };
  const linhas = [d.colunas.join(";"), ...lista.map((c) => c.map(cel).join(";"))];
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["\ufeff" + linhas.join("\r\n")], { type: "text/csv;charset=utf-8" }));
  a.download = `contratos-${d.slug}-${papel}.csv`;
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

// Topo da página da entidade: dinheiro público recebido, posição entre as entidades e ligações para cada parte.
function resumoEntidade(d, e, idx, slug) {
  if (!e) return "";
  const total = dinheiroPublico(e), f = e.fundos || {};
  const partes = [["PRR", f.prr], ["Portugal 2030", f.pt2030], ["Portugal 2020", f.pt2020], ["Horizonte", f.horizonte]].filter(([, v]) => v > 0);
  let ctx = "";
  const grupo = idx.entidades.filter((x) => x.tipos[0] === e.tipos[0] && x.v_compra >= 1e5);
  if (e.v_compra >= 1e5 && grupo.length > 5) {
    const pos = grupo.filter((x) => x.ad > e.ad).length + 1, nome = e.tipos[0] === "CTI" ? "CTIs" : "CoLABs";
    ctx = `Nas compras, <b>${pct(e.ad)}</b> do valor foi por ajuste direto: <b>${pos}.º entre ${grupo.length}</b> ${nome} (1.º é o que mais usa), com mediana de ${pct(mediana(grupo.map((x) => x.ad)))}.`;
  }
  const nav = [["financiamento", "Fundos"], ["contratos-base", "Contratos no BASE"], e.sinais ? ["sinais", `Sinais (${e.sinais})`] : null].filter(Boolean)
    .map(([id, t]) => `<a href="#${id}">${t}</a>`).join("") + `<a href="${RAIZ}rede.html?e=${encodeURIComponent(slug)}">Rede de parceiros</a>`;
  return `<div class="kpis resumo-ent">
      ${total > 0 ? `<div class="kpi destaque"><b>${eur(total)}</b><span>de dinheiro público recebido: ${eur(e.v_fundos || 0)} em fundos e ${eur(e.v_vende)} em contratos ganhos</span></div>` : ""}
      ${partes.length ? `<div class="kpi"><b>${eur(e.v_fundos)}</b><span>fundos aprovados: ${partes.map(([n, v]) => `${n} ${eur(v)}`).join(", ")}</span></div>` : ""}
      <div class="kpi"><b>${eur(e.v_compra)}</b><span>comprado em ${e.n_compra} contratos</span></div>
    </div>
    ${ctx ? `<p class="contexto">${ctx}</p>` : ""}
    <nav class="ancoras" aria-label="Secções desta página">${nav}</nav>`;
}

function blocoFinanciamento(f) {
  if (!f || !(f.prr?.length || f.pt2030?.operacoes?.length || f.pt2020?.length || f.horizonte?.length)) {
    return '<section class="painel fin"><h2>Financiamento público</h2><p class="vazio">Sem projetos PRR, Portugal 2030 ou Horizonte registados para este NIF.</p></section>';
  }
  const prrTodos = f.prr || [], prr = prrTodos.filter((x) => !/fornecedor/i.test(x.papel)), pt = f.pt2030?.operacoes || [], p20 = f.pt2020 || [], hz = f.horizonte || [];
  const sp = (a, i) => a.reduce((t, x) => t + (Array.isArray(x) ? x[i] : 0), 0);
  const kp = (valor, rot) => `<div class="kpi"><b>${valor}</b><span>${rot}</span></div>`;
  const tabela = (cab, linhas) => `<div class="tabela-wrap"><table><thead><tr>${cab.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${linhas.join("")}</tbody></table></div>`;
  let h = `<section class="painel fin"><h2>Financiamento público</h2>
    <p class="aviso">Cruzado pelo NIF com dados abertos. Valores aprovados ou contratados, não necessariamente pagos; não se somam aos contratos do BASE. Nos projetos em consórcio (por exemplo agendas mobilizadoras) cada beneficiário final tem o seu valor; o total do projeto é a soma de todos.</p><div class="kpis">`;
  const prrCons = prr.filter((x) => (x.n_benef || 1) > 1);
  const nForn = prrTodos.length - prr.length;
  if (prr.length) h += kp(eur(prr.reduce((t, x) => t + x.contratado, 0)), `PRR contratado como beneficiário final (${prr.length} projetos${nForn ? `; fora ${nForn} em que é só fornecedor` : ""}, ${eur(prr.reduce((t, x) => t + x.pago, 0))} pagos)`);
  if (prrCons.length) h += kp(eur(prrCons.reduce((t, x) => t + x.contratado, 0)), `dos quais em consórcio: ${prrCons.length} projetos com 2 ou mais beneficiários finais`);
  if (pt.length) h += kp(eur(sp(pt, 4)), `Portugal 2030, fundo aprovado (${pt.length} operações, ${eur(sp(pt, 5))} pagos)`);
  if (p20.length) h += kp(eur(sp(p20, 2)), `Portugal 2020, fundo aprovado (${p20.length} operações)`);
  if (hz.length) h += kp(eur(hz.reduce((t, x) => t + x.contribuicao, 0)), `Horizonte, contribuição da UE (${hz.length} projetos)`);
  h += "</div>";
  if (prr.length) h += `<h3>PRR</h3>` + tabela(["Projeto", "Papel", "Beneficiários", "Contratado", "Pago", "Conclusão"], prr.slice(0, 10).map((x) =>
    `<tr><td>${esc(x.projeto || x.codigo)}</td><td>${esc(x.papel)}</td><td>${x.n_benef > 1 ? `${x.n_benef} (projeto: ${eur(x.total_projeto)})` : "1"}</td><td class="n">${eur(x.contratado)}</td><td class="n">${eur(x.pago)}</td><td>${esc(x.conclusao)}</td></tr>`));
  if (pt.length) h += `<h3>Portugal 2030</h3>` + tabela(["Operação", "Programa", "Fundo aprovado", "Fundo pago", "Estado"], pt.slice(0, 10).map((x) =>
    `<tr><td>${esc(x[0])}</td><td>${esc(x[1])}</td><td class="n">${eur(x[4])}</td><td class="n">${eur(x[5])}</td><td>${esc(x[6])}</td></tr>`));
  if (p20.length) h += `<h3>Portugal 2020</h3>` + tabela(["Operação", "Programa", "Fundo aprovado", "Período"], p20.slice(0, 10).map((x) =>
    `<tr><td>${esc(x[0])}</td><td>${esc(x[1])}</td><td class="n">${eur(x[2])}</td><td>${esc(x[4].slice(0, 4))}–${esc(x[5].slice(0, 4))}</td></tr>`));
  if (hz.length) h += `<h3>Horizonte Europa e Horizonte 2020</h3>` + tabela(["Projeto", "Programa", "Papel", "Contribuição UE", "Período"], hz.slice(0, 10).map((x) =>
    `<tr><td>${esc(x.projeto)}: ${esc(x.titulo)}</td><td>${esc(x.programa)}</td><td>${esc(x.papel)}</td><td class="n">${eur(x.contribuicao)}</td><td>${esc(x.inicio.slice(0, 4))}–${esc(x.fim.slice(0, 4))}</td></tr>`));
  const mais = Math.max(prr.length, pt.length, p20.length, hz.length) > 10 ? "<small>Mostram-se os 10 maiores de cada fonte.</small>" : "";
  return h + mais + "</section>";
}

const slug = window.ENTIDADE || new URLSearchParams(location.search).get("e");
(slug ? entidade(slug) : inicio()).catch((e) => { $app.innerHTML = `<p>Não foi possível carregar os dados (${esc(e.message)}).</p>`; });
