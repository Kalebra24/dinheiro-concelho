"use strict";
/* Sinais a investigar. Um sinal NÃO prova irregularidade: aponta contratos que merecem uma segunda leitura.
   As regras do CCP são as do site dos concelhos (limites de 2018 a 30/09/2026, DL 177/2026 não aplicado). */
const C = { DATA: 0, VALOR: 1, PROC: 2, NIF: 3, FORN: 4, OBJ: 5, ID: 6, CPV: 8, CPV_D: 9, P_EFET: 11, N_CONC: 12, TIPO: 13, BASE_LEGAL: 18, PROC_ORIG: 19 };
const CCP_INICIO = "2018-01-01", CCP_FIM = "2026-09-30";
const LIMITES = { "Ajuste direto": { obras: 30000, bens: 20000 }, "Consulta prévia": { obras: 150000, bens: 75000 } };
const tipoCCP = (c) => /empreitada/i.test(c[C.TIPO] || "") ? "obras" : /aquisi|loca/i.test(c[C.TIPO] || "") ? "bens" : null;
const criterioMaterial = (c) => /\b(art(igo|\.|º)?\s*)?(24|25|26|27)\.?\s*º/i.test(c[C.BASE_LEGAL] || "") && !/\b(19|20)\.?\s*º/.test(c[C.BASE_LEGAL] || "");

function procCCP(c) {
  if (c[C.PROC] !== "Ajuste direto" && c[C.PROC] !== "Consulta prévia") return null;
  if (/simplificad|30\/2021/i.test(c[C.PROC_ORIG] || "") || criterioMaterial(c)) return null;
  const bl = c[C.BASE_LEGAL] || "";
  if (/art/i.test(bl)) {
    const m = bl.match(/(?:19\.?\s*º|20\.?\s*º,?\s*n\.?\s*º\s*1),?\s*al[ií]nea\s*([a-z])\)/i);
    if ((m ? m[1].toLowerCase() : "") !== (c[C.PROC] === "Ajuste direto" ? "d" : "c")) return null;
  }
  const tipo = tipoCCP(c);
  if (tipo && c[C.VALOR] >= LIMITES[c[C.PROC]][tipo]) return null;
  return c[C.PROC];
}
const nifValido = (c) => c[C.NIF] && !c[C.NIF].startsWith("X:") && !c[C.NIF].startsWith("P");

// Art. 113.º n.º 2: fornecedor que já recebeu, no ano e nos dois anteriores, contratos somando o limite.
function limite113(todos) {
  const grupos = new Map();
  for (const c of todos) {
    const proc = procCCP(c), tipo = tipoCCP(c);
    if (!proc || !tipo || !nifValido(c)) continue;
    const k = `${c[C.NIF]}|${proc}|${tipo}`;
    (grupos.get(k) || grupos.set(k, []).get(k)).push(c);
  }
  const out = [];
  for (const [k, lista] of grupos) {
    const [, proc, tipo] = k.split("|"), limite = LIMITES[proc][tipo];
    lista.sort((a, b) => a[C.DATA].localeCompare(b[C.DATA]));
    lista.forEach((c, i) => {
      if (c[C.DATA] < CCP_INICIO || c[C.DATA] > CCP_FIM) return;
      const desde = `${+c[C.DATA].slice(0, 4) - 2}-01-01`;
      let acumulado = 0;
      for (let j = 0; j < i; j++) if (lista[j][C.DATA] >= desde && lista[j][C.DATA] < c[C.DATA]) acumulado += lista[j][C.VALOR];
      if (acumulado >= limite) out.push({ c, acumulado, limite });
    });
  }
  return out.sort((a, b) => b.c[C.VALOR] - a.c[C.VALOR]);
}

// 2 ou mais ajustes diretos ao mesmo fornecedor, mesma classe CPV, em 60 dias, cada um abaixo do limite mas juntos acima.
function fracionamento(todos) {
  const grupos = new Map();
  for (const c of todos) {
    const tipo = tipoCCP(c);
    if (procCCP(c) !== "Ajuste direto" || !tipo || !nifValido(c) || !c[C.CPV]) continue;
    const k = `${c[C.NIF]}|${tipo}|${String(c[C.CPV]).slice(0, 4)}`;
    (grupos.get(k) || grupos.set(k, []).get(k)).push(c);
  }
  const casos = [];
  for (const [k, lista] of grupos) {
    const limite = LIMITES["Ajuste direto"][k.split("|")[1]];
    const abaixo = lista.filter((c) => c[C.VALOR] < limite).sort((a, b) => a[C.DATA].localeCompare(b[C.DATA]));
    let i = 0;
    while (i < abaixo.length) {
      let j = i, soma = 0;
      while (j < abaixo.length && Date.parse(abaixo[j][C.DATA]) - Date.parse(abaixo[i][C.DATA]) <= 60 * 864e5) soma += abaixo[j++][C.VALOR];
      if (j - i >= 2 && soma >= limite && abaixo[i][C.DATA] >= CCP_INICIO && abaixo[i][C.DATA] <= CCP_FIM) {
        casos.push({ nome: abaixo[i][C.FORN], contratos: abaixo.slice(i, j), soma, limite });
        i = j;
      } else i++;
    }
  }
  return casos.sort((a, b) => b.soma - a.soma);
}

/* Devolve os sinais de uma lista de contratos de um papel ("compra" ou "vende").
   Só "compra" tem regras do CCP sobre procedimentos; a concentração vale para os dois. */
function calcularSinais(contratos, papel) {
  const s = { limite113: [], fracionamento: [], derrapagem: [], unico: [], concentracao: null };
  if (papel === "compra") {
    s.limite113 = limite113(contratos);
    s.fracionamento = fracionamento(contratos);
    s.derrapagem = contratos.filter((c) => c[C.P_EFET] != null && c[C.P_EFET] > c[C.VALOR] * 1.1 && c[C.P_EFET] - c[C.VALOR] > 5000);
    // Concorrência de um só: só interessa quando houve concurso/consulta e mesmo assim concorreu um (ajuste direto tem sempre um).
    s.unico = contratos.filter((c) => c[C.N_CONC] === 1 && c[C.PROC] !== "Ajuste direto" && c[C.VALOR] >= 20000);
  }
  const por = new Map();
  for (const c of contratos) {
    if (!nifValido(c)) continue;
    const o = por.get(c[C.NIF]) || { nome: c[C.FORN], v: 0, n: 0 };
    o.v += c[C.VALOR]; o.n++; por.set(c[C.NIF], o);
  }
  const total = contratos.reduce((t, c) => t + c[C.VALOR], 0), topo = [...por.values()].sort((a, b) => b.v - a.v)[0];
  if (contratos.length >= 5 && topo && total && topo.v / total >= 0.5 && topo.n >= 3) s.concentracao = { ...topo, parte: topo.v / total };
  return s;
}
const totalSinais = (s) => new Set([...s.limite113.map((x) => x.c), ...s.fracionamento.flatMap((x) => x.contratos), ...s.derrapagem, ...s.unico]).size + (s.concentracao ? 1 : 0);
