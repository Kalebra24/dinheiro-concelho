"use strict";

// Índices das colunas em cada contrato (ver pipeline/base_contratos.py)
const DATA = 0, VALOR = 1, PROC = 2, NIF_F = 3, FORN = 4, OBJ = 5, ID = 6,
  AREA = 7, CPV = 8, CPV_D = 9, P_BASE = 10, P_EFET = 11, N_CONC = 12, TIPO = 13,
  FUND = 14, CAUSA_P = 15, PRAZO = 16, LOCAL = 17, BASE_LEGAL = 18, PROC_ORIG = 19;
// No telemóvel, menos linhas por página: a tabela é a parte mais longa da página.
const POR_PAGINA = matchMedia("(max-width: 700px)").matches ? 15 : 50;
const PROCS = ["Ajuste direto", "Consulta prévia", "Concurso", "Outros"];
const COR_PROC = { "Ajuste direto": "var(--s1)", "Consulta prévia": "var(--s2)", "Concurso": "var(--s3)", "Outros": "var(--outros)" };
const LINK_DOAR = "https://ko-fi.com/kalebra";
// Raiz do site: nas páginas de cada concelho (c/<slug>/) os dados ficam dois níveis acima.
const BASE = new URL(window.RAIZ || "./", location.href);
const url = caminho => new URL(caminho, BASE).href;

const eur = new Intl.NumberFormat("pt-PT", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });
const eurCompacto = v => {
  if (Math.abs(v) >= 1e9) return (v / 1e9).toLocaleString("pt-PT", { maximumFractionDigits: 2 }) + " mil M€";
  if (Math.abs(v) >= 1e6) return (v / 1e6).toLocaleString("pt-PT", { maximumFractionDigits: 1 }) + " M€";
  if (Math.abs(v) >= 1e3) return (v / 1e3).toLocaleString("pt-PT", { maximumFractionDigits: 0 }) + " mil €";
  return Math.round(v).toLocaleString("pt-PT") + " €";
};
const pct = v => (v * 100).toLocaleString("pt-PT", { maximumFractionDigits: 0 }) + "%";
const num = v => v.toLocaleString("pt-PT");
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const NS = "http://www.w3.org/2000/svg";

let atual = null; // documento do concelho escolhido
let extra = null; // PRR e contas (INE) do concelho escolhido
let indice = null; // lista de concelhos (data/index.json)
let irPara = () => {}; // abrir outro concelho (definido em iniciar)
let contratoPendente = null; // ?contrato=<id BASE> numa ligação partilhada
const COMPONENTES_PRR = {
  C01: "Serviço Nacional de Saúde", C02: "Habitação", C03: "Respostas sociais", C04: "Cultura",
  C05: "Investimento e inovação", C06: "Qualificações e competências", C07: "Infraestruturas",
  C08: "Florestas", C09: "Gestão hídrica", C10: "Mar", C11: "Descarbonização da indústria",
  C12: "Bioeconomia sustentável", C13: "Eficiência energética em edifícios", C14: "Hidrogénio e renováveis",
  C15: "Mobilidade sustentável", C16: "Empresas 4.0", C17: "Finanças públicas", C18: "Justiça económica",
  C19: "Administração pública digital", C20: "Escola digital", C21: "REPowerEU",
};
const exp = { q: "", proc: "", area: "", alerta: "", pag: 0, ordem: "data" };
let alertasAtuais = { derrapagem: new Set(), unico: new Set(), repetidos: new Set(), limite113: new Set(), fracionamento: new Set(), recem: new Set() };

// ---------- regras do Código dos Contratos Públicos ----------
// Limites do ajuste direto e da consulta prévia (art. 19.º e 20.º), sem IVA, em vigor de 2018 a 30/09/2026.
// O DL 177/2026 mudou os limites a partir de 1/10/2026; esses contratos ainda não são analisados.
const CCP_INICIO = "2018-01-01", CCP_FIM = "2026-09-30";
const LIMITES = { "Ajuste direto": { obras: 30000, bens: 20000 }, "Consulta prévia": { obras: 150000, bens: 75000 } };
const tipoCCP = c => /empreitada/i.test(c[TIPO] || "") ? "obras" : /aquisi|loca/i.test(c[TIPO] || "") ? "bens" : null;
// Ajustes diretos por critério material (urgência, exclusividade…, art. 24.º a 27.º) não contam para o limite.
const criterioMaterial = c => /\b(art(igo|\.|º)?\s*)?(24|25|26|27)\.?\s*º/i.test(c[BASE_LEGAL] || "") && !/\b(19|20)\.?\s*º/.test(c[BASE_LEGAL] || "");
const procCCP = c => {
  if (c[PROC] !== "Ajuste direto" && c[PROC] !== "Consulta prévia") return null;
  if (/simplificad|30\/2021/i.test(c[PROC_ORIG] || "") || criterioMaterial(c)) return null;
  // Com a base legal publicada, só contam as escolhas pelo valor: art. 19.º / 20.º n.º 1, alínea d) (ajuste direto) ou c) (consulta prévia).
  const bl = c[BASE_LEGAL] || "";
  if (/art/i.test(bl)) {
    const m = bl.match(/(?:19\.?\s*º|20\.?\s*º,?\s*n\.?\s*º\s*1),?\s*al[ií]nea\s*([a-z])\)/i);
    const alinea = m ? m[1].toLowerCase() : "";
    if (alinea !== (c[PROC] === "Ajuste direto" ? "d" : "c")) return null;
  }
  // Um contrato acima do próprio limite só pode ter sido feito por critério material (urgência, exclusividade…).
  const tipo = tipoCCP(c);
  if (tipo && c[VALOR] >= LIMITES[c[PROC]][tipo]) return null;
  return c[PROC];
};
const eurInt = v => eur.format(Math.round(v));

/* Art. 113.º, n.º 2: não pode ser convidado quem já recebeu, no ano em curso e nos dois anteriores,
   por ajuste direto (ou consulta prévia), contratos que somem o limite desse procedimento.
   Devolve Map(contrato -> {acumulado, limite, proc, tipo}) para os contratos que já estavam acima. */
function limite113(todos) {
  const grupos = new Map();
  for (const c of todos) {
    const proc = procCCP(c), tipo = tipoCCP(c);
    if (!proc || !tipo || !c[NIF_F] || c[NIF_F].startsWith("X:")) continue;
    const k = `${c[NIF_F]}|${proc}|${tipo}`;
    (grupos.get(k) || grupos.set(k, []).get(k)).push(c);
  }
  const out = new Map();
  for (const [k, lista] of grupos) {
    const [, proc, tipo] = k.split("|");
    const limite = LIMITES[proc][tipo];
    lista.sort((a, b) => a[DATA].localeCompare(b[DATA]));
    for (let i = 0; i < lista.length; i++) {
      const c = lista[i];
      if (c[DATA] < CCP_INICIO || c[DATA] > CCP_FIM) continue;
      const desde = `${+c[DATA].slice(0, 4) - 2}-01-01`;
      let acumulado = 0;
      for (let j = 0; j < i; j++) if (lista[j][DATA] >= desde && lista[j][DATA] < c[DATA]) acumulado += lista[j][VALOR];
      if (acumulado >= limite) out.set(c, { acumulado, limite, proc, tipo });
    }
  }
  return out;
}

/* Possível fracionamento: 2 ou mais ajustes diretos ao mesmo fornecedor, do mesmo tipo e da mesma classe CPV
   (4 primeiros dígitos), em 60 dias, cada um abaixo do limite mas que juntos o ultrapassam. */
function fracionamento(todos) {
  const grupos = new Map();
  for (const c of todos) {
    const tipo = tipoCCP(c);
    if (procCCP(c) !== "Ajuste direto" || !tipo || !c[NIF_F] || !c[CPV]) continue;
    const k = `${c[NIF_F]}|${tipo}|${String(c[CPV]).slice(0, 4)}`;
    (grupos.get(k) || grupos.set(k, []).get(k)).push(c);
  }
  const casos = [];
  for (const [k, lista] of grupos) {
    const limite = LIMITES["Ajuste direto"][k.split("|")[1]];
    const abaixo = lista.filter(c => c[VALOR] < limite).sort((a, b) => a[DATA].localeCompare(b[DATA]));
    let i = 0;
    while (i < abaixo.length) {
      let j = i, soma = 0;
      while (j < abaixo.length && Date.parse(abaixo[j][DATA]) - Date.parse(abaixo[i][DATA]) <= 60 * 864e5) soma += abaixo[j++][VALOR];
      if (j - i >= 2 && soma >= limite && abaixo[i][DATA] >= CCP_INICIO && abaixo[i][DATA] <= CCP_FIM) {
        casos.push({ nome: abaixo[i][FORN], contratos: abaixo.slice(i, j), soma, limite, cpv: abaixo[i][CPV_D] || abaixo[i][CPV] });
        i = j;
      } else i++;
    }
  }
  return casos.sort((a, b) => b.soma - a.soma);
}

// ---------- dica (tooltip) ----------
const dica = $("dica");
function mostrarDica(ev, html) {
  dica.innerHTML = html;
  dica.hidden = false;
  const r = dica.getBoundingClientRect();
  let x = ev.clientX + 14, y = ev.clientY + 14;
  if (x + r.width > innerWidth - 8) x = ev.clientX - r.width - 14;
  if (y + r.height > innerHeight - 8) y = ev.clientY - r.height - 14;
  dica.style.left = x + "px";
  dica.style.top = y + "px";
}
const esconderDica = () => { dica.hidden = true; };
function ligarDica(el, html, focavel = false) {
  el.addEventListener("mousemove", ev => mostrarDica(ev, html));
  el.addEventListener("mouseleave", esconderDica);
  if (!focavel) return;
  el.addEventListener("focus", () => {
    const b = el.getBoundingClientRect();
    mostrarDica({ clientX: b.left + b.width / 2, clientY: b.top }, html);
  });
  el.addEventListener("blur", esconderDica);
}

function svg(tag, attrs = {}, texto) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  if (texto != null) el.textContent = texto;
  return el;
}

// Barra com cantos arredondados só na ponta (4px), ancorada à base.
function barraV(x, y, w, h, r = 4) {
  r = Math.min(r, h, w / 2);
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
}
function barraH(x, y, w, h, r = 4) {
  r = Math.min(r, w, h / 2);
  return `M${x},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h - r}Q${x + w},${y + h} ${x + w - r},${y + h}H${x}Z`;
}

function passoBonito(max, alvo = 4) {
  const bruto = max / alvo;
  const mag = 10 ** Math.floor(Math.log10(bruto || 1));
  const n = bruto / mag;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * mag;
}

