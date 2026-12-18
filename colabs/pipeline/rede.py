"""Rede de parceiros de CTIs e CoLABs, a partir dos projetos em que participam:
  - CORDIS (Horizonte Europa e Horizonte 2020): todos os participantes dos consórcios;
  - PRR: restantes beneficiários finais dos mesmos projetos.

Escreve colabs/site/data/rede.json com a lista de projetos, organizações e participações; os filtros
(programa, tipo de parceiro, período, só Portugal) e os grafos calculam-se no navegador.

    python colabs/pipeline/rede.py
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import financiamento as fin  # noqa: E402
import extra as ex  # noqa: E402

DADOS = RAIZ / "colabs" / "site" / "data"
ATIVIDADES = {"HES": "Ensino superior", "REC": "Investigação", "PRC": "Empresa", "PUB": "Entidade pública", "OTH": "Outra"}


def chave_org(vat: str, nome: str, pais: str) -> tuple[str, str]:
    """Identificador da organização: NIF para as portuguesas, nome+país para as restantes."""
    digitos = re.sub(r"\D", "", vat or "")
    if pais == "PT" and len(digitos) == 9:
        return digitos, "PT"
    return f"{pais}|{ex.norm(nome)[:80]}", pais


def main() -> int:
    idx = json.loads((DADOS / "index.json").read_text())["entidades"]
    nucleo = {e["nif"]: e for e in idx if e["nif"]}
    orgs: dict[str, dict] = {}
    projetos: list[list] = []
    linhas: list[list] = []  # [projeto, organização, contribuição, papel(c=coordenador)]

    def org(chave: str, nome: str, pais: str, tipo: str) -> int:
        if chave not in orgs:
            e = nucleo.get(chave)
            orgs[chave] = {"i": len(orgs), "nome": (e["nome"] if e else nome)[:90], "pais": pais, "tipo": tipo,
                           "nif": chave if pais == "PT" else "", "slug": e["slug"] if e else "",
                           "nucleo": e["tipos"] if e else []}
        elif tipo and not orgs[chave]["tipo"]:
            orgs[chave]["tipo"] = tipo
        return orgs[chave]["i"]

    # ---- CORDIS ----
    for programa, url in fin.CORDIS.items():
        try:
            o = fin._csv_zip(url, "organization.csv", ["projectID", "vatNumber", "name", "activityType", "country", "role", "ecContribution"])
            p = fin._csv_zip(url, "project.csv", ["id", "acronym", "title", "startDate"])
        except Exception as e:  # noqa: BLE001
            print(f"  {programa}: ERRO {type(e).__name__}: {e}", file=sys.stderr)
            continue
        o["vat"] = o["vatNumber"].fillna("").str.replace(r"\D", "", regex=True)
        mias = set(o.loc[(o["country"] == "PT") & o["vat"].isin(nucleo), "projectID"])
        o = o[o["projectID"].isin(mias)]
        p = p[p["id"].isin(mias)].drop_duplicates("id").set_index("id")
        pidx = {}
        for pid, r in p.iterrows():
            pidx[pid] = len(projetos)
            projetos.append([programa, r["acronym"], ex.limpo(r["title"])[:140], ex.limpo(r["startDate"])[:4], str(pid)])
        for r in o.itertuples(index=False):
            if r.projectID not in pidx:
                continue
            chave, pais = chave_org(r.vatNumber, r.name, r.country)
            i = org(chave, ex.limpo(r.name), pais, r.activityType if r.activityType in ATIVIDADES else "")
            linhas.append([pidx[r.projectID], i, round(ex.num(r.ecContribution)), "c" if "coordinator" in (r.role or "") else "p"])
        print(f"  {programa}: {len(pidx)} projetos com CTIs/CoLABs", flush=True)

    # ---- PRR ----
    try:
        proj = ex.recurso_xlsx(ex.PRR_DATASETS["projetos"]).drop_duplicates("cd_projeto").set_index("cd_projeto")
        ent = ex.recurso_xlsx(ex.PRR_DATASETS["entidades"])
        print("  PRR entidades, colunas:", list(ent.columns), flush=True)
        col_nome = next((c for c in ent.columns if re.search(r"(nome|ds_).*(entidade|benef)|(entidade|benef).*(nome|designa)", c, re.I) and c != "nif_entidade"), None)
        fin_ = ent[ent["papel_entidade"].fillna("").str.contains("Final")]
        com_nucleo = set(fin_.loc[fin_["nif_entidade"].isin(nucleo), "cd_projeto"])
        fin_ = fin_[fin_["cd_projeto"].isin(com_nucleo)]
        pidx = {}
        for cod in com_nucleo:
            pr = proj.loc[cod] if cod in proj.index else None
            pidx[cod] = len(projetos)
            projetos.append(["PRR", "", ex.limpo(pr["ds_projeto"])[:140] if pr is not None else cod,
                             ex.limpo(pr["dt_inicio"])[:4] if pr is not None else "", str(cod)])
        for r in fin_.to_dict("records"):
            nif = re.sub(r"\D", "", str(r["nif_entidade"]))
            nome = ex.limpo(r.get(col_nome)) if col_nome else ""
            i = org(nif, nome or f"NIF {nif}", "PT", "")
            linhas.append([pidx[r["cd_projeto"]], i, round(ex.num(r["valor_contratado"])), "p"])
        print(f"  PRR: {len(pidx)} projetos com CTIs/CoLABs; coluna de nome: {col_nome}", flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"ERRO em PRR: {type(e).__name__}: {e}", file=sys.stderr)

    # Organizações portuguesas do PRR sem nome ficam com o nome conhecido pelo CORDIS ou pelo núcleo.
    lista = sorted(orgs.values(), key=lambda o: o["i"])
    doc = {"atualizado": time.strftime("%Y-%m-%d"), "atividades": ATIVIDADES,
           "projetos": projetos, "organizacoes": [[o["nome"], o["pais"], o["tipo"], o["nif"], o["slug"], o["nucleo"]] for o in lista],
           "participacoes": linhas}
    (DADOS / "rede.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
    pt = sum(1 for o in lista if o["pais"] == "PT")
    print(f"rede: {len(projetos)} projetos, {len(lista)} organizações ({pt} portuguesas), {len(linhas)} participações")
    return 0


if __name__ == "__main__":
    sys.exit(main())
