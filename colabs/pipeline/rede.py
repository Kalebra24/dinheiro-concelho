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

    # ---- Portugal 2030: operações em co-promoção (várias entidades beneficiárias na mesma operação) ----
    try:
        import pt2030 as pt
        j = ex.obter(f"https://dados.gov.pt/api/1/datasets/{pt.SLUG}/").json()
        rec = next(r for r in j.get("resources", []) if (r.get("format") or "").lower() in ("xlsx", "xls"))
        ex.CACHE.mkdir(parents=True, exist_ok=True)
        destino = ex.CACHE / "pt2030-operacoes.xlsx"
        if not destino.exists() or destino.stat().st_size != (rec.get("filesize") or -1):
            destino.write_bytes(ex.obter(rec["url"], timeout=(15, 600)).content)
        df = pd.read_excel(destino, dtype=str)
        print("  PT2030 colunas:", list(df.columns), flush=True)
        c_nif = "Nif Beneficiário"
        c_cod = next((c for c in df.columns if re.search(r"c[óo]digo.*opera|opera.*c[óo]digo|n[ºo°]? ?da opera", c, re.I)), None)
        c_nome_op = next((c for c in df.columns if re.search(r"nome da opera", c, re.I)), None)
        c_benef = next((c for c in df.columns if re.search(r"(designa|nome).*benefici|benefici.*(designa|nome)|^benefici[aá]rio$", c, re.I) and "nif" not in c.lower()), None)
        c_fundo = next((c for c in df.columns if re.search(r"fundo aprovado", c, re.I)), None)
        chave_op = c_cod or c_nome_op
        c_aviso = next((c for c in df.columns if re.search(r"c[óo]digo do aviso", c, re.I)), None)
        df["_nif"] = df[c_nif].fillna("").astype(str).str.replace(r"\D", "", regex=True)

        def agrupar(chave: pd.Series) -> tuple[pd.DataFrame, set]:
            d = df.assign(_op=chave.fillna("").astype(str).str.strip())
            com_ = set(d.loc[d["_nif"].isin(nucleo) & (d["_op"] != ""), "_op"])
            sub_ = d[d["_op"].isin(com_)]
            nb = sub_.groupby("_op")["_nif"].nunique()
            return sub_, set(nb[nb >= 2].index)

        # 1.º pelo código da operação; 2.º (cada co-promotor costuma ter a sua operação) pelo nome da
        # operação dentro do mesmo aviso.
        rotulo_pt = "PT2030 co-promoção"
        sub, coprom = agrupar(df[c_cod]) if c_cod else (df.iloc[0:0].assign(_op=""), set())
        print(f"  PT2030: {len(coprom)} operações com 2+ beneficiários pelo código", flush=True)
        if not coprom and c_nome_op:
            nome_chave = df[c_nome_op].fillna("").astype(str).str.strip().str.lower()
            if c_aviso:
                nome_chave = nome_chave + "|" + df[c_aviso].fillna("").astype(str)
            sub, coprom = agrupar(nome_chave)
            chave_op = f"{c_nome_op} + {c_aviso}"
            rotulo_pt = "PT2030 provável co-promoção"  # mesmo nome e aviso: pode juntar operações sem relação
            nb = sub.groupby("_op")["_nif"].nunique()
            coprom = {o for o in coprom if 15 <= len(o) and nb[o] <= 15}
            print(f"  PT2030: {len(coprom)} grupos com 2+ beneficiários pelo nome da operação", flush=True)
            for op in list(coprom)[:5]:
                print("    ex.:", op[:100], sub[sub["_op"] == op]["_nif"].tolist()[:6], flush=True)
        pidx = {}
        for op in coprom:
            g = sub[sub["_op"] == op].iloc[0]
            pidx[op] = len(projetos)
            projetos.append([rotulo_pt, "", ex.limpo(g.get(c_nome_op) or op)[:140],
                             str(g.get("Data de Inicio Prevista") or g.get("Data") or "")[:4], op[:60]])
        for r in sub[sub["_op"].isin(coprom)].drop_duplicates(["_op", "_nif"]).to_dict("records"):
            nif = r["_nif"]
            if len(nif) != 9:
                continue
            nome = ex.limpo(r.get(c_benef)) if c_benef else ""
            i = org(nif, nome or f"NIF {nif}", "PT", "")
            linhas.append([pidx[r["_op"]], i, round(ex.num(r.get(c_fundo))) if c_fundo else 0, "p"])
        print(f"  PT2030: {len(pidx)} operações em co-promoção com CTIs/CoLABs (chave: {chave_op}; benef.: {c_benef}; fundo: {c_fundo})", flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"ERRO em PT2030: {type(e).__name__}: {e}", file=sys.stderr)

    # ---- PT2020: procurar o conjunto de operações no dados.gov.pt (só diagnóstico por agora) ----
    try:
        for q in ("PT2020", "Portugal 2020 operações", "operações aprovadas Portugal 2020", "lista de operações PT2020"):
            j = ex.obter("https://dados.gov.pt/api/1/datasets/", params={"q": q, "page_size": 8}).json()
            print(f"  PT2020 candidatos ({q}):", [(d["slug"], d["title"][:70]) for d in j.get("data", [])], flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"  PT2020: sem pesquisa ({type(e).__name__})", flush=True)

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