// ---------- carregar ----------
const ICONE_SOL = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4.5"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/></svg>`;
const ICONE_LUA = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/></svg>`;
function prepararTema() {
  const b = $("botao-tema"), raiz = document.documentElement;
  const mostrar = () => {
    const escuro = raiz.dataset.tema === "escuro";
    b.innerHTML = escuro ? ICONE_SOL : ICONE_LUA;
    b.setAttribute("aria-label", escuro ? "Mudar para o tema claro" : "Mudar para o tema escuro");
    b.title = escuro ? "Tema claro" : "Tema escuro";
  };
  const aplicar = t => {
    raiz.dataset.tema = t;
    mostrar();
  };
  b.addEventListener("click", () => {
    const t = raiz.dataset.tema === "escuro" ? "claro" : "escuro";
    try { localStorage.setItem("tema", t); } catch (e) { /* sem armazenamento: só nesta visita */ }
    aplicar(t);
  });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", e => {
    let guardado = null; try { guardado = localStorage.getItem("tema"); } catch (x) { /* nada */ }
    if (!guardado) aplicar(e.matches ? "escuro" : "claro");
  });
  mostrar();
}

async function iniciar() {
  prepararTema();
  if (LINK_DOAR) $("link-doar").href = LINK_DOAR;
  else $("link-doar").hidden = true;

  try {
    const r = await fetch(url("data/index.json"), { cache: "no-cache" });
    if (!r.ok) throw new Error(r.status);
    indice = await r.json();
  } catch {
    mostrarErro("Os dados ainda não estão disponíveis. Tente novamente daqui a alguns minutos.", iniciar);
    return;
  }
  const campo = $("campo-concelho");
  $("lista-concelhos").innerHTML = indice.municipios.map(m => `<option value="${esc(m.nome)}"></option>`).join("");
  const porNome = new Map(indice.municipios.map(m => [normalizar(m.nome), m]));
  const pedido = window.CONCELHO || new URLSearchParams(location.search).get("c");
  document.querySelector(".marca a").href = BASE.href;
  prepararPartilha();
  const inicial = indice.municipios.find(m => m.nif === pedido);
  contratoPendente = new URLSearchParams(location.search).get("contrato");
  campo.value = inicial ? inicial.nome : "";
  let escolhido = inicial ? inicial.nif : null;
  const escolher = () => {
    const m = porNome.get(normalizar(campo.value));
    $("ajuda-concelho").textContent = m || !campo.value ? "" : "Escolha um concelho da lista.";
    if (m && m.nif !== escolhido) { escolhido = m.nif; carregarConcelho(m.nif); }
  };
  irPara = nif => {
    const m = indice.municipios.find(x => x.nif === nif);
    if (!m) return;
    campo.value = m.nome;
    if (nif !== escolhido) { escolhido = nif; carregarConcelho(nif); }
    scrollTo({ top: 0, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  };
  campo.addEventListener("change", escolher);
  campo.addEventListener("input", () => { if (porNome.has(normalizar(campo.value))) escolher(); });
  // A lista de sugestões filtra pelo texto escrito: ao entrar no campo, esvaziá-lo para mostrar todos os concelhos.
  campo.addEventListener("focus", () => { campo.placeholder = campo.value || "Escreva o nome do concelho"; campo.value = ""; });
  campo.addEventListener("blur", () => { campo.placeholder = "Escreva o nome do concelho"; if (!porNome.has(normalizar(campo.value))) { campo.value = escolhido ? indice.municipios.find(m => m.nif === escolhido).nome : ""; $("ajuda-concelho").textContent = ""; } });
  $("sel-ano").addEventListener("change", desenhar);
  let t;
  $("exp-q").addEventListener("input", e => { clearTimeout(t); t = setTimeout(() => { exp.q = e.target.value; exp.alerta = ""; exp.pag = 0; desenharExplorador(); }, 200); });
  $("exp-proc").addEventListener("change", e => { exp.proc = e.target.value; exp.pag = 0; desenharExplorador(); });
  $("exp-area").addEventListener("change", e => { exp.area = e.target.value; exp.pag = 0; desenharExplorador(); });
  $("exp-limpar").addEventListener("click", () => filtrarExplorador({}));
  $("exp-csv").addEventListener("click", descarregarCSV);
  $("inicio-procurar").addEventListener("click", ev => { ev.preventDefault(); campo.focus(); });
  prepararNavegacao();
  if (escolhido) await carregarConcelho(escolhido); else mostrarInicio();
  let tr;
  addEventListener("resize", () => { clearTimeout(tr); tr = setTimeout(() => atual && (desenharAnos(), desenharProcAtual(), desenharMosaico()), 150); });
}

const normalizar = t => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim().toLowerCase();

function mostrarErro(texto, repetir) {
  const e = $("estado");
  e.hidden = false;
  e.className = "estado erro";
  e.innerHTML = `${esc(texto)} <button type="button" class="botao" id="repetir">Tentar novamente</button>`;
  $("repetir").addEventListener("click", repetir);
  $("conteudo").classList.remove("a-carregar");
}

async function carregarConcelho(nif) {
  const e = $("estado");
  e.className = "estado"; e.hidden = false;
  e.textContent = "A carregar dados…";
  $("inicio").hidden = true;
  $("sel-ano").closest("label").hidden = false;
  $("conteudo").classList.add("a-carregar");
  $("conteudo").setAttribute("aria-busy", "true");
  try {
    const r = await fetch(url(`data/${nif}.json`), { cache: "no-cache" });
    if (!r.ok) throw new Error(r.status);
    atual = await r.json();
  } catch {
    mostrarErro("Não foi possível carregar os dados deste concelho.", () => carregarConcelho(nif));
    return;
  } finally {
    $("conteudo").removeAttribute("aria-busy");
  }
  $("conteudo").classList.remove("a-carregar");
  extra = null;
  fetch(url(`data/extra/${nif}.json`), { cache: "no-cache" }).then(r => r.ok ? r.json() : null).catch(() => null)
    .then(x => { if (x && x.nif === atual.nif) { extra = x; desenharExtra(); } });
  const m = indice.municipios.find(x => x.nif === nif);
  // Com páginas próprias (geradas por pipeline/paginas.py), o endereço é o da página do concelho.
  history.replaceState(null, "", indice.paginas && m?.slug ? url(`c/${m.slug}/`) : `?c=${nif}`);
  $("p-feed").hidden = !(indice.paginas && m?.slug);
  if (indice.paginas && m?.slug) $("p-feed").href = url(`c/${m.slug}/feed.xml`);
  document.title = `${atual.nome}: O Dinheiro Público no Meu Concelho`;
  $("atualizado").textContent = `Dados atualizados a ${new Date(atual.atualizado).toLocaleDateString("pt-PT")}.`;

  const anos = [...new Set(atual.contratos.map(c => c[DATA].slice(0, 4)))].sort().reverse();
  const selAno = $("sel-ano");
  const ultimos5 = anos.slice(0, 5);
  selAno.innerHTML =
    `<option value="todos">Todos os anos (${anos.at(-1)}–${anos[0]})</option>` +
    (ultimos5.length > 1 ? `<option value="u5">Últimos 5 anos (${ultimos5.at(-1)}–${ultimos5[0]})</option>` : "") +
    anos.map(a => `<option value="${a}">${a}</option>`).join("");
  selAno.value = ultimos5.length > 1 ? "u5" : "todos";
  desenhar();
  if (contratoPendente) { const id = contratoPendente; contratoPendente = null; abrirContrato(id); }
}

function filtrados() {
  const v = $("sel-ano").value;
  if (v === "todos") return atual.contratos;
  if (v === "u5") {
    const anos = [...new Set(atual.contratos.map(c => c[DATA].slice(0, 4)))].sort().reverse().slice(0, 5);
    return atual.contratos.filter(c => anos.includes(c[DATA].slice(0, 4)));
  }
  return atual.contratos.filter(c => c[DATA].startsWith(v));
}

// ---------- desenhar ----------
function desenhar() {
  const cs = filtrados();
  $("estado").hidden = cs.length > 0;
  if (!cs.length) $("estado").textContent = "Sem contratos neste período.";
  for (const id of ["kpis", "bloco-anos", "bloco-proc", "bloco-forn", "bloco-area", "bloco-alertas", "bloco-ad", "bloco-exp"]) $(id).hidden = !cs.length;
  if (!cs.length) $("bloco-mapa").hidden = true;
  if (extra) desenharExtra(); else { $("bloco-prr").hidden = true; $("bloco-contas").hidden = true; $("bloco-anuario").hidden = true; $("bloco-apoios").hidden = true; $("bloco-tc").hidden = true; $("bloco-anuncios").hidden = true; $("bloco-pt2030").hidden = true; }
  if (!cs.length) return;

  const total = cs.reduce((s, c) => s + c[VALOR], 0);
  const porProc = Object.fromEntries(PROCS.map(p => [p, { v: 0, n: 0 }]));
  for (const c of cs) { porProc[c[PROC]].v += c[VALOR]; porProc[c[PROC]].n++; }
  const forn = agruparFornecedores(cs);

  desenharAlertas(cs);
  desenharHeroi(cs, total, porProc, forn);
  desenharAnos();
  desenharProc(total, porProc);
  desenharFornecedores(forn.slice(0, 10));
  const temArea = cs.some(c => c[AREA]);
  $("bloco-area").hidden = !temArea;
  if (temArea) desenharAreas(cs, total);
  desenharMapa();
  desenharAjustes(cs);
  prepararExplorador(cs);
  desenharNavegacao();
}

// Lista de barras horizontais em HTML: legível a qualquer largura e navegável por teclado.
function listaBarras(alvo, itens, rotuloAria) {
  const max = Math.max(...itens.map(i => i.v), 0) || 1;
  const ol = document.createElement("ol");
  ol.className = "barras";
  ol.setAttribute("aria-label", rotuloAria);
  for (const it of itens) {
    const li = document.createElement("li");
    const el = document.createElement(it.acao ? "button" : "div");
    el.className = "barra-item";
    if (it.acao) { el.type = "button"; el.addEventListener("click", it.acao); el.setAttribute("aria-label", `${it.nome}: ${it.valor}. ${it.dicaTexto || ""} Ver contratos.`); }
    el.innerHTML = `<span class="barra-nome">${esc(it.nome)}</span>
      <span class="barra-trilho"><span class="barra-fill${it.cinza ? " cinza" : ""}" style="--p:${Math.max(0.005, it.v / max)}"></span><span class="barra-valor">${esc(it.valor)}</span></span>`;
    ligarDica(el, it.dica);
    li.append(el);
    ol.append(li);
  }
  alvo.replaceChildren(ol);
}

// ---------- áreas ----------
function desenharAreas(cs, total) {
  const m = new Map();
  for (const c of cs) {
    const a = c[AREA] || "Sem classificação";
    const e = m.get(a) || { nome: a, v: 0, n: 0 };
    e.v += c[VALOR]; e.n++; m.set(a, e);
  }
  const lista = [...m.values()].filter(e => e.v > 0).sort((a, b) => b.v - a.v);
  const top = lista.slice(0, 14), resto = lista.slice(14);
  if (resto.length) top.push({ nome: `Outras ${resto.length} áreas`, v: resto.reduce((s, e) => s + e.v, 0), n: resto.reduce((s, e) => s + e.n, 0), agregado: true });
  areasAtuais = { itens: top, total };
  desenharMosaico();
}

// Mosaico (treemap "squarified"): área de cada retângulo proporcional ao valor.
let areasAtuais = null;
function squarify(itens, x, y, w, h) {
  const out = [], soma = itens.reduce((s, i) => s + i.v, 0);
  let fila = [], resto = itens.map(i => ({ ...i, a: (i.v / soma) * w * h }));
  const pior = (f, lado) => { const s = f.reduce((t, i) => t + i.a, 0), mx = Math.max(...f.map(i => i.a)), mn = Math.min(...f.map(i => i.a)); return Math.max((lado * lado * mx) / (s * s), (s * s) / (lado * lado * mn)); };
  const assentar = f => {
    const s = f.reduce((t, i) => t + i.a, 0);
    if (w >= h) { const lw = s / h; let yy = y; for (const i of f) { const ih = i.a / lw; out.push({ ...i, x, y: yy, w: lw, h: ih }); yy += ih; } x += lw; w -= lw; }
    else { const lh = s / w; let xx = x; for (const i of f) { const iw = i.a / lh; out.push({ ...i, x: xx, y, w: iw, h: lh }); xx += iw; } y += lh; h -= lh; }
  };
  while (resto.length) {
    const lado = Math.min(w, h), i = resto[0];
    if (!fila.length || pior([...fila, i], lado) <= pior(fila, lado)) { fila.push(i); resto.shift(); }
    else { assentar(fila); fila = []; }
  }
  if (fila.length) assentar(fila);
  return out;
}
function desenharMosaico() {
  const alvo = $("graf-area");
  if (!areasAtuais || !alvo.clientWidth) return;
  const { itens, total } = areasAtuais, W = alvo.clientWidth, H = alvo.clientHeight, gap = 2;
  const max = Math.max(...itens.filter(i => !i.agregado).map(i => i.v));
  const rampa = ["--r2", "--r3", "--r4", "--r5", "--r6"];
  alvo.replaceChildren(...squarify(itens, 0, 0, W, H).map(r => {
    const b = document.createElement("button");
    b.type = "button";
    const nivel = r.agregado ? -1 : Math.min(4, Math.floor(Math.sqrt(r.v / max) * 5));
    b.className = "tile" + (r.agregado ? " outros" : ` n${nivel}`) + (nivel === 0 ? " claro" : "") +
      (r.w < 130 || r.h < 80 ? " pequeno" : "") + (r.w < 90 || r.h < 64 ? " mini" : "") + (r.w < 34 || r.h < 22 ? " nada" : "");
    if (!r.agregado) b.style.background = `var(${rampa[nivel]})`;
    Object.assign(b.style, { left: `${r.x + gap / 2}px`, top: `${r.y + gap / 2}px`, width: `${Math.max(0, r.w - gap)}px`, height: `${Math.max(0, r.h - gap)}px` });
    b.innerHTML = `<span class="t-nome">${esc(r.nome)}</span><span class="t-valor">${eurCompacto(r.v)}</span><span class="t-pct">${pct(r.v / total)} · ${num(r.n)} contratos</span>`;
    b.setAttribute("aria-label", `${r.nome}: ${eurCompacto(r.v)}, ${pct(r.v / total)} do valor, ${num(r.n)} contratos.${r.agregado ? "" : " Ver contratos."}`);
    if (r.agregado) b.disabled = true; else b.addEventListener("click", () => filtrarExplorador({ area: r.nome }));
    ligarDica(b, `<b>${esc(r.nome)}</b><br>${eur.format(r.v)} (${pct(r.v / total)})<br>${num(r.n)} contratos`);
    return b;
  }));
}

// ---------- mapa de comparação ----------
let mapaGeo = null, metricaMapa = "ad5";
async function desenharMapa() {
  const bloco = $("bloco-mapa");
  if (!indice?.municipios?.some(m => m.v5 != null)) { bloco.hidden = true; return; }
  if (!mapaGeo) {
    try { mapaGeo = await (await fetch(url("mapa.json"))).json(); } catch { bloco.hidden = true; return; }
    $("mapa").innerHTML = `<svg viewBox="0 0 ${mapaGeo.w} ${mapaGeo.h}" role="presentation">${mapaGeo.c.map(c => `<path d="${c.d}" data-nif="${c.n}"></path>`).join("")}</svg>`;
    const porNif = new Map(indice.municipios.map(m => [m.nif, m]));
    $("pilula-vh").hidden = !indice.municipios.some(m => m.hab);
    for (const p of $("mapa").querySelectorAll("path")) {
      const m = porNif.get(p.dataset.nif);
      if (!m) { p.classList.add("sem"); continue; }
      p.addEventListener("click", () => irPara(m.nif));
      p.addEventListener("mousemove", e => mostrarDica(e, `<b>${esc(m.nome)}</b><br>${valorMetrica(m)}`));
      p.addEventListener("mouseleave", esconderDica);
    }
    for (const b of document.querySelectorAll("[data-metrica]")) b.addEventListener("click", () => {
      metricaMapa = b.dataset.metrica;
      for (const o of document.querySelectorAll("[data-metrica]")) o.setAttribute("aria-checked", String(o === b));
      desenharMapa();
    });
    const ilhas = indice.municipios.filter(m => /aut[oó]noma/i.test(m.regiao) && !mapaGeo.c.some(c => c.n === m.nif));
    $("ilhas").innerHTML = ilhas.map(m => `<button type="button" data-nif="${m.nif}">${esc(m.nome.replace(/\s*\(.*\)$/, ""))}</button>`).join("");
    for (const b of $("ilhas").querySelectorAll("button")) b.addEventListener("click", () => irPara(b.dataset.nif));
  }
  bloco.hidden = false;
  const ms = indice.municipios.filter(m => m.v5 > 0 && (metricaMapa !== "vh" || m.hab));
  const val = m => valMetrica(m, metricaMapa);
  // Escala por quantis (6 classes), para o contraste não ficar todo em Lisboa e Porto.
  const ord = ms.map(val).sort((a, b) => a - b);
  const cortes = [1, 2, 3, 4, 5].map(k => ord[Math.floor((k / 6) * (ord.length - 1))]);
  const classe = v => cortes.filter(c => v > c).length;
  const porNif = new Map(ms.map(m => [m.nif, m]));
  for (const p of $("mapa").querySelectorAll("path")) {
    const m = porNif.get(p.dataset.nif);
    p.classList.toggle("atual", p.dataset.nif === atual?.nif);
    if (m) p.style.fill = `var(--r${classe(val(m)) + 1})`;
  }
  const atualP = $("mapa").querySelector("path.atual");
  if (atualP) atualP.parentNode.append(atualP); // por cima dos vizinhos, para o contorno se ver
  const fmt = v => metricaMapa === "ad5" ? pct(v) : metricaMapa === "vh" ? eurInt(v) : eurCompacto(v);
  const nifAtual = atual?.nif;
  $("mapa-legenda").innerHTML = `<span>${fmt(ord[0])}</span><span class="rampa">${[1, 2, 3, 4, 5, 6].map(i => `<i style="background:var(--r${i})"></i>`).join("")}</span><span>${fmt(ord.at(-1))}</span>`;
  const anos = (indice.municipios.find(m => m.nif === nifAtual) || indice.municipios[0]).anos5 || [];
  $("mapa-nota").textContent = (metricaMapa === "ad5"
    ? "Parte do valor contratado que foi por ajuste direto"
    : metricaMapa === "vh" ? "Valor contratado por habitante (habitantes segundo o Anuário Financeiro dos Municípios)" : "Valor contratado") + ` nos últimos cinco anos com dados${anos.length ? ` (${anos[0]} a ${anos[1]})` : ""}, em cada câmara. Cores mais escuras, valores mais altos. Toque num concelho para o abrir.`;
  const rank = ms.slice().sort((a, b) => val(b) - val(a));
  const pos = rank.findIndex(m => m.nif === nifAtual);
  $("mapa-rank-titulo").textContent = pos >= 0 ? `${atual.nome} fica em ${num(pos + 1)}.º lugar entre ${num(rank.length)}, do valor mais alto para o mais baixo` : "";
  const li = (m, i) => `<li${m.nif === nifAtual ? ' class="atual"' : ""}><span class="pos">${num(i + 1)}.º</span><button type="button" data-nif="${m.nif}">${esc(m.nome)}</button><span>${fmt(val(m))}</span></li>`;
  let html = rank.slice(0, 5).map(li).join("");
  if (pos >= 5) html += `<li class="sep" aria-hidden="true"></li>` + rank.slice(Math.max(5, pos - 1), pos + 2).map((m, k) => li(m, Math.max(5, pos - 1) + k)).join("");
  $("mapa-rank").innerHTML = html;
  for (const b of $("mapa-rank").querySelectorAll("button")) b.addEventListener("click", () => irPara(b.dataset.nif));
}
function valMetrica(m, k) { return k === "ad5" ? m.ad5 : k === "vh" ? m.v5 / m.hab : m.v5; }
function valorMetrica(m) {
  return metricaMapa === "ad5" ? `${pct(m.ad5)} em ajuste direto` : metricaMapa === "vh" ? (m.hab ? `${eurInt(m.v5 / m.hab)} por habitante` : "sem dados de habitantes") : `${eurCompacto(m.v5)} contratados`;
}

// ---------- página inicial (nacional) ----------
const mediana = a => { const o = a.slice().sort((x, y) => x - y), n = o.length; return n ? (n % 2 ? o[(n - 1) / 2] : (o[n / 2 - 1] + o[n / 2]) / 2) : 0; };
function mostrarInicio() {
  atual = null; extra = null;
  $("estado").hidden = true;
  $("conteudo").classList.remove("a-carregar");
  for (const sec of document.querySelectorAll("#conteudo section")) sec.hidden = true;
  $("inicio").hidden = false;
  $("secoes").hidden = true;
  $("kpis").hidden = true;
  $("sel-ano").closest("label").hidden = true;
  document.title = "O Dinheiro Público no Meu Concelho";
  desenharInicio();
  desenharMapa();
}
function desenharInicio() {
  const ms = indice.municipios.filter(m => m.v5 >= 5e6);
  const total = indice.municipios.reduce((s, m) => s + (m.v5 || 0), 0);
  const n = indice.municipios.reduce((s, m) => s + (m.n || 0), 0);
  const anos = indice.municipios[0]?.anos5 || [];
  $("inicio-frase").innerHTML = `As ${num(indice.municipios.length)} câmaras municipais assinaram <strong>${(total / 1e9).toLocaleString("pt-PT", { maximumFractionDigits: 1 })} mil milhões de euros</strong> em contratos públicos nos últimos cinco anos com dados${anos.length ? ` (${anos[0]} a ${anos[1]})` : ""}. Escolha o seu concelho para ver a quem paga, como contrata e o que merece uma pergunta.`;
  const li = (m, i, f) => `<li><span class="pos">${num(i + 1)}.º</span><button type="button" data-nif="${m.nif}">${esc(m.nome.replace(/\s*\(.*\)$/, ""))}</button><span>${f(m)}</span></li>`;
  const quadro = (titulo, lista, f) => `<div class="ranking"><h3 class="subtitulo">${titulo}</h3><ol class="mapa-rank">${lista.slice(0, 10).map((m, i) => li(m, i, f)).join("")}</ol></div>`;
  const comHab = ms.filter(m => m.hab);
  $("rankings").innerHTML =
    quadro("Mais ajuste direto", ms.slice().sort((a, b) => b.ad5 - a.ad5), m => pct(m.ad5)) +
    quadro("Menos ajuste direto", ms.slice().sort((a, b) => a.ad5 - b.ad5), m => pct(m.ad5)) +
    (comHab.length ? quadro("Mais contratado por habitante", comHab.slice().sort((a, b) => b.v5 / b.hab - a.v5 / a.hab), m => eurInt(m.v5 / m.hab)) : "");
  for (const b of $("rankings").querySelectorAll("button")) b.addEventListener("click", () => irPara(b.dataset.nif));
}

// Posição e medianas de um concelho (últimos 5 anos com dados), para pôr os números em contexto.
function contextoConcelho(m) {
  const ms = indice.municipios.filter(x => x.v5 >= 5e6 && x.ad5 != null);
  if (!m || m.ad5 == null || !(m.v5 >= 5e6)) return "";
  const pos = ms.filter(x => x.ad5 > m.ad5).length + 1;
  const grupo = m.dim ? ms.filter(x => x.dim === m.dim) : [];
  const anos = m.anos5 || [];
  let t = `Nos últimos cinco anos com dados${anos.length ? ` (${anos[0]} a ${anos[1]})` : ""}, ${atual.nome.replace(/\s*\(.*\)$/, "")} contratou ${pct(m.ad5)} do valor por ajuste direto: <b>${num(pos)}.º entre ${num(ms.length)}</b> câmaras (1.º é a que mais usa), com mediana nacional de ${pct(mediana(ms.map(x => x.ad5)))}`;
  if (grupo.length > 10) t += ` e de ${pct(mediana(grupo.map(x => x.ad5)))} nas câmaras ${DIMENSAO[m.dim][0]}`;
  t += ".";
  if (m.hab) {
    const comHab = ms.filter(x => x.hab);
    t += ` Contratou ${eurInt(m.v5 / m.hab)} por habitante, contra uma mediana de ${eurInt(mediana(comHab.map(x => x.v5 / x.hab)))}.`;
  }
  return t;
}

// ---------- PRR e contas ----------
function desenharExtra() {
  desenharPRR(extra?.prr);
  setTimeout(desenharNavegacao, 0);
  desenharContas(extra?.ine, extra?.cfp);
  desenharAnuario(extra?.anuario);
  desenharApoios(extra?.subvencoes);
  desenharTC(extra?.tcontas);
  desenharAnuncios(extra?.anuncios);
  desenharPT2030(extra?.pt2030);
}

// Anúncios de concursos: prazos para apresentar propostas.
function desenharAnuncios(an) {
  const n = an ? Object.values(an.n || {}).reduce((s, x) => s + x, 0) : 0;
  $("bloco-anuncios").hidden = !n;
  if (!n) return;
  const anos = Object.keys(an.por_ano || {}).sort();
  const dias = v => v == null ? "—" : `${num(Math.round(v))} dias`;
  $("anuncios-nota").textContent = `${num(n)} concursos anunciados pela câmara entre ${anos[0]} e ${anos.at(-1)}. O prazo para apresentar propostas diz quanto tempo as empresas têm para preparar uma proposta.`;
  const kpi = (rot, val, det, alerta) => `<div class="kpi${alerta ? " kpi-alerta" : ""}"><div class="rotulo">${rot}</div><div class="valor">${val}</div><div class="det">${det}</div></div>`;
  const m = an.mediana || {}, nac = an.nacional || {};
  $("anuncios-kpis").innerHTML =
    (m.bens != null ? kpi("Prazo habitual, bens e serviços", dias(m.bens), `${num(an.n.bens)} concursos · no país: ${dias(nac.bens)}`, m.bens < nac.bens * 0.75) : "") +
    (m.obras != null ? kpi("Prazo habitual, obras", dias(m.obras), `${num(an.n.obras)} concursos · no país: ${dias(nac.obras)}`, m.obras < nac.obras * 0.75) : "") +
    kpi("Concursos com prazo curto", num(an.curtos.length), `${eurCompacto(an.curtos.reduce((s, c) => s + c[3], 0))} em preço base`, false);
  $("anuncios-curtos-titulo").textContent = an.curtos.length ? "Concursos com prazo curto" : "Nenhum concurso grande com prazo curto";
  const data = d => new Date(d).toLocaleDateString("pt-PT");
  $("tab-anuncios").innerHTML = an.curtos.length
    ? `<thead><tr><th>Concurso</th><th>Anunciado</th><th class="num">Preço base</th><th class="num">Prazo</th></tr></thead><tbody>` +
      an.curtos.slice(0, 20).map(([d, desc, tipo, preco, prazo, url]) =>
        `<tr><td>${url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(cortar(desc, 120))}</a>` : esc(cortar(desc, 120))}<div class="sub">${tipo === "obras" ? "Obras" : "Bens e serviços"}</div></td><td>${data(d)}</td><td class="num">${eur.format(preco)}</td><td class="num">${prazo} dias</td></tr>`).join("") + `</tbody>`
    : "";
}

