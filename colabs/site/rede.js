"use strict";
const $app = document.getElementById("app");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const eur = (v) => v >= 1e6 ? (v / 1e6).toFixed(v >= 1e7 ? 0 : 1).replace(".", ",") + " M€" : v >= 1e3 ? Math.round(v / 1e3) + " mil €" : Math.round(v) + " €";
const TIPOS = { HES: "Ensino superior", REC: "Investigação", PRC: "Empresa", PUB: "Entidade pública", OTH: "Outra", "": "Sem classificação" };
const COR = { CTI: "#2a5d9f", CoLAB: "#7aa000", HES: "#b8590b", REC: "#8a4fb0", PRC: "#0f8f7a", PUB: "#c2417a", OTH: "#8a8a8a", "": "#a9a9a9" };
let D, F = { progs: new Set(["Horizonte Europa", "Horizonte 2020", "PRR"]), tipos: new Set(Object.keys(TIPOS)), de: 0, ate: 9999, soPT: true, nucleo: "", min: 1 };
let aba = "entidade", R = null;

function nucleoOk(o) { return o[5].length && (!F.nucleo || o[5].includes(F.nucleo)); }

// Calcula, para os filtros atuais, as ligações entre o núcleo (CTIs/CoLABs) e as outras organizações.
function calcular() {
  const porProj = new Map();
  for (const l of D.participacoes) (porProj.get(l[0]) || porProj.set(l[0], []).get(l[0])).push(l);
  const nos = new Map(), arestas = new Map(), parcProjetos = new Map();
  const no = (i) => nos.get(i) || nos.set(i, { i, o: D.organizacoes[i], projs: new Set(), ec: 0, vizinhos: new Set(), progs: new Set() }).get(i);
  for (const [pi, membros] of porProj) {
    const p = D.projetos[pi], ano = +p[3] || 0;
    if (!F.progs.has(p[0]) || (ano && (ano < F.de || ano > F.ate))) continue;
    const nuc = membros.filter((m) => nucleoOk(D.organizacoes[m[1]]));
    if (!nuc.length) continue;
    const ficam = membros.filter((m) => {
      const o = D.organizacoes[m[1]];
      if (o[5].length) return nucleoOk(o);
      return (!F.soPT || o[1] === "PT") && F.tipos.has(o[2]);
    });
    for (const c of nuc) for (const m of ficam) {
      if (c[1] === m[1]) continue;
      const k = c[1] < m[1] ? `${c[1]}|${m[1]}` : `${m[1]}|${c[1]}`;
      const a = arestas.get(k) || arestas.set(k, { a: Math.min(c[1], m[1]), b: Math.max(c[1], m[1]), projs: new Set() }).get(k);
      a.projs.add(pi);
    }
    for (const m of ficam) { const n = no(m[1]); n.projs.add(pi); n.ec += m[2]; n.progs.add(p[0]); }
  }
  const lig = [];
  for (const a of arestas.values()) {
    const A = D.organizacoes[a.a], B = D.organizacoes[a.b];
    if (!A[5].length || !B[5].length) { if (a.projs.size < F.min) continue; }
    lig.push({ ...a, w: a.projs.size });
    no(a.a).vizinhos.add(a.b); no(a.b).vizinhos.add(a.a);
  }
  const vivos = new Set(lig.flatMap((l) => [l.a, l.b]));
  return { nos: [...nos.values()].filter((n) => vivos.has(n.i)), lig };
}

function tabelaParceiros(r) {
  const ps = r.nos.filter((n) => !n.o[5].length).sort((a, b) => b.vizinhos.size - a.vizinhos.size || b.projs.size - a.projs.size);
  return `<div class="tabela-wrap"><table><thead><tr><th>Parceiro</th><th>País</th><th>Tipo</th><th>CTIs/CoLABs</th><th>Projetos</th><th>Contribuição</th></tr></thead><tbody>` +
    ps.slice(0, 200).map((n) => `<tr><td>${esc(n.o[0])}</td><td>${esc(n.o[1])}</td><td>${esc(TIPOS[n.o[2]] || "")}</td><td class="n">${n.vizinhos.size}</td><td class="n">${n.projs.size}</td><td class="n">${eur(n.ec)}</td></tr>`).join("") +
    `</tbody></table></div>${ps.length > 200 ? `<small>Mostram-se os 200 primeiros de ${ps.length}.</small>` : ""}`;
}

