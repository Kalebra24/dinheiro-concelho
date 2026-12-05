"use strict";

// Índices das colunas em cada contrato (ver pipeline/base_contratos.py)
const DATA = 0, VALOR = 1, PROC = 2, NIF_F = 3, FORN = 4, OBJ = 5, ID = 6;
const PROCS = ["Ajuste direto", "Consulta prévia", "Concurso", "Outros"];
const COR_PROC = { "Ajuste direto": "var(--s1)", "Consulta prévia": "var(--s2)", "Concurso": "var(--s3)", "Outros": "var(--outros)" };
const LINK_DOAR = ""; // ex.: "https://ko-fi.com/<conta>"

const eur = new Intl.NumberFormat("pt-PT", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });
const eurCompacto = v => {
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
function ligarDica(el, html) {
  el.addEventListener("mousemove", ev => mostrarDica(ev, html));
  el.addEventListener("mouseleave", esconderDica);
  el.setAttribute("tabindex", "0");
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
async function iniciar() {
  if (LINK_DOAR) $("link-doar").href = LINK_DOAR;
  else $("link-doar").closest("p").hidden = true;

  let indice;
  try {
    indice = await (await fetch("data/index.json", { cache: "no-cache" })).json();
  } catch {
    $("estado").textContent = "Ainda não há dados gerados. Corra o script em pipeline/ para criar a pasta site/data.";
    return;
  }
  const sel = $("sel-concelho");
  sel.innerHTML = indice.municipios.map(m => `<option value="${m.nif}">${esc(m.nome)}</option>`).join("");
  const pedido = new URLSearchParams(location.search).get("c");
  if (pedido && indice.municipios.some(m => m.nif === pedido)) sel.value = pedido;
  sel.addEventListener("change", () => carregarConcelho(sel.value));
  $("sel-ano").addEventListener("change", desenhar);
  await carregarConcelho(sel.value);
}

async function carregarConcelho(nif) {
  $("estado").hidden = false;
  $("estado").textContent = "A carregar dados…";
  atual = await (await fetch(`data/${nif}.json`, { cache: "no-cache" })).json();
  history.replaceState(null, "", `?c=${nif}`);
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
  for (const id of ["kpis", "bloco-anos", "bloco-proc", "bloco-forn", "bloco-ad"]) $(id).hidden = !cs.length;
  if (!cs.length) return;

  const total = cs.reduce((s, c) => s + c[VALOR], 0);
  const porProc = Object.fromEntries(PROCS.map(p => [p, { v: 0, n: 0 }]));
  for (const c of cs) { porProc[c[PROC]].v += c[VALOR]; porProc[c[PROC]].n++; }
  const forn = agruparFornecedores(cs);

  desenharKpis(cs, total, porProc, forn);
  desenharAnos();
  desenharProc(total, porProc);
  desenharFornecedores(forn.slice(0, 10));
  desenharAjustes(cs);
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

function desenharKpis(cs, total, porProc, forn) {
  const ad = porProc["Ajuste direto"];
  const top = forn[0];
  $("kpis").innerHTML = `
    <div class="kpi"><div class="rotulo">Valor contratado</div><div class="valor">${eurCompacto(total)}</div><div class="det">${eur.format(total)}</div></div>
    <div class="kpi"><div class="rotulo">Contratos</div><div class="valor">${num(cs.length)}</div><div class="det">valor médio ${eurCompacto(total / cs.length)}</div></div>
    <div class="kpi"><div class="rotulo">Por ajuste direto</div><div class="valor">${pct(total ? ad.v / total : 0)}</div><div class="det">do valor, em ${num(ad.n)} contratos (${pct(ad.n / cs.length)})</div></div>
    <div class="kpi"><div class="rotulo">Maior fornecedor</div><div class="valor" style="font-size:1.05rem;line-height:1.3">${esc(top.nome)}</div><div class="det">${eurCompacto(top.v)}, ${pct(top.v / total)} do total</div></div>`;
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
  const W = 900, H = 260, mE = 64, mD = 8, mT = 12, mB = 28;
  const max = Math.max(...anos.map(a => m.get(a).v));
  const passo = passoBonito(max);
  const topo = Math.ceil(max / passo) * passo;
  const x0 = mE, larg = (W - mE - mD) / anos.length, bw = Math.max(6, Math.min(40, larg * 0.6));
  const Y = v => mT + (H - mT - mB) * (1 - v / topo);

  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Valor contratado por ano" });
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
    if (anos.length <= 16 || (anos.length - 1 - i) % 2 === 0)
      s.append(svg("text", { x: cx, y: H - 8, "text-anchor": "middle", class: sel === a ? "forte" : "" }, a));
    ligarDica(g, `<b>${a}</b>${a === anoAtual ? " (ano em curso)" : ""}<br>${eur.format(v)}<br>${num(n)} contratos`);
    s.append(g);
  });
  $("graf-anos").replaceChildren(s);
}

function desenharProc(total, porProc) {
  const W = 900, H = 36, gap = 2;
  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Valor por tipo de procedimento" });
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
  const W = 900, linha = 30, mE = 300, mD = 120;
  const H = lista.length * linha + 4;
  const max = lista[0]?.v || 1;
  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Maiores fornecedores por valor" });
  lista.forEach((f, i) => {
    const y = i * linha + 4, bh = 16;
    const w = Math.max(2, ((W - mE - mD) * f.v) / max);
    const nome = f.nome.length > 42 ? f.nome.slice(0, 40) + "…" : f.nome;
    const g = svg("g");
    g.append(svg("rect", { x: 0, y: y - 4, width: W, height: linha, class: "alvo" }));
    g.append(svg("text", { x: mE - 10, y: y + 12, "text-anchor": "end", class: "forte" }, nome));
    g.append(svg("path", { d: barraH(mE, y, w, bh), fill: "var(--s1)" }));
    g.append(svg("text", { x: mE + w + 8, y: y + 12 }, eurCompacto(f.v)));
    ligarDica(g, `<b>${esc(f.nome)}</b>${/^\d{9}$/.test(f.nif) ? `<br>NIF ${f.nif}` : ""}<br>${eur.format(f.v)}<br>${num(f.n)} contratos, ${num(f.ad)} por ajuste direto`);
    s.append(g);
  });
  $("graf-forn").replaceChildren(s);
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