// Portugal 2030: operações aprovadas à câmara.
function desenharPT2030(pt) {
  const ops = pt?.operacoes || [];
  $("bloco-pt2030").hidden = !ops.length;
  if (!ops.length) return;
  const ix = Object.fromEntries((pt.colunas || []).map((c, i) => [c, i]));
  const ap = ops.reduce((s, o) => s + o[ix.fundo_aprovado], 0), pg = ops.reduce((s, o) => s + o[ix.fundo_pago], 0);
  const hoje = new Date().toISOString().slice(0, 10);
  const atrasadas = ops.filter(o => o[ix.conclusao_prevista] && o[ix.conclusao_prevista] < hoje && !o[ix.conclusao_efetiva] && !/conclu|encerr/i.test(o[ix.estado]));
  $("pt2030-nota").textContent = `Operações do Portugal 2030 em que a câmara é a beneficiária, com o dinheiro europeu aprovado e o já pago. Dados de ${new Date(pt.data).toLocaleDateString("pt-PT")}. Fonte: Agência para o Desenvolvimento e Coesão (dados.gov.pt).`;
  const kpi = (rot, val, det, alerta) => `<div class="kpi${alerta ? " kpi-alerta" : ""}"><div class="rotulo">${rot}</div><div class="valor">${val}</div><div class="det">${det}</div></div>`;
  $("pt2030-kpis").innerHTML =
    kpi("Operações aprovadas", num(ops.length), `${eurCompacto(ops.reduce((s, o) => s + o[ix.custo_elegivel], 0))} de investimento elegível`) +
    kpi("Fundos europeus aprovados", eurCompacto(ap), "") +
    kpi("Já pago", pct(ap ? pg / ap : 0), eurCompacto(pg)) +
    kpi("Fora do prazo previsto", num(atrasadas.length), "operações com data de conclusão já passada e ainda abertas", atrasadas.length > 0);
  const data = d => d ? new Date(d).toLocaleDateString("pt-PT") : "";
  $("tab-pt2030").innerHTML = `<thead><tr><th>Operação</th><th class="num">Fundo aprovado</th><th>Pago</th><th>Conclusão</th></tr></thead><tbody>` +
    ops.map(o => {
      const f = o[ix.fundo_aprovado] ? Math.min(1, o[ix.fundo_pago] / o[ix.fundo_aprovado]) : 0;
      const atr = atrasadas.includes(o);
      const concl = o[ix.conclusao_efetiva] ? `Concluída a ${data(o[ix.conclusao_efetiva])}` : o[ix.conclusao_prevista] ? `${atr ? "Prevista para " : "Prevista "}${data(o[ix.conclusao_prevista])}${atr ? ' <span class="etiqueta etiqueta-alerta">atrasada</span>' : ""}` : "";
      return `<tr><td>${esc(o[ix.operacao])}<div class="sub">${esc(o[ix.area])} · ${esc(o[ix.estado])}</div></td><td class="num">${eur.format(o[ix.fundo_aprovado])}</td><td class="num"><span class="progresso" aria-hidden="true"><i style="width:${f * 100}%"></i></span>${pct(f)}</td><td>${concl}</td></tr>`;
    }).join("") + `</tbody>`;
}