function tabelaPontes(r) {
  const nome = (i) => D.organizacoes[i][0];
  const ps = r.nos.filter((n) => !n.o[5].length && n.vizinhos.size >= 2).sort((a, b) => b.vizinhos.size - a.vizinhos.size || b.projs.size - a.projs.size);
  return `<p class="resumo">Parceiros que ligam dois ou mais CTIs/CoLABs: onde há mais probabilidade de circular conhecimento entre eles.</p><div class="tabela-wrap"><table><thead><tr><th>Parceiro</th><th>Tipo</th><th>Liga</th><th>Projetos</th></tr></thead><tbody>` +
    ps.slice(0, 150).map((n) => `<tr><td>${esc(n.o[0])} <small>${esc(n.o[1])}</small></td><td>${esc(TIPOS[n.o[2]] || "")}</td><td>${[...n.vizinhos].map((i) => `<span class="tag">${esc(nome(i))}</span>`).join("")}</td><td class="n">${n.projs.size}</td></tr>`).join("") +
    `</tbody></table></div>${ps.length ? "" : '<p class="vazio">Nenhum com os filtros atuais.</p>'}`;
}

function tabelaNucleo(r) {
  const nuc = r.nos.filter((n) => n.o[5].length);
  const parc = new Map(nuc.map((n) => [n.i, new Set()]));
  for (const l of r.lig) {
    const A = D.organizacoes[l.a], B = D.organizacoes[l.b];
    if (A[5].length && !B[5].length) parc.get(l.a)?.add(l.b);
    if (B[5].length && !A[5].length) parc.get(l.b)?.add(l.a);
  }
  const pares = r.lig.filter((l) => D.organizacoes[l.a][5].length && D.organizacoes[l.b][5].length).map((l) => {
    const sa = parc.get(l.a) || new Set(), sb = parc.get(l.b) || new Set();
    return { ...l, comuns: [...sa].filter((x) => sb.has(x)).length };
  }).sort((a, b) => b.w - a.w || b.comuns - a.comuns);
  const grau = nuc.map((n) => ({ n, p: (parc.get(n.i) || new Set()).size })).sort((a, b) => b.p - a.p).slice(0, 12);
  return `<div class="cols"><section class="painel"><h2>Quem tem mais parceiros</h2><ul class="lista">${grau.map((g) => `<li><span>${esc(g.n.o[0])}</span><b>${g.p}</b></li>`).join("")}</ul></section>
  <section class="painel"><h2>Ligações diretas entre CTIs e CoLABs</h2><p class="resumo">Projetos em que estiveram juntos e parceiros que partilham.</p>
  <div class="tabela-wrap"><table><thead><tr><th>Entidade</th><th>Entidade</th><th>Projetos juntos</th><th>Parceiros comuns</th></tr></thead><tbody>${pares.slice(0, 40).map((p) => `<tr><td>${esc(D.organizacoes[p.a][0])}</td><td>${esc(D.organizacoes[p.b][0])}</td><td class="n">${p.w}</td><td class="n">${p.comuns}</td></tr>`).join("")}</tbody></table></div>${pares.length ? "" : '<p class="vazio">Nenhuma com os filtros atuais.</p>'}</section></div>`;
}

let ent = null;
const ABREV = [[/UNIVERSIDADE/gi, "Univ."], [/INSTITUTO/gi, "Inst."], [/POLIT[ÉE]CNICO/gi, "Politéc."], [/ASSOCIA[ÇC][ÃA]O/gi, "Assoc."], [/CENTRO/gi, "Centro"], [/ - .*$/, ""]];
const curto = (t, n) => { t = String(t || ""); if (t.length > n) for (const [re, x] of ABREV) t = t.replace(re, x); return t.length > n ? t.slice(0, n - 1).trimEnd() + "…" : t; };

