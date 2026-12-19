"""Financiamento público de CoLABs e CTIs, cruzado pelo NIF com dados abertos:
  - PRR (Estrutura de Missão Recuperar Portugal, dados.gov.pt);
  - Portugal 2030 (AD&C, dados.gov.pt);
  - Horizonte Europa e Horizonte 2020 (CORDIS, Comissão Europeia).

Corre depois de colabs.py e acrescenta a chave "financiamento" a colabs/site/data/<slug>.json.
Cada fonte é independente: se uma falhar, as outras ficam e o erro vai para o log.
"""
from __future__ import annotations

import io
import json
import re
import sys
import time
import zipfile
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ / "pipeline"))
import extra as ex  # noqa: E402  (reutiliza leitura e cache das fontes já usadas nos concelhos)
import pt2030 as pt  # noqa: E402

DADOS = RAIZ / "colabs" / "site" / "data"
CORDIS = {
    "Horizonte Europa": "https://cordis.europa.eu/data/cordis-HORIZONprojects-csv.zip",
    "Horizonte 2020": "https://cordis.europa.eu/data/cordis-h2020projects-csv.zip",
}


def prr(nifs: set[str]) -> dict[str, list]:
    proj = ex.recurso_xlsx(ex.PRR_DATASETS["projetos"]).drop_duplicates("cd_projeto").set_index("cd_projeto")
    ent_todas = ex.recurso_xlsx(ex.PRR_DATASETS["entidades"])
    # Por projeto: quantos beneficiários finais há e quanto está contratado no total com eles.
    final = ent_todas[ent_todas["papel_entidade"].fillna("").str.contains("Final")].copy()
    final["v"] = final["valor_contratado"].map(ex.num)
    por_proj = final.groupby("cd_projeto").agg(n=("nif_entidade", "nunique"), total=("v", "sum"))
    ent = ent_todas[ent_todas["nif_entidade"].isin(nifs)]
    out: dict[str, list] = {}
    for r in ent.itertuples(index=False):
        p = proj.loc[r.cd_projeto] if r.cd_projeto in proj.index else None
        out.setdefault(r.nif_entidade, []).append({
            "codigo": r.cd_projeto,
            "projeto": ex.limpo(p["ds_projeto"])[:160] if p is not None else "",
            "papel": ex.limpo(r.papel_entidade),
            "n_benef": int(por_proj.loc[r.cd_projeto, "n"]) if r.cd_projeto in por_proj.index else 1,
            "total_projeto": round(float(por_proj.loc[r.cd_projeto, "total"]), 2) if r.cd_projeto in por_proj.index else 0.0,
            "contratado": ex.num(r.valor_contratado), "pago": ex.num(r.valor_pago),
            "inicio": ex.limpo(p["dt_inicio"])[:10] if p is not None else "",
            "conclusao": (ex.limpo(p["dt_efetiva_conclusao"]) or ex.limpo(p["dt_prevista_conclusao"]))[:10] if p is not None else "",
        })
    for v in out.values():
        v.sort(key=lambda x: -x["contratado"])
    print(f"  PRR: {sum(len(v) for v in out.values())} participações de {len(out)} entidades")
    return out


def pt2030(nifs: set[str]) -> dict[str, dict]:
    return pt.pt2030([{"nif": n} for n in nifs], ex.obter, ex.CACHE)


def pt2020(nifs: set[str]) -> dict[str, list]:
    """Operações Portugal 2020 já extraídas da lista oficial (pt2020_lista.py)."""
    doc = json.loads((Path(__file__).parent / "pt2020.json").read_text())
    return {n: v for n, v in doc["operacoes"].items() if n in nifs}