// Tribunal de Contas: relatórios de auditoria e acórdãos que nomeiam a câmara.
const TIPO_TC = { auditoria: "Relatório de auditoria", acordao_1s: "Acórdão da 1.ª Secção", acordao_1s_recurso: "Acórdão de recurso (1.ª Secção)" };
function desenharTC(tc) {
  const itens = tc?.itens || [];
  $("bloco-tc").hidden = !extra?.datas?.tcontas;
  if ($("bloco-tc").hidden) return;
  const nAc = itens.filter(i => i[1] !== "auditoria").length;
  $("tc-nota").textContent = itens.length
    ? `${num(itens.length)} documento${itens.length > 1 ? "s" : ""} do Tribunal de Contas em que a câmara é nomeada${nAc ? `, dos quais ${num(nAc)} acórdão${nAc > 1 ? "s" : ""} da 1.ª Secção` : ""}.`
    : "O Tribunal de Contas não publicou relatórios de auditoria nem acórdãos da 1.ª Secção que nomeiem esta câmara no resumo.";
  const data = d => d ? new Date(d).toLocaleDateString("pt-PT") : "";
  $("tc-lista").innerHTML = itens.slice(0, 40).map(([d, tipo, titulo, resumo, cat, url]) =>
    `<li class="tc-item${tipo !== "auditoria" ? " tc-acordao" : ""}"><div class="tc-cab"><span class="etiqueta">${esc(TIPO_TC[tipo] || tipo)}${cat && cat !== "Auditoria" ? ` · ${esc(cat)}` : ""}</span><span class="tc-data">${data(d)}</span></div>
      <a href="${esc(url)}" target="_blank" rel="noopener">${esc(resumo || titulo)}</a>${resumo ? `<div class="sub">${esc(titulo)}</div>` : ""}</li>`).join("");
}

// Apoios e subsídios (Lei 64/2013, listas anuais da IGF).
function desenharApoios(sv) {
  const anos = Object.keys(sv?.por_ano || {}).sort();
  $("bloco-apoios").hidden = !anos.length;
  if (!anos.length) return;
  const total = anos.reduce((s, a) => s + sv.por_ano[a][0], 0), n = anos.reduce((s, a) => s + sv.por_ano[a][1], 0);
  $("apoios-nota").textContent = `Apoios, subsídios e outros benefícios públicos que a câmara declarou ter dado entre ${anos[0]} e ${anos.at(-1)}: ${eur.format(total)} em ${num(n)} decisões. Inclui dinheiro a associações, coletividades, empresas municipais e empresas privadas. As pessoas singulares aparecem sem nome. Fonte: Inspeção-Geral de Finanças, listas da Lei 64/2013 publicadas em dados.gov.pt.`;
  listaBarras($("apoios-anos"), anos.slice().reverse().map(a => ({ nome: a, v: sv.por_ano[a][0], valor: `${eurCompacto(sv.por_ano[a][0])} · ${num(sv.por_ano[a][1])} apoios`, dica: `<b>${a}</b><br>${eur.format(sv.por_ano[a][0])} em ${num(sv.por_ano[a][1])} apoios` })), "Apoios dados pela câmara por ano");
  // Agrupar por beneficiário
  const ix = Object.fromEntries((sv.colunas || []).map((c, i) => [c, i]));
  const porBen = new Map();
  for (const l of sv.linhas || []) {
    const k = l[ix.nif] || l[ix.beneficiario];
    const b = porBen.get(k) || { nif: l[ix.nif], nome: l[ix.beneficiario], v: 0, n: 0, anos: new Set(), fins: [] };
    b.v += l[ix.montante]; b.n++; b.anos.add(l[ix.ano]);
    if (l[ix.finalidade] && b.fins.length < 3) b.fins.push(l[ix.finalidade]);
    porBen.set(k, b);
  }
  // Fornecedores com contratos (pessoas singulares ficam de fora deste cruzamento)
  const forn = new Map();
  for (const c of atual?.contratos || []) {
    const f = c[NIF_F];
    if (!f || f.startsWith("P")) continue;
    const x = forn.get(f) || { v: 0, n: 0 }; x.v += c[VALOR]; x.n++; forn.set(f, x);
  }
  const lista = [...porBen.values()].sort((a, b) => b.v - a.v);
  const ambos = lista.filter(b => b.nif && !b.nif.startsWith("P") && forn.has(b.nif));
  const top = lista.slice(0, 15);
  const linha = b => {
    const f = forn.get(b.nif);
    const marca = f && !b.nif.startsWith("P") ? `<span class="etiqueta">também fornecedor: ${num(f.n)} contrato${f.n > 1 ? "s" : ""}, ${eurCompacto(f.v)}</span>` : "";
    return `<tr><td>${esc(b.nome)}${marca}<div class="sub">${esc(cortar(b.fins[0] || "", 140))}</div></td><td>${[...b.anos].sort().join(", ")}</td><td class="num">${num(b.n)}</td><td class="num">${eur.format(b.v)}</td></tr>`;
  };
  const cab = `<thead><tr><th>Beneficiário</th><th>Anos</th><th class="num">Apoios</th><th class="num">Montante</th></tr></thead>`;
  $("tab-apoios").innerHTML = cab + `<tbody>${top.map(linha).join("")}</tbody>`;
  $("apoios-ambos-titulo").textContent = ambos.length
    ? `Recebem apoios e também têm contratos com a câmara (${ambos.length})`
    : "Nenhum beneficiário dos maiores apoios aparece também como fornecedor";
  $("apoios-ambos-nota").hidden = !ambos.length;
  $("tab-apoios-ambos").innerHTML = ambos.length ? cab + `<tbody>${ambos.slice(0, 30).map(linha).join("")}</tbody>` : "";
}