// Visão geral: quantos parceiros tem cada CTI/CoLAB (barras), com toque para abrir a entidade.
function visaoGeral(r) {
  const nuc = r.nos.filter((n) => n.o[5].length), parcPor = new Map(nuc.map((n) => [n.i, new Set()]));
  for (const l of r.lig) {
    const A = D.organizacoes[l.a], B = D.organizacoes[l.b];
    if (A[5].length && !B[5].length) parcPor.get(l.a)?.add(l.b);
    if (B[5].length && !A[5].length) parcPor.get(l.b)?.add(l.a);
  }
  const lin = nuc.map((n) => ({ n, p: parcPor.get(n.i).size })).filter((x) => x.p).sort((a, b) => b.p - a.p), max = lin[0]?.p || 1;
  return `<p class="resumo">Número de parceiros diferentes de cada entidade, com os filtros atuais. Toca numa barra para ver os parceiros dessa entidade.</p>
    <ul class="barras">${lin.map((x) => `<li><button data-ent="${x.n.i}"><span class="nome">${esc(x.n.o[0])}<small>${x.n.o[5].join(" e ")}</small></span><span class="barra"><i style="width:${Math.max(3, x.p / max * 100)}%;background:${COR[x.n.o[5][0]]}"></i></span><b>${x.p}</b></button></li>`).join("")}</ul>
    ${lin.length ? "" : '<p class="vazio">Nada com os filtros atuais.</p>'}`;
}

