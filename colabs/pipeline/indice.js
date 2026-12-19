#!/usr/bin/env node
"use strict";
/* Acrescenta a colabs/site/data/index.json, para cada entidade:
   - "sinais": n.º de contratos com sinais a investigar (compra + venda), pelas mesmas regras do site (sinais.js);
   - "fundos": dinheiro de fundos, por origem, e "v_fundos", o total (PRR como beneficiário final, Portugal 2030 e 2020
     fundo aprovado, contribuição da UE no Horizonte). Valores aprovados ou contratados, não necessariamente pagos.
   Correr depois de colabs.py e financiamento.py. Uso: node colabs/pipeline/indice.js [pasta de dados] */
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const dados = path.resolve(process.argv[2] || path.join(__dirname, "..", "site", "data"));
const fonte = fs.readFileSync(path.join(__dirname, "..", "site", "sinais.js"), "utf8");
const { calcularSinais, totalSinais } = vm.runInNewContext(fonte + "\n;({ calcularSinais, totalSinais })");

const soma = (a, f) => a.reduce((t, x) => t + (f(x) || 0), 0);
const indicePath = path.join(dados, "index.json");
const indice = JSON.parse(fs.readFileSync(indicePath, "utf8"));
for (const e of indice.entidades) {
  const f = path.join(dados, `${e.slug}.json`);
  if (!fs.existsSync(f)) continue;
  const d = JSON.parse(fs.readFileSync(f, "utf8"));
  e.sinais = totalSinais(calcularSinais(d.compra, "compra")) + totalSinais(calcularSinais(d.vende, "vende"));
  const fin = d.financiamento || {};
  const fundos = {
    prr: Math.round(soma((fin.prr || []).filter((x) => !/fornecedor/i.test(x.papel)), (x) => x.contratado)),
    pt2030: Math.round(soma(fin.pt2030?.operacoes || [], (x) => x[4])),
    pt2020: Math.round(soma(fin.pt2020 || [], (x) => x[2])),
    horizonte: Math.round(soma(fin.horizonte || [], (x) => x.contribuicao)),
  };
  e.fundos = fundos;
  e.v_fundos = fundos.prr + fundos.pt2030 + fundos.pt2020 + fundos.horizonte;
}
fs.writeFileSync(indicePath, JSON.stringify(indice, null, 1));
const n = indice.entidades.filter((e) => e.v_fundos > 0).length;
console.log(`index.json: sinais e fundos em ${indice.entidades.length} entidades (${n} com fundos)`);