// Anuário Financeiro dos Municípios Portugueses (Ordem dos Contabilistas Certificados).
const DIMENSAO = { P: ["pequenas", "até 20 mil habitantes"], M: ["médias", "entre 20 mil e 100 mil habitantes"], G: ["grandes", "mais de 100 mil habitantes"] };
const IND_ANUARIO = [
  ["divida_hab", "Dívida por habitante", v => eur.format(v), "Dívidas a bancos e a fornecedores e outras, a dividir pelos habitantes."],
  ["indice_divida", "Índice de dívida total", v => pct(v), "Dívida total em percentagem da média da receita corrente líquida dos três anos anteriores. O limite legal é 150%."],
  ["trab_1000", "Trabalhadores por mil habitantes", v => v.toLocaleString("pt-PT", { maximumFractionDigits: 1 }), "Pessoas ao serviço da câmara por cada mil habitantes."],
  ["resultado_hab", "Resultado líquido por habitante", v => eur.format(v), "Rendimentos menos gastos do ano, a dividir pelos habitantes. Negativo quer dizer prejuízo."],
];
function desenharAnuario(an) {
  const g = an?.grupo, rk = an?.rankings || [];
  $("bloco-anuario").hidden = !(g || rk.length);
  if ($("bloco-anuario").hidden) return;
  const [nomeDim, faixa] = DIMENSAO[g?.dimensao] || ["", ""];
  const a = an.anexo || {};
  $("anuario-nota").textContent = g
    ? `O Anuário Financeiro dos Municípios Portugueses de ${an.ano} classifica ${atual.nome} entre as ${g.n} câmaras ${nomeDim} (${faixa}${a.habitantes ? `; ${num(a.habitantes)} habitantes` : ""}). Cada linha mostra onde fica, de quem tem mais para quem tem menos. Fonte: Ordem dos Contabilistas Certificados, contas de ${an.ano}.`
    : `Fonte: Anuário Financeiro dos Municípios Portugueses de ${an.ano}, Ordem dos Contabilistas Certificados.`;
  const caixa = $("anuario-comp");
  caixa.innerHTML = "";
  for (const [k, rot, fmt, expl] of IND_ANUARIO) {
    const c = g?.comp?.[k], v = an.indicadores?.[k];
    if (!c || v == null) continue;
    const f = c.n > 1 ? (c.pos - 1) / (c.n - 1) : 0;
    const alerta = k === "indice_divida" && v > 1.5;
    const linha = document.createElement("div");
    linha.className = "comp" + (alerta ? " comp-alerta" : "");
    linha.innerHTML = `
      <div class="comp-texto"><div class="comp-rot">${rot}</div><div class="comp-val">${fmt(v)}</div>
        <div class="comp-det">Mediana das câmaras ${nomeDim}: ${fmt(c.mediana)}</div></div>
      <div class="comp-pista" role="img" aria-label="${c.pos}.ª de ${c.n} câmaras ${nomeDim}, por ordem decrescente">
        <div class="comp-linha"><i class="comp-med" style="left:50%"></i><b class="comp-ponto" style="left:${f * 100}%"></b></div>
        <div class="comp-ext"><span>mais alto</span><span>${c.pos}.ª de ${c.n}</span><span>mais baixo</span></div>
      </div>`;
    ligarDica(linha, `<b>${rot}</b><br>${esc(expl)}`);
    caixa.append(linha);
  }
  $("anuario-rank-titulo").textContent = rk.length ? `Rankings do Anuário em que aparece (${rk.length})` : "Não aparece em nenhum ranking do Anuário";
  $("anuario-rankings").innerHTML = rk.slice().sort((x, y) => x.pos - y.pos || x.r - y.r).map(r =>
    `<li><span class="pos">${r.pos}.º</span><span>${esc(r.titulo)}</span></li>`).join("");
}

function desenharPRR(prr) {
  const t = prr?.territorio || {}, cam = prr?.camara || [];
  $("bloco-prr").hidden = !(t.aprovado || cam.length);
  if ($("bloco-prr").hidden) return;
  const camC = cam.reduce((s, p) => s + p.contratado, 0), camP = cam.reduce((s, p) => s + p.pago, 0);
  $("prr-kpis").innerHTML = `
    <div class="kpi"><div class="rotulo">Aprovado no concelho</div><div class="valor">${eurCompacto(t.aprovado || 0)}</div><div class="det">${num(t.projetos || 0)} projetos, de todas as entidades</div></div>
    <div class="kpi"><div class="rotulo">Já pago no concelho</div><div class="valor">${pct(t.aprovado ? t.pago / t.aprovado : 0)}</div><div class="det">${eurCompacto(t.pago || 0)}</div></div>
    <div class="kpi"><div class="rotulo">Projetos da câmara</div><div class="valor">${num(cam.length)}</div><div class="det">${eurCompacto(camC)} contratados</div></div>
    <div class="kpi"><div class="rotulo">Recebido pela câmara</div><div class="valor">${pct(camC ? camP / camC : 0)}</div><div class="det">${eurCompacto(camP)}</div></div>`;
  const comp = (t.por_componente || []).filter(c => c[1] > 0);
  listaBarras($("prr-comp"), comp.slice(0, 10).map(([c, ap, pg]) => ({
    nome: COMPONENTES_PRR[c] || c, v: ap,
    valor: `${eurCompacto(ap)} · ${pct(ap ? pg / ap : 0)} pago`,
    dica: `<b>${esc(COMPONENTES_PRR[c] || c)}</b> (${c})<br>Aprovado: ${eur.format(ap)}<br>Pago: ${eur.format(pg)}`,
  })), "PRR aprovado no concelho por componente");
  const data = d => d ? new Date(d).toLocaleDateString("pt-PT") : "";
  $("tab-prr").innerHTML = cam.length
    ? `<thead><tr><th>Projeto</th><th class="col-area">Área</th><th class="num">Contratado</th><th>Pago</th><th>Conclusão</th></tr></thead><tbody>` +
      cam.map(p => {
        const c = (p.investimento || p.codigo).match(/C\d{2}/)?.[0];
        const f = p.contratado ? Math.min(1, p.pago / p.contratado) : 0; // pago nunca acima do contratado
        const concl = p.conclusao_efetiva ? `Concluído a ${data(p.conclusao_efetiva)}` : p.conclusao_prevista ? `Previsto ${data(p.conclusao_prevista)}` : "";
        return `<tr><td>${esc(p.projeto || p.codigo)}</td><td class="col-area">${esc(COMPONENTES_PRR[c] || "")}</td><td class="num">${eur.format(p.contratado)}</td><td class="num"><span class="progresso" aria-hidden="true"><i style="width:${f * 100}%"></i></span>${pct(f)}</td><td>${concl}</td></tr>`;
      }).join("") + `</tbody>`
    : `<tbody><tr><td>A câmara não aparece como beneficiária final de projetos do PRR.</td></tr></tbody>`;
}

function desenharContas(ine, cfp) {
  const econ = ine?.economica || {};
  const anos = Object.keys(econ).sort();
  $("bloco-contas").hidden = !anos.length && !cfp;
  desenharCFP(cfp);
  if (!anos.length) return;
  const ult = anos.at(-1), d = econ[ult];
  const total = d.D?.[1] || 0;
  $("contas-nota").textContent = `Despesa paga pela câmara por tipo de despesa, em ${ult} (${eur.format(total)} no total). Inclui salários, transferências e tudo o que não passa por contratos públicos. Fonte: INE, com dados da DGAL. A despesa por função (educação, habitação, transportes…) e o orçamento face à execução não estão publicados em dados abertos para todas as câmaras.`;
  // Evolução do total
  const serie = anos.map(a => ({ nome: a, v: econ[a].D?.[1] || 0 }));
  listaBarras($("contas-anos"), serie.slice().reverse().map(x => ({ nome: x.nome, v: x.v, valor: eurCompacto(x.v), dica: `<b>${x.nome}</b><br>${eur.format(x.v)}` })), "Despesa total da câmara por ano");
  $("contas-econ-titulo").textContent = `Por tipo de despesa, em ${ult}`;
  // Classificação económica (folhas)
  const folhas = Object.entries(d).filter(([k]) => /^D\d\d$/.test(k)).map(([k, [nome, v]]) => ({ k, nome, v })).filter(x => x.v > 0).sort((a, b) => b.v - a.v);
  desenharContratadoPago(econ, anos);
  listaBarras($("contas-econ"), folhas.map(x => ({ nome: x.nome, v: x.v, valor: `${eurCompacto(x.v)} · ${pct(total ? x.v / total : 0)}`, dica: `<b>${esc(x.nome)}</b> (${ult})<br>${eur.format(x.v)}` })), `Despesa da câmara por tipo em ${ult}`);
}

// Prazo médio de pagamento, dívida e saldo (CFP, dados SISAL/DGAL).
function desenharCFP(cfp) {
  const tem = cfp && Object.keys(cfp.pmp || {}).length;
  $("contas-kpis").hidden = $("contas-kpis-nota").hidden = !tem;
  if (!tem) return;
  const ult = o => { const a = Object.keys(o || {}).filter(k => o[k] != null).sort(); return a.length ? [a.at(-1), o[a.at(-1)], o[a.at(-2)], a.at(-2)] : [null]; };
  const [aP, pmp, pmpAnt, aPA] = ult(cfp.pmp), [aD, div, divAnt, aDA] = ult(cfp.divida), [aS, saldo, saldoAnt, aSA] = ult(cfp.saldo);
  const ant = (v, a, f) => v != null ? `${a}: ${f(v)}` : "";
  const dias = v => `${num(Math.round(v))} dias`, perc = v => `${num(Math.round(v))}%`, mil = v => `${v.toLocaleString("pt-PT", { maximumFractionDigits: 1 })} M€`;
  const kpi = (rot, val, det, alerta) => `<div class="kpi${alerta ? " kpi-alerta" : ""}"><div class="rotulo">${rot}</div><div class="valor">${val}</div><div class="det">${det}</div></div>`;
  $("contas-kpis").innerHTML =
    (aP ? kpi(`Prazo médio de pagamento, ${aP}`, dias(pmp), ant(pmpAnt, aPA, dias) + (pmp > 60 ? " · acima de 60 dias" : ""), pmp > 60) : "") +
    (aD ? kpi(`Rácio da dívida total, ${aD}`, perc(div), ant(divAnt, aDA, perc) + (div > 150 ? " · acima do limite de 150%" : ""), div > 150) : "") +
    (aS ? kpi(`Saldo do ano, ${aS}`, mil(saldo), ant(saldoAnt, aSA, mil), false) : "");
  $("contas-kpis-nota").textContent = "Prazo médio de pagamento a fornecedores no fim do ano: a lei aponta para 30 dias e, no máximo, 60. Rácio da dívida: dívida total em percentagem da média da receita corrente líquida dos três anos anteriores; a lei (Lei 73/2013, art. 52.º) não permite passar de 150%. Saldo: receita menos despesa do ano. Fonte: Conselho de Finanças Públicas, com dados da DGAL (provisórios no ano mais recente).";
}

// Contratado no BASE (sem IVA) vs pago em bens, serviços e investimento (INE/DGAL, com IVA).
function desenharContratadoPago(econ, anos) {
  const porAno = new Map();
  for (const c of atual?.contratos || []) porAno.set(c[DATA].slice(0, 4), (porAno.get(c[DATA].slice(0, 4)) || 0) + c[VALOR]);
  const linhas = anos.map(a => {
    const pago = (econ[a].D12?.[1] || 0) + (econ[a].D21?.[1] || 0);
    const contr = porAno.get(a) || 0;
    return `<tr><td>${a}</td><td class="num">${eurCompacto(contr)}</td><td class="num">${eurCompacto(pago)}</td><td class="num">${pago ? pct(contr / pago) : "—"}</td></tr>`;
  });
  $("tab-contratado-pago").innerHTML = `<thead><tr><th>Ano</th><th class="num">Contratado</th><th class="num">Pago</th><th class="num">Proporção</th></tr></thead><tbody>${linhas.join("")}</tbody>`;
}