// Uma entidade e os seus parceiros: esquema radial dos 10 principais e lista completa.
function vistaEntidade(r) {
  const nuc = r.nos.filter((n) => n.o[5].length);
  const nos = new Map(r.nos.map((n) => [n.i, n]));
  const comN = nuc.map((n) => ({ n, p: [...n.vizinhos].filter((i) => !D.organizacoes[i][5].length).length })).sort((a, b) => b.p - a.p);
  if (ent == null || !nos.has(ent)) ent = comN[0]?.n.i ?? null;
  if (ent == null) return '<p class="vazio">Nada com os filtros atuais.</p>';
  const E = nos.get(ent), ligs = r.lig.filter((l) => l.a === ent || l.b === ent).map((l) => ({ ...l, o: l.a === ent ? l.b : l.a }));
  const parc = ligs.filter((l) => !D.organizacoes[l.o][5].length).sort((a, b) => b.w - a.w || nos.get(b.o).vizinhos.size - nos.get(a.o).vizinhos.size);
  const irmaos = ligs.filter((l) => D.organizacoes[l.o][5].length).sort((a, b) => b.w - a.w);
  const top = parc.slice(0, 10), max = parc[0]?.w || 1, W = 400, H = 380, cx = W / 2, cy = H / 2, R0 = 92, RY = 135;
  const pos = top.map((l, k) => { const a = -Math.PI / 2 + (k / top.length) * 2 * Math.PI; return { l, x: cx + Math.cos(a) * R0, y: cy + Math.sin(a) * RY, a }; });
  const svg = `<svg viewBox="0 0 ${W} ${H}" class="radial" role="img" aria-label="Principais parceiros de ${esc(E.o[0])}">
    ${pos.map((q) => `<line x1="${cx}" y1="${cy}" x2="${q.x}" y2="${q.y}" stroke="#8888" stroke-width="${1 + q.l.w / max * 3}"/>`).join("")}
    ${pos.map((q) => { const o = D.organizacoes[q.l.o], rr = 8 + q.l.w / max * 10, dir = Math.cos(q.a), meio = Math.abs(dir) < 0.3, ancora = meio ? "middle" : dir > 0 ? "start" : "end", dx = meio ? 0 : (dir > 0 ? 1 : -1) * (rr + 5), dy = meio ? (Math.sin(q.a) > 0 ? rr + 13 : -rr - 5) : 4;
      return `<circle cx="${q.x}" cy="${q.y}" r="${rr}" fill="${COR[o[2]]}"/><text x="${q.x}" y="${q.y + 4}" text-anchor="middle" class="num">${q.l.w}</text><text x="${q.x + dx}" y="${q.y + dy}" text-anchor="${ancora}" class="rot">${esc(curto(o[0], meio ? 24 : 13))}</text>`; }).join("")}
    <circle cx="${cx}" cy="${cy}" r="30" fill="${COR[E.o[5][0]]}"/><text x="${cx}" y="${cy - 2}" text-anchor="middle" class="centro">${esc(curto(E.o[0], 14))}</text><text x="${cx}" y="${cy + 11}" text-anchor="middle" class="centro peq">${E.o[5].join(" e ")}</text></svg>`;
  const proj = (l) => [...l.projs].map((i) => D.projetos[i]).sort((a, b) => (+b[3] || 0) - (+a[3] || 0)).slice(0, 6);
  const linha = (l) => { const n = nos.get(l.o), o = n.o, outros = [...n.vizinhos].filter((i) => i !== ent && D.organizacoes[i][5].length);
    return `<details class="parc"><summary><span class="cab"><span class="nome">${esc(o[0])}</span><span class="meta">${esc(o[1])}${o[2] ? " · " + esc(TIPOS[o[2]]) : ""}</span></span><span class="barra"><i style="width:${Math.max(4, l.w / max * 100)}%;background:${COR[o[2]]}"></i></span><b>${l.w}</b></summary>
      <div class="corpo"><p><b>${l.w}</b> ${l.w === 1 ? "projeto" : "projetos"} em comum com ${esc(curto(E.o[0], 40))}:</p><ul>${proj(l).map((p) => `<li>${esc(p[0])} ${esc(p[3])}: ${esc(curto(p[1] || p[2], 90))}</li>`).join("")}</ul>
      ${outros.length ? `<p>Também liga a: ${outros.slice(0, 8).map((i) => `<button class="tag" data-ent="${i}">${esc(curto(D.organizacoes[i][0], 30))}</button>`).join("")}</p>` : '<p class="suave">Só liga a esta entidade.</p>'}</div></details>`; };
  return `<label class="escolha">Entidade <select id="entsel">${comN.map((x) => `<option value="${x.n.i}" ${x.n.i === ent ? "selected" : ""}>${esc(curto(x.n.o[0], 60))} (${x.p} parceiros)</option>`).join("")}</select></label>
    ${E.o[4] ? `<p class="resumo"><a href="./?e=${encodeURIComponent(E.o[4])}">Ver contratos e financiamento desta entidade</a></p>` : ""}
    <p class="resumo"><b>${parc.length}</b> parceiros diferentes, em <b>${E.projs.size}</b> projetos. O desenho mostra os 10 com mais projetos em comum: o número é o de projetos e o círculo maior quer dizer mais projetos.</p>
    ${svg}
    <h3>Todos os parceiros</h3><p class="resumo">Toca num parceiro para ver os projetos em comum e as outras entidades a que também está ligado.</p>
    <div class="lista-parc">${parc.slice(0, 80).map(linha).join("")}</div>${parc.length > 80 ? `<small>Mostram-se os 80 primeiros de ${parc.length}.</small>` : ""}
    ${irmaos.length ? `<h3>Outros CTIs e CoLABs nos mesmos projetos</h3><div>${irmaos.map((l) => `<button class="tag" data-ent="${l.o}">${esc(curto(D.organizacoes[l.o][0], 34))} · ${l.w}</button>`).join("")}</div>` : ""}`;
}

function ligarEntidades() {
  const sel = document.getElementById("entsel");
  if (sel) sel.addEventListener("change", () => { ent = +sel.value; desenhar(); });
  document.querySelectorAll("[data-ent]").forEach((b) => b.addEventListener("click", () => { ent = +b.dataset.ent; aba = "entidade"; marcarAba(); desenhar(); window.scrollTo({ top: document.querySelector(".abas").offsetTop - 10 }); }));
}
function marcarAba() { document.querySelectorAll(".abas button").forEach((x) => x.setAttribute("aria-selected", x.dataset.a === aba)); }

function desenhar() {
  R = calcular();
  const nuc = R.nos.filter((n) => n.o[5].length).length, parc = R.nos.length - nuc;
  document.getElementById("resumo").textContent = `${nuc} CTIs/CoLABs, ${parc} parceiros, ${R.lig.length} ligações.`;
  const c = document.getElementById("vista");
  c.innerHTML = aba === "entidade" ? vistaEntidade(R) : aba === "geral" ? visaoGeral(R) : aba === "parceiros" ? tabelaParceiros(R) : aba === "pontes" ? tabelaPontes(R) : tabelaNucleo(R);
  ligarEntidades();
}