def _csv_zip(url: str, nome: str, colunas: list[str]) -> pd.DataFrame:
    """Lê um CSV do zip do CORDIS. Alguns campos de texto trazem ';' sem aspas, o que desalinha a linha
    (o pandas falha com "Expected 23 fields"). As primeiras 4 colunas leem-se do início da linha, as
    restantes do fim, e o título (no project.csv) fica com o que sobra no meio."""
    import csv
    ex.CACHE.mkdir(parents=True, exist_ok=True)
    destino = ex.CACHE / (re.sub(r"\W", "_", url.rsplit("/", 1)[1]))
    if not destino.exists() or time.time() - destino.stat().st_mtime > 7 * 864e3:
        destino.write_bytes(ex.obter(url, timeout=(15, 900)).content)
    with zipfile.ZipFile(destino) as z, z.open(nome) as f:
        leitor = csv.reader(io.TextIOWrapper(f, encoding="utf-8-sig", newline=""), delimiter=";")
        cab = next(leitor)
        n = len(cab)
        pos = {c: cab.index(c) for c in colunas}
        linhas, tortas = [], 0
        for row in leitor:
            if len(row) < n:
                continue
            tortas += len(row) > n
            linha = {}
            for c, i in pos.items():
                if c == "title" and i == 3:
                    linha[c] = ";".join(row[3:len(row) - (n - 4)])
                elif len(row) == n or i <= 3 or c == "name":
                    linha[c] = row[i]
                elif c == "activityType":
                    linha[c] = ""  # numa linha torta não se sabe onde fica
                else:
                    linha[c] = row[i - n]
            linhas.append(linha)
    print(f"  {nome}: {len(linhas)} linhas, {tortas} com ';' a mais; colunas: {cab[:12]}", flush=True)
    return pd.DataFrame(linhas, columns=colunas)


def horizonte(nifs: set[str]) -> dict[str, list]:
    out: dict[str, list] = {}
    for programa, url in CORDIS.items():
        try:
            org = _csv_zip(url, "organization.csv", ["projectID", "projectAcronym", "vatNumber", "country", "role", "ecContribution"])
            proj = _csv_zip(url, "project.csv", ["id", "title", "startDate", "endDate"])
        except Exception as e:  # noqa: BLE001
            print(f"  {programa}: ERRO {type(e).__name__}: {e}", file=sys.stderr)
            continue
        org["nif"] = org["vatNumber"].fillna("").str.replace(r"\D", "", regex=True)
        org = org[(org["country"] == "PT") & org["nif"].isin(nifs)]
        proj = proj.drop_duplicates("id").set_index("id")
        for r in org.itertuples(index=False):
            p = proj.loc[r.projectID] if r.projectID in proj.index else None
            out.setdefault(r.nif, []).append({
                "programa": programa, "projeto": ex.limpo(getattr(r, "projectAcronym", "")),
                "titulo": ex.limpo(p["title"])[:160] if p is not None else "",
                "inicio": ex.limpo(p["startDate"])[:10] if p is not None else "",
                "fim": ex.limpo(p["endDate"])[:10] if p is not None else "",
                "papel": ex.limpo(getattr(r, "role", "")),
                "contribuicao": ex.num(getattr(r, "ecContribution", 0)),
                "id": str(r.projectID),
            })
        print(f"  {programa}: {sum(len(v) for v in out.values())} participações acumuladas")
    for v in out.values():
        v.sort(key=lambda x: -x["contribuicao"])
    if not out:
        raise RuntimeError("sem participações no CORDIS")
    return out


def main() -> int:
    idx = json.loads((DADOS / "index.json").read_text())["entidades"]
    por_nif = {e["nif"]: e["slug"] for e in idx if e["nif"]}
    nifs = set(por_nif)
    fin: dict[str, dict] = {s: {} for s in por_nif.values()}
    hoje = time.strftime("%Y-%m-%d")
    for nome, f in (("prr", prr), ("pt2030", pt2030), ("pt2020", pt2020), ("horizonte", horizonte)):
        print(nome, flush=True)
        try:
            for nif, v in f(nifs).items():
                fin[por_nif[nif]][nome] = v
        except Exception as e:  # noqa: BLE001 - uma fonte em baixo não pára as outras
            print(f"ERRO em {nome}: {type(e).__name__}: {e}", file=sys.stderr)
    for slug, d in fin.items():
        fp = DADOS / f"{slug}.json"
        doc = json.loads(fp.read_text())
        doc["financiamento"] = {**d, "atualizado": hoje}
        fp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    for e in sorted(idx, key=lambda e: e["nome"]):
        d = fin[e["slug"]]
        print(f'  {e["nome"][:40]:40} PRR={len(d.get("prr", []))} PT2030={len(d.get("pt2030", {}).get("operacoes", []))} PT2020={len(d.get("pt2020", []))} Horizonte={len(d.get("horizonte", []))}')
    return 0


if __name__ == "__main__":
    sys.exit(main())
