"""Anúncios de procedimentos no Portal BASE (dados.gov.pt): prazos para apresentar propostas.

Para cada câmara: concursos anunciados por ano, prazo mediano, e os concursos com prazo curto
para o seu valor (preço base de 100 mil € ou mais com 10 dias ou menos em bens e serviços,
15 dias ou menos em obras). Compara com a mediana nacional do mesmo tipo de contrato.
"""
from __future__ import annotations

import io
import re
import statistics
import time
from pathlib import Path

import pandas as pd

SLUG = "contratos-publicos-portal-base-impic-anuncios-de-2012-a-2026"
COLS = ["dataPublicacao", "nifEntidade", "descricaoAnuncio", "url", "tipoActo", "tiposContrato",
        "PrecoBase", "modeloAnuncio", "PrazoPropostas", "DataLimitePropostas"]
DESDE = 2018
MAX_LINHAS = 150


def tipo(t: str) -> str:
    t = str(t or "").lower()
    return "obras" if "empreitada" in t or "obras" in t else "bens"


def anuncios(municipios: list[dict], obter, cache: Path) -> dict[str, dict]:
    nifs = {m["nif"] for m in municipios}
    j = obter(f"https://dados.gov.pt/api/1/datasets/{SLUG}/").json()
    recs = [r for r in j.get("resources", []) if (r.get("format") or "").lower() == "xlsx"]
    partes = []
    for r in recs:
        m = re.search(r"(20\d\d)", r.get("title") or "")
        if not m or int(m.group(1)) < DESDE:
            continue
        destino = cache / f"anuncios-{m.group(1)}.xlsx"
        if not destino.exists() or destino.stat().st_size != (r.get("filesize") or -1):
            destino.write_bytes(obter(r["url"], timeout=(15, 600)).content)
        t0 = time.time()
        df = pd.read_excel(destino, dtype=str, usecols=lambda c: c in COLS)
        df = df[df["tipoActo"].str.contains("procedimento", case=False, na=False)]
        print(f"  anúncios {m.group(1)}: {len(df)} anúncios de procedimento ({time.time() - t0:.0f}s)", flush=True)
        partes.append(df)
    if not partes:
        raise RuntimeError("sem anúncios")
    tudo = pd.concat(partes, ignore_index=True)
    tudo["prazo"] = pd.to_numeric(tudo["PrazoPropostas"], errors="coerce")
    tudo["preco"] = pd.to_numeric(tudo["PrecoBase"], errors="coerce")
    tudo["tipo"] = tudo["tiposContrato"].map(tipo)
    tudo["data"] = tudo["dataPublicacao"].str[:10]
    tudo = tudo[tudo["prazo"].between(1, 365)]
    tudo = tudo.drop_duplicates(subset=["nifEntidade", "data", "descricaoAnuncio", "PrecoBase"])
    concursos = tudo[tudo["modeloAnuncio"].str.contains("concurso", case=False, na=False)]
    nacional = {t: float(g["prazo"].median()) for t, g in concursos.groupby("tipo")}
    print(f"  anúncios: medianas nacionais de prazo {nacional}")
    out: dict[str, dict] = {}
    for nif, g in concursos[concursos["nifEntidade"].isin(nifs)].groupby("nifEntidade"):
        curto = g[(g["preco"] >= 100_000) & (((g["tipo"] == "bens") & (g["prazo"] <= 10)) | ((g["tipo"] == "obras") & (g["prazo"] <= 15)))]
        curto = curto.sort_values("preco", ascending=False).head(MAX_LINHAS)
        out[nif] = {
            "por_ano": {a: int(n) for a, n in g.groupby(g["data"].str[:4]).size().items()},
            "mediana": {t: float(x["prazo"].median()) for t, x in g.groupby("tipo")},
            "n": {t: int(len(x)) for t, x in g.groupby("tipo")},
            "nacional": nacional,
            "curtos": [[r.data, re.sub(r"\s+", " ", str(r.descricaoAnuncio))[:160], r.tipo, float(r.preco), int(r.prazo),
                        str(r.url) if str(r.url).startswith("http") else ""] for r in curto.itertuples()],
            "colunas": ["data", "descricao", "tipo", "preco_base", "prazo_dias", "url"],
        }
    print(f"  anúncios: {len(out)} câmaras, {sum(len(v['curtos']) for v in out.values())} concursos com prazo curto")
    return out