// ---------- sinais a investigar ----------
function desenharAlertas(cs) {
  const temEfet = cs.some(c => c[P_EFET] != null);
  const temConc = cs.some(c => c[N_CONC] != null);

  // 1. Derrapagens: preço efetivo mais de 10% (e 5 000 €) acima do contratado.
  const derr = cs.filter(c => c[P_EFET] != null && c[P_EFET] > c[VALOR] * 1.1 && c[P_EFET] - c[VALOR] > 5000)
    .sort((a, b) => (b[P_EFET] - b[VALOR]) - (a[P_EFET] - a[VALOR]));
  // 2. Concorrência com um só concorrente.
  const unico = cs.filter(c => (c[PROC] === "Concurso" || c[PROC] === "Consulta prévia") && c[N_CONC] === 1)
    .sort((a, b) => b[VALOR] - a[VALOR]);
  // 3. Mesmo fornecedor com 3 ou mais ajustes diretos em 12 meses.
  const porForn = new Map();
  for (const c of cs) if (c[PROC] === "Ajuste direto") {
    const k = c[NIF_F] || c[FORN];
    (porForn.get(k) || porForn.set(k, []).get(k)).push(c);
  }
  const repetidos = [];
  for (const [k, lista] of porForn) {
    lista.sort((a, b) => a[DATA].localeCompare(b[DATA]));
    let melhor = 0, j = 0;
    for (let i = 0; i < lista.length; i++) {
      while (Date.parse(lista[i][DATA]) - Date.parse(lista[j][DATA]) > 365 * 864e5) j++;
      melhor = Math.max(melhor, i - j + 1);
    }
    if (melhor >= 3) repetidos.push({ k, nome: lista[0][FORN], n: lista.length, janela: melhor, v: lista.reduce((s, c) => s + c[VALOR], 0), contratos: lista });
  }
  repetidos.sort((a, b) => b.janela - a.janela || b.v - a.v);

  // 4. e 5. Regras do CCP: calculadas sobre todos os contratos (o limite olha para 3 anos), mostradas no período escolhido.
  const noPeriodo = new Set(cs);
  const l113 = [...limite113(atual.contratos)].filter(([c]) => noPeriodo.has(c)).sort((a, b) => b[0][VALOR] - a[0][VALOR]);
  const frac = fracionamento(atual.contratos).filter(f => f.contratos.some(c => noPeriodo.has(c)));

  // 6. Empresas recém-criadas: contrato até 12 meses depois da data estimada de nascimento (pelo NIPC).
  const novas = atual.empresas_novas || {};
  const mesesDesde = c => (Date.parse(c[DATA]) - Date.parse(novas[c[NIF_F]][0])) / (30.44 * 864e5);
  const recem = cs.filter(c => novas[c[NIF_F]] && mesesDesde(c) <= 12).sort((a, b) => b[VALOR] - a[VALOR]);
  const nEmpresas = new Set(recem.map(c => c[NIF_F])).size;

  alertasAtuais = {
    recem: new Set(recem),
    limite113: new Set(l113.map(([c]) => c)),
    fracionamento: new Set(frac.flatMap(f => f.contratos)),
    derrapagem: new Set(derr),
    unico: new Set(unico),
    repetidos: new Set(repetidos.flatMap(r => r.contratos)),
  };
  desenharTopSinais(cs);
  const soma = l => l.reduce((s, c) => s + c[VALOR], 0);
  const item = c => `<li>${esc(c[FORN])}: ${esc(cortar(c[OBJ] || "", 60))} (${new Date(c[DATA]).getFullYear()})</li>`;
  const FORTES = new Set(["limite113", "derrapagem"]); // ligados a limites legais ou dinheiro a mais
  const cartao = (id, titulo, n, desc, lista, ok) => `
    <div class="alerta${FORTES.has(id) ? " forte" : ""}${ok && !n ? " zero" : ""}"><h3>${titulo}</h3>
      ${ok ? `<div class="n">${num(n)}</div><p>${desc}</p>${lista ? `<ul>${lista}</ul>` : ""}
      ${n ? `<p><button type="button" class="ligacao" data-alerta="${id}">Ver estes contratos</button></p>` : ""}`
        : `<p>Sem dados suficientes nos ficheiros do BASE para este período.</p>`}
    </div>`;
  $("alertas").innerHTML =
    cartao("derrapagem", "Custaram mais do que o contratado", derr.length,
      `contratos com preço final efetivo mais de 10% acima do contratado; ${eurCompacto(derr.reduce((s, c) => s + c[P_EFET] - c[VALOR], 0))} a mais no total.`,
      derr.slice(0, 4).map(c => `<li>${esc(c[FORN])}: ${eurCompacto(c[VALOR])} → ${eurCompacto(c[P_EFET])} (${new Date(c[DATA]).getFullYear()})</li>`).join(""), temEfet) +
    cartao("unico", "Concorrência com um só concorrente", unico.length,
      `concursos ou consultas prévias com uma única proposta, no valor de ${eurCompacto(soma(unico))}.`,
      unico.slice(0, 4).map(item).join(""), temConc) +
    cartao("repetidos", "Ajustes diretos repetidos", repetidos.length,
      `fornecedores com 3 ou mais ajustes diretos no espaço de 12 meses.`,
      repetidos.slice(0, 4).map(r => `<li>${esc(r.nome)}: ${r.janela} em 12 meses (${r.n} no período, ${eurCompacto(r.v)})</li>`).join(""), true) +
    cartao("limite113", "Acima do limite de 3 anos (art. 113.º CCP)", l113.length,
      `ajustes diretos ou consultas prévias a fornecedores que já tinham recebido, no ano e nos dois anteriores, contratos que somavam o limite (ajuste direto: 20 000 € em bens e serviços, 30 000 € em obras; consulta prévia: 75 000 € e 150 000 €). No total, ${eurCompacto(l113.reduce((s, [c]) => s + c[VALOR], 0))}. Há exceções legais, por exemplo para fornecedores locais únicos.`,
      l113.slice(0, 4).map(([c, i]) => `<li>${esc(c[FORN])}: ${eurCompacto(c[VALOR])} em ${c[DATA].slice(0, 4)}, quando já tinha ${eurCompacto(i.acumulado)} (limite ${eurCompacto(i.limite)})</li>`).join(""), true) +
    cartao("fracionamento", "Possível fracionamento", frac.length,
      `grupos de 2 ou mais ajustes diretos ao mesmo fornecedor, para o mesmo tipo de bem ou serviço, em menos de 60 dias. Cada um fica abaixo do limite do ajuste direto, mas juntos passam-no.`,
      frac.slice(0, 4).map(f => `<li>${esc(f.nome)}: ${f.contratos.length} contratos, ${eurCompacto(f.soma)} em ${f.contratos[0][DATA].slice(0, 7).split("-").reverse().join("/")} (${esc(cortar(f.cpv || "", 40))})</li>`).join(""), true) +
    cartao("recem", "Empresas acabadas de criar", recem.length,
      `contratos, no valor de ${eurCompacto(soma(recem))}, ganhos por ${num(nEmpresas)} empresa${nEmpresas === 1 ? "" : "s"} no primeiro ano de vida. A idade é estimada pelo número de contribuinte (NIPC), que é atribuído por ordem: pode errar por alguns meses. Uma empresa nova pode ser perfeitamente legítima; vale a pena ver quem são os sócios e como foi escolhida.`,
      recem.slice(0, 4).map(c => `<li>${esc(c[FORN])}: ${eurCompacto(c[VALOR])} em ${c[DATA].slice(0, 7).split("-").reverse().join("/")}, cerca de ${Math.max(0, Math.round(mesesDesde(c)))} ${Math.round(mesesDesde(c)) === 1 ? "mês" : "meses"} depois de nascer</li>`).join(""), "empresas_novas" in atual);
  for (const b of $("alertas").querySelectorAll("[data-alerta]"))
    b.addEventListener("click", () => filtrarExplorador({ alerta: b.dataset.alerta }));
}

// ---------- os contratos mais relevantes ----------
const ROTULOS_SINAL = { derrapagem: "Custou mais", unico: "Um só concorrente", repetidos: "Ajustes repetidos", limite113: "Acima do limite (art. 113.º)", fracionamento: "Possível fracionamento", recem: "Empresa recém-criada" };
const SINAIS_FORTES = new Set(["limite113", "derrapagem"]);
const sinaisDe = c => Object.keys(ROTULOS_SINAL).filter(k => alertasAtuais[k].has(c));
function desenharTopSinais(cs) {
  // Pontuação: sinal forte (limite legal, dinheiro a mais) vale 2, os outros 1. Desempata o valor do contrato.
  const pontos = c => sinaisDe(c).reduce((s, k) => s + (SINAIS_FORTES.has(k) ? 2 : 1), 0);
  const lista = cs.map(c => [c, pontos(c)]).filter(([, p]) => p > 0)
    .sort((a, b) => b[1] - a[1] || b[0][VALOR] - a[0][VALOR]).slice(0, 10).map(([c]) => c);
  $("top-titulo").textContent = lista.length ? "Os 10 contratos mais relevantes a perguntar" : "";
  $("top-nota").textContent = lista.length ? "Ordenados pelo número e pela gravidade dos sinais (limites legais e dinheiro a mais pesam mais) e, a seguir, pelo valor. Toque numa linha para ver o contrato." : "";
  $("tab-top").hidden = !lista.length;
  if (!lista.length) { $("tab-top").innerHTML = ""; return; }
  $("tab-top").innerHTML = `<thead><tr><th>Data</th><th>Fornecedor</th><th>Objeto</th><th>Sinais</th><th class="num">Valor</th></tr></thead><tbody>` +
    lista.map((c, i) => `<tr class="linha" data-i="${i}" tabindex="0" aria-expanded="false" aria-label="${esc(c[FORN])}, ${eur.format(c[VALOR])}. Enter para ver detalhes."><td class="num">${new Date(c[DATA]).toLocaleDateString("pt-PT")}</td><td>${esc(c[FORN])}</td><td>${esc(cortar(c[OBJ] || "—", 90))}</td><td>${sinaisDe(c).map(k => `<span class="etiqueta${SINAIS_FORTES.has(k) ? " forte" : ""}">${ROTULOS_SINAL[k]}</span>`).join(" ")}</td><td class="num">${eur.format(c[VALOR])}</td></tr>`).join("") + `</tbody>`;
  for (const tr of $("tab-top").querySelectorAll("tr.linha")) {
    tr.addEventListener("click", () => alternarDetalhe(tr, lista[+tr.dataset.i]));
    tr.addEventListener("keydown", ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); alternarDetalhe(tr, lista[+tr.dataset.i]); } });
  }
}

// ---------- navegação pela página ----------
const SECCOES_NAV = [
  ["bloco-alertas", "Sinais"], ["bloco-area", "Em que gasta"], ["bloco-forn", "Fornecedores"], ["bloco-mapa", "Comparar"],
  ["bloco-contas", "Contas"], ["bloco-apoios", "Apoios"], ["bloco-pt2030|bloco-prr", "Fundos europeus"], ["bloco-exp", "Contratos"],
];
function desenharNavegacao() {
  if (!atual) return;
  const visivel = id => !$(id).hidden;
  const itens = SECCOES_NAV.map(([ids, nome]) => [ids.split("|").find(visivel), nome]).filter(([id]) => id);
  const nav = $("secoes");
  nav.hidden = !itens.length;
  nav.innerHTML = itens.map(([id, nome]) => `<a href="#${id}">${nome}</a>`).join("");
}
// Abrir a secção recolhida quando se vai lá por uma ligação.
function abrirSeccao(id) {
  const sec = id && document.getElementById(id);
  const d = sec?.querySelector(":scope > details");
  if (d) d.open = true;
}
function prepararNavegacao() {
  $("secoes").addEventListener("click", ev => {
    const a = ev.target.closest("a");
    if (a) abrirSeccao(a.getAttribute("href").slice(1));
  });
  addEventListener("hashchange", () => abrirSeccao(location.hash.slice(1)));
}

