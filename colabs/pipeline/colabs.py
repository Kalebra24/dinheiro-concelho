"""Contratos públicos de CoLABs e ENESII (Portal BASE, via dados.gov.pt).

Para cada entidade, separa os contratos em dois papéis:
  - "compra": a entidade é adjudicante (o que compra e a quem);
  - "vende": a entidade é adjudicatária (contratos públicos que ganhou, e de quem).

Uso:
    python colabs/pipeline/colabs.py                      # descarrega e processa tudo
    python colabs/pipeline/colabs.py --ficheiros a.csv    # ficheiros locais (testes)
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ / "pipeline"))
import base_contratos as b  # noqa: E402  (reutiliza leitura e normalização do BASE)

SAIDA = RAIZ / "colabs" / "site" / "data"
CFG = Path(__file__).resolve().parent / "entidades.json"
RE_COLAB = re.compile(r"laboratorio colaborativo|\bcolab\b")
MIN_CONTRATOS = 1
# Mesma disposição de colunas do site dos concelhos (as regras do CCP em sinais.js dependem dela).
COLUNAS = ["data", "valor", "procedimento", "nif_outra_parte", "outra_parte", "objeto", "id_base",
           "area", "cpv", "cpv_desc", "preco_base", "preco_efetivo", "n_concorrentes", "tipo_contrato",
           "fundamento", "causas_preco", "prazo", "local", "base_legal", "procedimento_original"]


def slug(txt: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", b.norm(txt)).strip("-")[:60]


class Registo:
    def __init__(self) -> None:
        cfg = json.loads(CFG.read_text())
        self.fixas = []
        for e in cfg["enesii"]:
            self.fixas.append({**e, "tipo": "ENESII", "rx": [re.compile(p) for p in e.get("padroes", [])]})
        self.por_nif: dict[str, dict] = {e["nif"]: e for e in self.fixas if e.get("nif")}
        self.descobertas: dict[str, dict] = {}   # CoLABs descobertos por NIF

    def identificar(self, nif: str, nome: str) -> dict | None:
        if nif and nif in self.por_nif:
            return self.por_nif[nif]
        if nif and nif in self.descobertas:
            return self.descobertas[nif]
        n = b.norm(nome)
        if not n:
            return None
        for e in self.fixas:
            if any(r.search(n) for r in e["rx"]):
                if nif:
                    self.por_nif[nif] = e
                return e
        if nif.startswith(("5", "6", "9")) and RE_COLAB.search(n):
            e = {"slug": slug(nome), "nome": nome.strip(), "tipo": "CoLAB"}
            self.descobertas[nif] = e
            return e
        return None


def processar(caminhos: list[Path], reg: Registo) -> dict[str, dict]:
    ents: dict[str, dict] = {}
    for caminho in caminhos:
        print(f"- {caminho.name}", flush=True)
        df = b.ler(caminho)
        c = b.mapear_colunas(df.columns)
        cols = list(df.columns)
        for linha in df.itertuples(index=False):
            reg_ = dict(zip(cols, linha))
            adj = b.entidades(reg_.get(c["adjudicante"]))
            forn = b.entidades(reg_.get(c["adjudicatario"]))
            achados = [("compra", n, nm, e) for n, nm in adj if (e := reg.identificar(n, nm))]
            achados += [("vende", n, nm, e) for n, nm in forn if (e := reg.identificar(n, nm))]
            if not achados:
                continue
            valor, data = b.preco(reg_.get(c["preco"])), b.data_iso(reg_.get(c["data"]))
            if valor is None or data is None:
                continue
            g = lambda k: reg_.get(c[k]) if k in c else None
            cod, desc, area = b.cpv(g("cpv"))
            efetivo = b.preco_efetivo(valor, b.preco(g("preco_efetivo")))
            base = b.preco(g("preco_base"))
            for papel, nif, nome, e in achados:
                if papel == "compra":
                    contrapartes = forn
                else:
                    contrapartes = adj
                nif2, nome2 = contrapartes[0] if contrapartes else ("", "Desconhecido")
                if b.pessoa_singular(nif2):
                    nif2, nome2 = "P" + hashlib.sha256(nif2.encode()).hexdigest()[:8], "Pessoa singular"
                linha_ct = [data, round(valor, 2), b.procedimento(g("procedimento")), nif2 or "", nome2 or "Desconhecido",
                            b.texto(g("objeto"), 200), b.texto(g("id"), 20), area, cod, desc,
                            round(base, 2) if base else None, round(efetivo, 2) if efetivo else None,
                            b.contar_concorrentes(g("concorrentes")), b.texto(g("tipo"), 60),
                            "", "", "", "", b.texto(g("base_legal"), 160), b.texto(g("procedimento"), 80)]
                d = ents.setdefault(e["slug"], {"meta": e, "nifs": collections.Counter(), "compra": {}, "vende": {}})
                if nif:
                    d["nifs"][nif] += 1
                chave = linha_ct[6] or f"{data}|{valor}|{nif2}|{linha_ct[5][:40]}"
                d[papel][chave] = linha_ct
    return ents


def escrever(ents: dict[str, dict]) -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    for antigo in SAIDA.glob("*.json"):
        antigo.unlink()
    hoje = dt.date.today().isoformat()
    indice = []
    for s, d in sorted(ents.items(), key=lambda kv: b.norm(kv[1]["meta"]["nome"])):
        compra = sorted(d["compra"].values(), key=lambda x: x[0])
        vende = sorted(d["vende"].values(), key=lambda x: x[0])
        if len(compra) + len(vende) < MIN_CONTRATOS:
            continue
        doc = {"slug": s, "nome": d["meta"]["nome"], "tipo": d["meta"]["tipo"],
               "nif": d["nifs"].most_common(1)[0][0] if d["nifs"] else "",
               "atualizado": hoje, "fonte": "Portal BASE (IMPIC), via dados.gov.pt",
               "colunas": COLUNAS, "compra": compra, "vende": vende}
        (SAIDA / f"{s}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
        vc, vv = sum(x[1] for x in compra), sum(x[1] for x in vende)
        ad = sum(x[1] for x in compra if x[2] == "Ajuste direto")
        indice.append({"slug": s, "nome": doc["nome"], "tipo": doc["tipo"], "nif": doc["nif"],
                       "n_compra": len(compra), "v_compra": round(vc), "ad": round(ad / vc, 3) if vc else 0,
                       "n_vende": len(vende), "v_vende": round(vv),
                       "anos": [min(x[0][:4] for x in compra + vende), max(x[0][:4] for x in compra + vende)]})
    (SAIDA / "index.json").write_text(json.dumps({"atualizado": hoje, "entidades": indice}, ensure_ascii=False, indent=1))
    for e in sorted(indice, key=lambda e: -(e["v_compra"] + e["v_vende"])):
        print(f'  {e["tipo"]:6} {e["nome"][:60]:60} nif={e["nif"] or "?":9} compra={e["n_compra"]}/{e["v_compra"]} vende={e["n_vende"]}/{e["v_vende"]}')
    print(f"{len(indice)} entidades escritas")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ficheiros", nargs="*", type=Path)
    args = ap.parse_args()
    if args.ficheiros:
        caminhos = args.ficheiros
    else:
        recursos = b.listar_recursos()
        print(f"{len(recursos)} ficheiros no dados.gov.pt")
        caminhos = [b.descarregar(r) for r in recursos]
    ents = processar(caminhos, Registo())
    if not ents:
        print("Nenhuma entidade encontrada.", file=sys.stderr)
        return 1
    escrever(ents)
    return 0


if __name__ == "__main__":
    sys.exit(main())
