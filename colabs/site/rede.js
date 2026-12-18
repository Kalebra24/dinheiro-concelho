"use strict";
const $app = document.getElementById("app");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const eur = (v) => v >= 1e6 ? (v / 1e6).toFixed(v >= 1e7 ? 0 : 1).replace(".", ",") + " M€" : v >= 1e3 ? Math.round(v / 1e3) + " mil €" : Math.round(v) + " €";
const TIPOS = { HES: "Ensino superior", REC: "Investigação", PRC: "Empresa", PUB: "Entidade pública", OTH: "Outra", "": "Sem classificação" };
const COR = { CTI: "#2a5d9f", CoLAB: "#7aa000", HES: "#b8590b", REC: "#8a4fb0", PRC: "#0f8f7a", PUB: "#c2417a", OTH: "#8a8a8a", "": "#a9a9a9" };
let D, F = { progs: new Set(["Horizonte Europa", "Horizonte 2020", "PRR"]), tipos: new Set(Object.keys(TIPOS)), de: 0, ate: 9999, soPT: true, nucleo: "", min: 1 };
let aba = "rede", sel = null, R = null, anim = 0;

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

// ---------- grafo ----------
function grafo(r) {
  cancelAnimationFrame(anim);
  const cv = document.getElementById("grafo"), ctx = cv.getContext("2d"), dpr = window.devicePixelRatio || 1;
  const W = cv.clientWidth, H = cv.clientHeight; cv.width = W * dpr; cv.height = H * dpr; ctx.scale(dpr, dpr);
  // Limita a 250 parceiros (os que ligam mais entidades) para o desenho se manter legível.
  const nuc = r.nos.filter((n) => n.o[5].length);
  const parc = r.nos.filter((n) => !n.o[5].length).sort((a, b) => b.vizinhos.size - a.vizinhos.size || b.projs.size - a.projs.size).slice(0, 250);
  const nodes = [...nuc, ...parc], mapa = new Map(nodes.map((n, k) => [n.i, k]));
  nodes.forEach((n, k) => {
    const ang = (k / nodes.length) * 6.283, raio = n.o[5].length ? 0.18 : 0.38;
    n.x = W / 2 + Math.cos(ang) * W * raio * (0.8 + Math.random() * 0.4); n.y = H / 2 + Math.sin(ang) * H * raio * (0.8 + Math.random() * 0.4);
    n.vx = n.vy = 0; n.r = n.o[5].length ? 6 + Math.sqrt(n.vizinhos.size) * 1.1 : 3 + Math.sqrt(n.vizinhos.size) * 2.2;
  });
  const es = r.lig.filter((l) => mapa.has(l.a) && mapa.has(l.b)).map((l) => ({ a: nodes[mapa.get(l.a)], b: nodes[mapa.get(l.b)], w: l.w }));
  let passo = 0;
  const cor = (n) => n.o[5].length ? COR[n.o[5][0]] : COR[n.o[2]];
  function fisica() {
    const k = Math.sqrt((W * H) / Math.max(nodes.length, 1)) * 1.5, t = Math.max(0.02, 1 - passo / 260);
    for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i], b = nodes[j]; let dx = a.x - b.x, dy = a.y - b.y, d2 = dx * dx + dy * dy + 0.01;
      const nn = a.o[5].length && b.o[5].length; if (!nn && d2 > k * k * 9) continue;
      const f = ((k * k) / d2) * (nn ? 14 : 1); const d = Math.sqrt(d2); dx /= d; dy /= d;
      a.vx += dx * f * 0.1; a.vy += dy * f * 0.1; b.vx -= dx * f * 0.1; b.vy -= dy * f * 0.1;
    }
    for (const e of es) {
      const dx = e.b.x - e.a.x, dy = e.b.y - e.a.y, d = Math.sqrt(dx * dx + dy * dy) + 0.01, f = (d - k * 0.5) * 0.01 * Math.min(3, 1 + e.w * 0.2);
      e.a.vx += dx / d * f; e.a.vy += dy / d * f; e.b.vx -= dx / d * f; e.b.vy -= dy / d * f;
    }
    for (const n of nodes) {
      n.vx += (W / 2 - n.x) * 0.0012; n.vy += (H / 2 - n.y) * 0.0012;
      n.x = Math.min(W - 10, Math.max(10, n.x + Math.max(-12, Math.min(12, n.vx)) * t)); n.y = Math.min(H - 10, Math.max(10, n.y + Math.max(-12, Math.min(12, n.vy)) * t));
      n.vx *= 0.6; n.vy *= 0.6;
    }
    passo++;
  }
  function desenhar() {
    ctx.clearRect(0, 0, W, H);
    const ativo = sel != null ? nodes.find((n) => n.i === sel) : null, viz = ativo ? ativo.vizinhos : null;
    for (const e of es) {
      const dest = ativo && (e.a === ativo || e.b === ativo);
      ctx.strokeStyle = dest ? "#d97a1a" : ativo ? "#8884" : "#8886"; ctx.lineWidth = dest ? 1.6 : Math.min(3, 0.5 + e.w * 0.25);
      ctx.globalAlpha = ativo && !dest ? 0.25 : 0.7; ctx.beginPath(); ctx.moveTo(e.a.x, e.a.y); ctx.lineTo(e.b.x, e.b.y); ctx.stroke();
    }
    ctx.globalAlpha = 1;
    for (const n of nodes) {
      const apagado = ativo && n !== ativo && !viz.has(n.i);
      ctx.globalAlpha = apagado ? 0.2 : 1; ctx.fillStyle = cor(n); ctx.beginPath(); ctx.arc(n.x, n.y, n.r, 0, 6.283); ctx.fill();
      if (n.o[5].length) { ctx.strokeStyle = "#fff"; ctx.lineWidth = 1.5; ctx.stroke(); }
    }
    ctx.globalAlpha = 1; ctx.font = "11px system-ui"; ctx.fillStyle = getComputedStyle(document.body).color; ctx.textAlign = "center";
    for (const n of nodes) if (n.o[5].length || n === ativo || (ativo && viz.has(n.i))) ctx.fillText(n.o[0].slice(0, 22), n.x, n.y - n.r - 3);
  }
  function ciclo() { if (passo < 260) { fisica(); fisica(); } desenhar(); if (passo < 260 || sel != null) anim = requestAnimationFrame(ciclo); }
  const achar = (ev) => { const b = cv.getBoundingClientRect(), x = ev.clientX - b.left, y = ev.clientY - b.top; return nodes.find((n) => (n.x - x) ** 2 + (n.y - y) ** 2 <= (n.r + 3) ** 2); };
  cv.onmousemove = (ev) => { cv.style.cursor = achar(ev) ? "pointer" : "default"; };
  cv.onclick = (ev) => { const n = achar(ev); sel = n ? n.i : null; detalhe(n, r); passo = Math.min(passo, 255); cancelAnimationFrame(anim); ciclo(); };
  ciclo();
}