// ---------- contrato partilhado e CSV ----------
function abrirContrato(id) {
  if (!atual || !atual.contratos.some(c => c[ID] === id)) return;
  $("sel-ano").value = "todos";
  desenhar();
  filtrarExplorador({ q: String(id) });
  $("tab-exp").querySelector("tr.linha")?.click();
}
function linkContrato(c) {
  const u = new URL(location.href);
  u.search = ""; u.hash = "bloco-exp";
  u.searchParams.set("contrato", c[ID]);
  if (!indice.paginas) u.searchParams.set("c", atual.nif);
  return u.href;
}
let listaExplorador = [];
function descarregarCSV() {
  if (!atual) return;
  const cel = v => {
    if (v == null) return "";
    if (typeof v === "number") return String(v).replace(".", ",");
    const t = String(v).replace(/\r?\n/g, " ");
    return /[;"]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t;
  };
  const linhas = [[...atual.colunas, "sinais"].join(";")];
  for (const c of listaExplorador) linhas.push([...c.map(cel), cel(sinaisDe(c).map(k => ROTULOS_SINAL[k]).join(" | "))].join(";"));
  const blob = new Blob(["\ufeff" + linhas.join("\r\n")], { type: "text/csv;charset=utf-8" });
  const m = indice.municipios.find(x => x.nif === atual.nif);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `contratos-${m?.slug || atual.nif}.csv`;
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function cortar(t, n) {
  if (t.length <= n) return t;
  const c = t.slice(0, n);
  return c.slice(0, Math.max(c.lastIndexOf(" "), n * 0.6)).replace(/[\s,.;:–-]+$/, "") + "…";
}

// ---------- explorador de contratos ----------
let baseExplorador = [];
function prepararExplorador(cs) {
  baseExplorador = cs;
  const procs = PROCS.filter(p => cs.some(c => c[PROC] === p));
  const areas = [...new Set(cs.map(c => c[AREA]).filter(Boolean))].sort((a, b) => a.localeCompare(b, "pt"));
  $("exp-proc").innerHTML = `<option value="">Todos os procedimentos</option>` + procs.map(p => `<option>${p}</option>`).join("");
  $("exp-area").innerHTML = `<option value="">Todas as áreas</option>` + areas.map(a => `<option>${esc(a)}</option>`).join("");
  $("exp-area").hidden = !areas.length;
  $("exp-proc").value = procs.includes(exp.proc) ? exp.proc : (exp.proc = "");
  $("exp-area").value = areas.includes(exp.area) ? exp.area : (exp.area = "");
  $("exp-q").value = exp.q;
  exp.pag = 0;
  desenharExplorador();
}

function filtrarExplorador(f) {
  Object.assign(exp, { q: "", proc: "", area: "", alerta: "", pag: 0 }, f);
  $("exp-q").value = exp.q; $("exp-proc").value = exp.proc; $("exp-area").value = exp.area;
  desenharExplorador();
  $("bloco-exp").scrollIntoView({ behavior: "smooth", block: "start" });
}

function desenharExplorador() {
  const q = exp.q.trim().toLowerCase();
  let l = baseExplorador.filter(c =>
    (!exp.proc || c[PROC] === exp.proc) &&
    (!exp.area || c[AREA] === exp.area) &&
    (!exp.alerta || alertasAtuais[exp.alerta].has(c)) &&
    (!q || `${c[FORN]} ${c[OBJ]} ${c[NIF_F]} ${c[CPV_D] || ""} ${c[ID] || ""}`.toLowerCase().includes(q)));
  l = l.slice().sort(exp.ordem === "valor" ? (a, b) => b[VALOR] - a[VALOR] : (a, b) => b[DATA].localeCompare(a[DATA]));
  listaExplorador = l;
  const paginas = Math.max(1, Math.ceil(l.length / POR_PAGINA));
  exp.pag = Math.min(exp.pag, paginas - 1);
  const nomesAlerta = { derrapagem: "custaram mais do que o contratado", unico: "com um só concorrente", repetidos: "ajustes diretos repetidos", limite113: "acima do limite de 3 anos (art. 113.º)", fracionamento: "possível fracionamento", recem: "empresas acabadas de criar" };
  $("exp-resumo").innerHTML = `${num(l.length)} contratos, ${eur.format(l.reduce((s, c) => s + c[VALOR], 0))}` +
    (exp.alerta ? ` · filtro: <b>${nomesAlerta[exp.alerta]}</b>` : "");
  const pagina = l.slice(exp.pag * POR_PAGINA, (exp.pag + 1) * POR_PAGINA);
  const seta = k => exp.ordem === k ? " ▾" : "";
  $("tab-exp").innerHTML =
    `<thead><tr><th><button class="ligacao" data-ordem="data">Data${seta("data")}</button></th><th>Fornecedor</th><th>Objeto</th><th>Procedimento</th><th class="num"><button class="ligacao" data-ordem="valor">Valor${seta("valor")}</button></th></tr></thead><tbody>` +
    pagina.map((c, i) => `<tr class="linha" data-i="${i}" tabindex="0" aria-expanded="false" aria-label="${esc(c[FORN])}, ${eur.format(c[VALOR])}. Enter para ver detalhes."><td class="num">${new Date(c[DATA]).toLocaleDateString("pt-PT")}</td><td>${esc(c[FORN])}</td><td>${esc(c[OBJ] || "—")}</td><td><span class="etiqueta">${c[PROC]}</span></td><td class="num">${eur.format(c[VALOR])}</td></tr>`).join("") +
    `</tbody>`;
  for (const b of $("tab-exp").querySelectorAll("[data-ordem]"))
    b.addEventListener("click", () => { exp.ordem = b.dataset.ordem; exp.pag = 0; desenharExplorador(); });
  for (const tr of $("tab-exp").querySelectorAll("tr.linha")) {
    tr.addEventListener("click", () => alternarDetalhe(tr, pagina[+tr.dataset.i]));
    tr.addEventListener("keydown", ev => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); alternarDetalhe(tr, pagina[+tr.dataset.i]); } });
  }
  $("exp-pag").innerHTML = paginas > 1
    ? `<button class="botao" id="pag-ant" ${exp.pag === 0 ? "disabled" : ""}>Anterior</button> Página ${exp.pag + 1} de ${paginas} <button class="botao" id="pag-seg" ${exp.pag >= paginas - 1 ? "disabled" : ""}>Seguinte</button>`
    : "";
  $("pag-ant")?.addEventListener("click", () => { exp.pag--; desenharExplorador(); });
  $("pag-seg")?.addEventListener("click", () => { exp.pag++; desenharExplorador(); });
}

function alternarDetalhe(tr, c) {
  if (tr.nextElementSibling?.classList.contains("detalhe")) { tr.nextElementSibling.remove(); tr.setAttribute("aria-expanded", "false"); return; }
  tr.setAttribute("aria-expanded", "true");
  const campos = [
    ["Área", c[AREA] && `${c[AREA]}${c[CPV] ? ` (CPV ${c[CPV]}${c[CPV_D] ? `: ${c[CPV_D]}` : ""})` : ""}`],
    ["Procedimento", c[PROC_ORIG] || c[PROC]],
    ["Tipo de contrato", c[TIPO]],
    ["Preço base", c[P_BASE] != null && eur.format(c[P_BASE])],
    ["Preço contratual", eur.format(c[VALOR])],
    ["Preço efetivo", c[P_EFET] != null && eur.format(c[P_EFET])],
    ["Concorrentes", c[N_CONC] != null && num(c[N_CONC])],
    ["Prazo de execução", c[PRAZO] && (/^\d+$/.test(c[PRAZO]) ? `${c[PRAZO]} dias` : c[PRAZO])],
    ["Local", c[LOCAL]],
    ["Fundamentação", c[FUND]],
    ["Causas de alteração do preço", c[CAUSA_P]],
    ["Base legal", c[BASE_LEGAL]],
    ["Fornecedor", `${c[FORN]}${/^\d{9}$/.test(c[NIF_F]) ? ` (NIF ${c[NIF_F]})` : ""}`],
  ].filter(([, v]) => v);
  const det = document.createElement("tr");
  det.className = "detalhe";
  det.innerHTML = `<td colspan="5"><dl>${campos.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl>` +
    `<p class="detalhe-acoes">` +
    (c[ID] ? `<a href="https://www.base.gov.pt/Base4/pt/detalhe/?type=contratos&id=${encodeURIComponent(c[ID])}" target="_blank" rel="noopener">Ver contrato no Portal BASE</a>` : "") +
    `<button type="button" class="ligacao" data-pedir>Pedir documentos à câmara</button>` +
    (c[ID] ? `<button type="button" class="ligacao" data-ligacao>Copiar ligação para este contrato</button>` : "") + `</p></td>`;
  det.querySelector("[data-pedir]").addEventListener("click", ev => mostrarPedido(ev.currentTarget, c));
  det.querySelector("[data-ligacao]")?.addEventListener("click", ev => copiar(linkContrato(c), ev.currentTarget));
  tr.after(det);
}

function agruparFornecedores(cs) {
  const m = new Map();
  for (const c of cs) {
    const k = c[NIF_F] || c[FORN];
    const e = m.get(k) || { nome: c[FORN], nif: c[NIF_F], v: 0, n: 0, ad: 0 };
    e.v += c[VALOR]; e.n++; if (c[PROC] === "Ajuste direto") e.ad++;
    m.set(k, e);
  }
  return [...m.values()].sort((a, b) => b.v - a.v);
}

function periodoTexto() {
  const sel = $("sel-ano"), v = sel.value;
  if (v === "todos" || v === "u5") return sel.selectedOptions[0].textContent.match(/\((.*)\)/)?.[1].replace("–", " a ") || "";
  return v;
}

// Frase-resumo, três factos e o talão com a conta do concelho.
function desenharHeroi(cs, total, porProc, forn) {
  const ad = porProc["Ajuste direto"], top = forn[0], per = periodoTexto();
  $("heroi-nome").textContent = atual.nome;
  $("heroi-frase").innerHTML = `${/ a /.test(per) ? `De ${per.replace(" a ", " a ")}` : `Em ${per}`}, a câmara assinou <strong>${num(cs.length)} contratos</strong> no valor de <strong>${eurCompacto(total)}</strong>.`;
  const nSinais = new Set([...alertasAtuais.limite113, ...alertasAtuais.fracionamento, ...alertasAtuais.derrapagem, ...alertasAtuais.unico]).size;
  $("heroi-contexto").innerHTML = contextoConcelho(indice.municipios.find(m => m.nif === atual.nif));
  $("heroi-factos").innerHTML = `
    <li><b>${pct(total ? ad.v / total : 0)}</b>do valor foi por ajuste direto, sem concorrência aberta (${num(ad.n)} contratos)</li>
    <li><b>${eurCompacto(top.v)}</b>para ${esc(cortar(top.nome, 40))}, o maior fornecedor (${pct(top.v / total)})</li>
    <li class="sinal"><b>${num(nSinais)}</b><a href="#bloco-alertas">contratos com sinais a investigar</a></li>`;
  // Talão: as maiores áreas, o resto junto, e o total.
  const m = new Map();
  for (const c of cs) { const a = c[AREA] || "Sem classificação"; m.set(a, (m.get(a) || 0) + c[VALOR]); }
  const areas = [...m].sort((a, b) => b[1] - a[1]);
  const linhas = areas.slice(0, 6);
  const resto = areas.slice(6).reduce((s, [, v]) => s + v, 0);
  if (resto > 0) linhas.push([`Outras ${areas.length - 6} áreas`, resto]);
  $("talao-titulo").innerHTML = `Câmara Municipal de ${esc(atual.nome.replace(/\s*\(.*\)$/, ""))}<small>Contratos públicos, ${esc(per)}</small>`;
  $("talao-linhas").innerHTML = linhas.map(([n, v]) => `<li><span class="item">${esc(n)}</span><span class="pontos" aria-hidden="true"></span><span class="v">${eurCompacto(v)}</span></li>`).join("");
  $("talao-total").innerHTML = `<span>Total sem IVA</span><span>${eurCompacto(total)}</span>`;
  $("talao-rodape").textContent = `${num(cs.length)} contratos · Portal BASE`;
}