async function inicio() {
  D = await (await fetch("data/rede.json")).json();
  document.getElementById("atualizado").textContent = D.atualizado;
  const anos = D.projetos.map((p) => +p[3]).filter(Boolean), min = Math.min(...anos), max = Math.max(...anos);
  F.de = min; F.ate = max;
  // Ligação vinda da página de uma entidade: ?e=<slug> abre a vista "Por entidade" nessa entidade.
  const pedida = new URLSearchParams(location.search).get("e");
  if (pedida) { const i = D.organizacoes.findIndex((o) => o[4] === pedida); if (i >= 0) { ent = i; aba = "entidade"; } }
  const progs = [...new Set(D.projetos.map((p) => p[0]))];
  $app.innerHTML = `<h1>Com quem trabalham os CTIs e os CoLABs?</h1>
    <p class="lead">Rede de organizações que estiveram nos mesmos projetos europeus (Horizonte) e do PRR. Filtra por programa, tipo de parceiro e período.</p>
    <details class="filtros"><summary>Filtros (programa, tipo de parceiro, período)</summary><div class="painel-filtros">
      <fieldset><legend>Programa</legend>${progs.map((p) => `<label><input type="checkbox" data-f="prog" value="${esc(p)}" checked>${esc(p)}</label>`).join("")}</fieldset>
      <fieldset><legend>Tipo de parceiro</legend>${Object.entries(TIPOS).map(([k, v]) => `<label><input type="checkbox" data-f="tipo" value="${k}" checked>${v}</label>`).join("")}</fieldset>
      <fieldset><legend>Período (início do projeto)</legend><label>De <select id="de">${Array.from({ length: max - min + 1 }, (_, i) => `<option>${min + i}</option>`).join("")}</select></label>
        <label>até <select id="ate">${Array.from({ length: max - min + 1 }, (_, i) => `<option ${min + i === max ? "selected" : ""}>${min + i}</option>`).join("")}</select></label></fieldset>
      <fieldset><legend>Âmbito</legend><label><input type="checkbox" id="pt" checked>Só parceiros portugueses</label>
        <label>Núcleo <select id="nuc"><option value="">CTIs e CoLABs</option><option>CTI</option><option>CoLAB</option></select></label>
        <label>Projetos em comum ≥ <select id="min"><option>1</option><option>2</option><option>3</option><option>5</option></select></label></fieldset>
    </div></details>
    <div class="abas" role="tablist">${[["entidade", "Por entidade"], ["geral", "Visão geral"], ["pontes", "Pontes"], ["parceiros", "Parceiros"], ["nucleo", "Entre CTIs e CoLABs"]].map(([k, t]) => `<button role="tab" data-a="${k}" aria-selected="${k === aba}">${t}</button>`).join("")}</div>
    <p class="resumo" id="resumo"></p><div id="vista"></div>`;
  const reagir = () => desenhar();
  document.querySelectorAll('[data-f="prog"]').forEach((c) => c.addEventListener("change", () => { c.checked ? F.progs.add(c.value) : F.progs.delete(c.value); reagir(); }));
  document.querySelectorAll('[data-f="tipo"]').forEach((c) => c.addEventListener("change", () => { c.checked ? F.tipos.add(c.value) : F.tipos.delete(c.value); reagir(); }));
  document.getElementById("de").addEventListener("change", (e) => { F.de = +e.target.value; reagir(); });
  document.getElementById("ate").addEventListener("change", (e) => { F.ate = +e.target.value; reagir(); });
  document.getElementById("pt").addEventListener("change", (e) => { F.soPT = e.target.checked; reagir(); });
  document.getElementById("nuc").addEventListener("change", (e) => { F.nucleo = e.target.value; reagir(); });
  document.getElementById("min").addEventListener("change", (e) => { F.min = +e.target.value; reagir(); });
  document.querySelectorAll(".abas button").forEach((b) => b.addEventListener("click", () => {
    aba = b.dataset.a; marcarAba(); desenhar();
  }));
  desenhar();
}
inicio().catch((e) => { $app.innerHTML = `<p>Não foi possível carregar a rede (${esc(e.message)}). Os dados da rede aparecem depois da próxima recolha.</p>`; });