function detalhe(n, r) {
  const el = document.getElementById("detalhe");
  if (!n) { el.hidden = true; return; }
  const vs = [...n.vizinhos].map((i) => D.organizacoes[i]);
  const projs = [...n.projs].map((i) => D.projetos[i]).slice(0, 8);
  el.hidden = false;
  el.innerHTML = `<button aria-label="Fechar" onclick="document.getElementById('detalhe').hidden=true">×</button><h3>${esc(n.o[0])}</h3>
    <div>${esc(n.o[1])}${n.o[2] ? " · " + esc(TIPOS[n.o[2]]) : ""}${n.o[5].length ? " · " + n.o[5].join(" e ") : ""}</div>
    <p>${n.projs.size} projetos · ${eur(n.ec)}</p><b>Ligado a ${vs.length}</b><ul>${vs.slice(0, 12).map((o) => `<li>${esc(o[0])}</li>`).join("")}</ul>
    ${n.o[4] ? `<p><a href="./?e=${encodeURIComponent(n.o[4])}">Página da entidade</a></p>` : ""}
    <b>Projetos</b><ul>${projs.map((p) => `<li>${esc(p[0])} ${esc(p[3])}: ${esc(p[1] || p[2]).slice(0, 70)}</li>`).join("")}</ul>`;
}

function desenhar() {
  R = calcular();
  const nuc = R.nos.filter((n) => n.o[5].length).length, parc = R.nos.length - nuc;
  document.getElementById("resumo").textContent = `${nuc} CTIs/CoLABs, ${parc} parceiros, ${R.lig.length} ligações.`;
  const c = document.getElementById("vista");
  if (aba === "rede") {
    c.innerHTML = `<div class="grafo-wrap"><canvas id="grafo"></canvas><div id="detalhe" class="detalhe" hidden></div></div>
      <div class="legenda"><span><i style="background:${COR.CTI}"></i>CTI</span><span><i style="background:${COR.CoLAB}"></i>CoLAB</span>
      ${["HES", "REC", "PRC", "PUB", "OTH", ""].map((k) => `<span><i style="background:${COR[k]}"></i>${TIPOS[k]}</span>`).join("")}<span>Os maiores círculos são os parceiros ou entidades com mais ligações. Clica num círculo para ver os detalhes. Mostram-se até 250 parceiros.</span></div>`;
    grafo(R);
  } else { cancelAnimationFrame(anim); c.innerHTML = aba === "parceiros" ? tabelaParceiros(R) : aba === "pontes" ? tabelaPontes(R) : tabelaNucleo(R); }
}