function desenharAnos() {
  const sel = $("sel-ano").value;
  const m = new Map();
  for (const c of atual.contratos) {
    const a = c[DATA].slice(0, 4);
    const e = m.get(a) || { v: 0, n: 0 };
    e.v += c[VALOR]; e.n++; m.set(a, e);
  }
  const anos = [...m.keys()].sort();
  const ultimos5 = anos.slice(-5);
  const emFoco = a => sel === "todos" || (sel === "u5" ? ultimos5.includes(a) : sel === a);
  const W = Math.max(300, $("graf-anos").clientWidth || 900), H = W < 560 ? 200 : 260, mE = 56, mD = 4, mT = 12, mB = 28;
  const max = Math.max(...anos.map(a => m.get(a).v));
  const passo = passoBonito(max);
  const topo = Math.ceil(max / passo) * passo;
  const x0 = mE, larg = (W - mE - mD) / anos.length, bw = Math.max(6, Math.min(40, larg * 0.6));
  const Y = v => mT + (H - mT - mB) * (1 - v / topo);

  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img", "aria-label": `Valor contratado por ano, de ${anos[0]} a ${anos.at(-1)}. Máximo em ${anos.reduce((a, b) => m.get(b).v > m.get(a).v ? b : a)}.` });
  for (let v = 0; v <= topo + 1e-9; v += passo) {
    s.append(svg("line", { x1: x0, x2: W - mD, y1: Y(v), y2: Y(v), class: v === 0 ? "eixo" : "grelha" }));
    s.append(svg("text", { x: x0 - 8, y: Y(v) + 4, "text-anchor": "end" }, eurCompacto(v)));
  }
  const anoAtual = String(new Date().getFullYear());
  anos.forEach((a, i) => {
    const { v, n } = m.get(a);
    const cx = x0 + larg * i + larg / 2;
    const g = svg("g");
    g.append(svg("rect", { x: x0 + larg * i, y: mT, width: larg, height: H - mT - mB, class: "alvo" }));
    g.append(svg("path", { d: barraV(cx - bw / 2, Y(v), bw, Y(0) - Y(v)), fill: "var(--s1)", opacity: emFoco(a) ? 1 : 0.3 }));
    const cada = larg < 22 ? 3 : larg < 36 ? 2 : 1;
    if ((anos.length - 1 - i) % cada === 0)
      s.append(svg("text", { x: cx, y: H - 8, "text-anchor": "middle", class: sel === a ? "forte" : "" }, cada > 1 ? `’${a.slice(2)}` : a));
    ligarDica(g, `<b>${a}</b>${a === anoAtual ? " (ano em curso)" : ""}<br>${eur.format(v)}<br>${num(n)} contratos`);
    s.append(g);
  });
  $("graf-anos").replaceChildren(s);
}

let ultimoProc = null;
const desenharProcAtual = () => ultimoProc && desenharProc(...ultimoProc);
function desenharProc(total, porProc) {
  ultimoProc = [total, porProc];
  const W = Math.max(300, $("graf-proc").clientWidth || 900), H = 36, gap = 2;
  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, "aria-hidden": "true" });
  let x = 0;
  const visiveis = PROCS.filter(p => porProc[p].v > 0);
  visiveis.forEach((p, i) => {
    const w = (porProc[p].v / total) * W;
    const ww = Math.max(0, w - (i < visiveis.length - 1 ? gap : 0));
    const r = svg("rect", { x, y: 0, width: ww, height: H, rx: 4, fill: COR_PROC[p] });
    ligarDica(r, `<b>${p}</b><br>${eur.format(porProc[p].v)} (${pct(porProc[p].v / total)})<br>${num(porProc[p].n)} contratos`);
    s.append(r);
    x += w;
  });
  const leg = document.createElement("div");
  leg.className = "legenda";
  leg.innerHTML = visiveis.map(p => `<span><i style="background:${COR_PROC[p]}"></i>${p} <b>${pct(porProc[p].v / total)}</b></span>`).join("");
  $("graf-proc").replaceChildren(s, leg);

  $("tab-proc").innerHTML =
    `<thead><tr><th>Procedimento</th><th class="num">Contratos</th><th class="num">Valor</th></tr></thead><tbody>` +
    visiveis.map(p => `<tr><td>${p}</td><td class="num">${num(porProc[p].n)}</td><td class="num">${eur.format(porProc[p].v)}</td></tr>`).join("") +
    `</tbody>`;
}

function desenharFornecedores(lista) {
  listaBarras($("graf-forn"), lista.map(f => ({
    nome: f.nome, v: f.v, valor: eurCompacto(f.v),
    dica: `<b>${esc(f.nome)}</b>${/^\d{9}$/.test(f.nif) ? `<br>NIF ${f.nif}` : ""}<br>${eur.format(f.v)}<br>${num(f.n)} contratos, ${num(f.ad)} por ajuste direto`,
    dicaTexto: `${num(f.n)} contratos, ${num(f.ad)} por ajuste direto.`,
    acao: () => filtrarExplorador({ q: /^\d{9}$/.test(f.nif) ? f.nif : f.nome }),
  })), "Maiores fornecedores por valor");
}

function desenharAjustes(cs) {
  const ad = cs.filter(c => c[PROC] === "Ajuste direto").sort((a, b) => b[VALOR] - a[VALOR]).slice(0, 15);
  if (!ad.length) { $("tab-ad").innerHTML = "<tbody><tr><td>Sem ajustes diretos neste período.</td></tr></tbody>"; return; }
  $("tab-ad").innerHTML =
    `<thead><tr><th>Data</th><th>Fornecedor</th><th>Objeto</th><th class="num">Valor</th></tr></thead><tbody>` +
    ad.map(c => {
      const obj = esc(c[OBJ] || "—");
      const ligado = c[ID] ? `<a href="https://www.base.gov.pt/Base4/pt/detalhe/?type=contratos&id=${encodeURIComponent(c[ID])}" target="_blank" rel="noopener">${obj}</a>` : obj;
      return `<tr><td class="num">${new Date(c[DATA]).toLocaleDateString("pt-PT")}</td><td>${esc(c[FORN])}</td><td>${ligado}</td><td class="num">${eur.format(c[VALOR])}</td></tr>`;
    }).join("") + `</tbody>`;
}

iniciar();

// ---------- pedir documentos à câmara (Lei n.º 26/2016) ----------
function textoPedido(c) {
  const camara = atual.nome.replace(/\s*\(.*\)$/, "");
  const data = new Date(c[DATA]).toLocaleDateString("pt-PT");
  return `Exmo.(a) Senhor(a) Presidente da Câmara Municipal de ${camara},

Ao abrigo do artigo 5.º da Lei n.º 26/2016, de 22 de agosto (regime de acesso aos documentos administrativos), venho pedir acesso, por via eletrónica, aos seguintes documentos relativos ao contrato abaixo identificado:

- Contrato: ${c[OBJ] || "sem descrição"}
- Adjudicatário: ${c[FORN]}${/^\d{9}$/.test(c[NIF_F]) ? ` (NIF ${c[NIF_F]})` : ""}
- Data de celebração: ${data}
- Preço contratual: ${eur.format(c[VALOR])} (sem IVA)
- Procedimento: ${c[PROC_ORIG] || c[PROC]}${c[ID] ? `
- Referência no Portal BASE: ${c[ID]}` : ""}

1. Decisão de contratar e de escolha do procedimento, com a respetiva fundamentação;
2. Convite(s) e propostas recebidas;
3. Relatório(s) de análise das propostas e decisão de adjudicação;
4. Contrato assinado e eventuais adendas ou trabalhos complementares;
5. Faturas, autos de medição ou outros documentos que comprovem a execução e os pagamentos.

Nos termos do artigo 15.º da mesma lei, agradeço resposta no prazo de 10 dias. Se algum documento não existir ou não puder ser facultado, peço que o indiquem e fundamentem.

Com os melhores cumprimentos,
[Nome]
[Contacto]`;
}

function mostrarPedido(botao, c) {
  const td = botao.closest("td");
  const aberto = td.querySelector(".pedido");
  if (aberto) { aberto.remove(); return; }
  const texto = textoPedido(c);
  const caixa = document.createElement("div");
  caixa.className = "pedido";
  const assunto = `Pedido de acesso a documentos administrativos: contrato com ${c[FORN]}`;
  caixa.innerHTML = `<p>Envie este texto para o email geral da câmara (está no site da câmara) ou entregue-o no balcão de atendimento. Substitua o nome e o contacto. Sem resposta em 10 dias úteis, ou com recusa, pode apresentar queixa à <a href="https://www.cada.pt/" target="_blank" rel="noopener">CADA</a> nos 20 dias seguintes.</p>
    <textarea rows="12" aria-label="Texto do pedido">${esc(texto)}</textarea>
    <p class="pedido-acoes"><button type="button" class="botao" data-copiar>Copiar texto</button>
    <a class="botao" href="mailto:?subject=${encodeURIComponent(assunto)}&body=${encodeURIComponent(texto)}">Abrir no email</a></p>`;
  caixa.querySelector("[data-copiar]").addEventListener("click", ev => copiar(caixa.querySelector("textarea").value, ev.currentTarget));
  td.append(caixa);
}

async function copiar(texto, botao) {
  try { await navigator.clipboard.writeText(texto); }
  catch { const t = document.createElement("textarea"); t.value = texto; document.body.append(t); t.select(); document.execCommand("copy"); t.remove(); }
  const antes = botao.textContent;
  botao.textContent = "Copiado";
  setTimeout(() => { botao.textContent = antes; }, 1800);
}

// ---------- partilhar ----------
function fraseResumo() {
  const cs = filtrados(), total = cs.reduce((s, c) => s + c[VALOR], 0);
  const ad = cs.filter(c => c[PROC] === "Ajuste direto").reduce((s, c) => s + c[VALOR], 0);
  const per = periodoTexto();
  return `${/ a /.test(per) ? `De ${per}` : `Em ${per}`}, a Câmara de ${atual.nome.replace(/\s*\(.*\)$/, "")} assinou ${num(cs.length)} contratos no valor de ${eurCompacto(total)}, ${pct(total ? ad / total : 0)} por ajuste direto. Veja a quem paga:`;
}

function prepararPartilha() {
  const menu = $("partilhar-menu"), botao = $("botao-partilhar");
  botao.setAttribute("aria-expanded", "false");
  botao.setAttribute("aria-controls", "partilhar-menu");
  const fechar = () => { menu.hidden = true; botao.setAttribute("aria-expanded", "false"); };
  botao.addEventListener("click", async () => {
    const ligacao = location.href, texto = fraseResumo();
    // No telemóvel, a folha de partilha do sistema; no computador, o menu.
    if (navigator.share && matchMedia("(pointer: coarse)").matches) {
      try { await navigator.share({ title: document.title, text: texto, url: ligacao }); } catch { /* cancelado */ }
      return;
    }
    const t = encodeURIComponent(texto), u = encodeURIComponent(ligacao);
    $("p-whatsapp").href = `https://wa.me/?text=${t}%20${u}`;
    $("p-facebook").href = `https://www.facebook.com/sharer/sharer.php?u=${u}`;
    $("p-x").href = `https://x.com/intent/post?text=${t}&url=${u}`;
    $("p-email").href = `mailto:?subject=${encodeURIComponent(document.title)}&body=${t}%0A%0A${u}`;
    menu.hidden = !menu.hidden;
    botao.setAttribute("aria-expanded", String(!menu.hidden));
  });
  $("p-copiar").addEventListener("click", ev => copiar(location.href, ev.currentTarget));
  for (const a of menu.querySelectorAll("a")) a.addEventListener("click", fechar);
  document.addEventListener("keydown", ev => { if (ev.key === "Escape" && !menu.hidden) { fechar(); botao.focus(); } });
  document.addEventListener("click", ev => { if (!$("partilhar").contains(ev.target)) fechar(); });
}