async function inicio() {
  D = await (await fetch("data/rede.json")).json();
  document.getElementById("atualizado").textContent = D.atualizado;
  const anos = D.projetos.map((p) => +p[3]).filter(Boolean), min = Math.min(...anos), max = Math.max(...anos);
  F.de = min; F.ate = max;
  const progs = [...new Set(D.projetos.map((p) => p[0]))];
  $app.innerHTML = `<h1>Com quem trabalham os CTIs e os CoLABs?</h1>
    <p class="lead">Rede de organizações que estiveram nos mesmos projetos europeus (Horizonte) e do PRR. Filtra por programa, tipo de parceiro e período.</p>
    <div class="painel-filtros">
      <fieldset><legend>Programa</legend>${progs.map((p) => `<label><input type="checkbox" data-f="prog" value="${esc(p)}" checked>${esc(p)}</label>`).join("")}</fieldset>
      <fieldset><legend>Tipo de parceiro</legend>${Object.entries(TIPOS).map(([k, v]) => `<label><input type="checkbox" data-f="tipo" value="${k}" checked>${v}</label>`).join("")}</fieldset>
      <fieldset><legend>Período (início do projeto)</legend><label>De <select id="de">${Array.from({ length: max - min + 1 }, (_, i) => `<option>${min + i}</option>`).join("")}</select></label>
        <label>até <select id="ate">${Array.from({ length: max - min + 1 }, (_, i) => `<option ${min + i === max ? "selected" : ""}>${min + i}</option>`).join("")}</select></label></fieldset>
      <fieldset><legend>Âmbito</legend><label><input type="checkbox" id="pt" checked>Só parceiros portugueses</label>
        <label>Núcleo <select id="nuc"><option value="">CTIs e CoLABs</option><option>CTI</option><option>CoLAB</option></select></label>
        <label>Projetos em comum ≥ <select id="min"><option>1</option><option>2</option><option>3</option><option>5</option></select></label></fieldset>
    </div>
    <div class="abas" role="tablist">${[["rede", "Rede"], ["parceiros", "Parceiros"], ["pontes", "Pontes"], ["nucleo", "Entre CTIs e CoLABs"]].map(([k, t]) => `<button role="tab" data-a="${k}" aria-selected="${k === aba}">${t}</button>`).join("")}</div>
    <p class="resumo" id="resumo"></p><div id="vista"></div>`;
  const reagir = () => { sel = null; desenhar(); };
  document.querySelectorAll('[data-f="prog"]').forEach((c) => c.addEventListener("change", () => { c.checked ? F.progs.add(c.value) : F.progs.delete(c.value); reagir(); }));
  document.querySelectorAll('[data-f="tipo"]').forEach((c) => c.addEventListener("change", () => { c.checked ? F.tipos.add(c.value) : F.tipos.delete(c.value); reagir(); }));
  document.getElementById("de").addEventListener("change", (e) => { F.de = +e.target.value; reagir(); });
  document.getElementById("ate").addEventListener("change", (e) => { F.ate = +e.target.value; reagir(); });
  document.getElementById("pt").addEventListener("change", (e) => { F.soPT = e.target.checked; reagir(); });
  document.getElementById("nuc").addEventListener("change", (e) => { F.nucleo = e.target.value; reagir(); });
  document.getElementById("min").addEventListener("change", (e) => { F.min = +e.target.value; reagir(); });
  document.querySelectorAll(".abas button").forEach((b) => b.addEventListener("click", () => {
    aba = b.dataset.a; document.querySelectorAll(".abas button").forEach((x) => x.setAttribute("aria-selected", x === b)); desenhar();
  }));
  desenhar();
}
inicio().catch((e) => { $app.innerHTML = `<p>Não foi possível carregar a rede (${esc(e.message)}). Os dados da rede aparecem depois da próxima recolha.</p>`; });
