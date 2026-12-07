"""Subvenções e benefícios públicos (Lei 64/2013), listas anuais da IGF em dados.gov.pt (ODS).

Para cada câmara (entidade obrigada = NIF da câmara): total por ano e a lista dos apoios,
com o beneficiário (pessoas singulares ficam anónimas), o montante, a data e a finalidade.
"""
from __future__ import annotations

import hashlib
import io
import re
import time
from pathlib import Path

import pandas as pd

SLUG = "listas-de-subvencoes-e-beneficios-publicos-e-de-doacoes-ano-{ano}"
ANOS = range(2020, time.localtime().tm_year + 1)
MAX_LINHAS = 400  # por câmara, as maiores


def pessoa_singular(nif: str) -> bool:
    return bool(re.fullmatch(r"[123]\d{8}", nif or ""))


def ler_ano(conteudo: bytes) -> pd.DataFrame:
    bruto = pd.read_excel(io.BytesIO(conteudo), engine="odf", header=None, dtype=str)
    linha = next(i for i in range(min(40, len(bruto))) if any("NIF (EO)" in str(x) for x in bruto.iloc[i]))
    cab = [re.sub(r"\s+", " ", str(x)).strip() for x in bruto.iloc[linha]]
    df = bruto.iloc[linha + 2:].copy()
    df.columns = range(df.shape[1])
    col = {nome: i for i, nome in enumerate(cab)}

    def achar(*chaves):
        for k, i in col.items():
            if all(c in k.upper() for c in chaves):
                return i
        return None
    out = pd.DataFrame({
        "nif_eo": df[achar("NIF", "(EO)")].astype(str).str.replace(r"\D", "", regex=True),
        "nif_b": df[achar("NIF", "(B)")].astype(str).str.replace(r"\D", "", regex=True),
        "beneficiario": df[achar("BENEFICI")].astype(str),
        "montante": pd.to_numeric(df[achar("MONTANTE")], errors="coerce"),
        "data": df[achar("DATA DA DECIS")].astype(str).str.slice(0, 10),
        "finalidade": df[achar("FINALIDADE")].astype(str),
    })
    return out[out["nif_eo"].str.len() == 9]


def subvencoes(municipios: list[dict], obter, cache: Path) -> dict[str, dict]:
    nifs = {m["nif"] for m in municipios}
    cache.mkdir(parents=True, exist_ok=True)
    partes = []
    for ano in ANOS:
        try:
            j = obter(f"https://dados.gov.pt/api/1/datasets/{SLUG.format(ano=ano)}/").json()
        except Exception as e:  # noqa: BLE001
            print(f"  subvenções {ano}: sem conjunto ({type(e).__name__})"); continue
        recs = [r for r in j.get("resources", []) if "subven" in (r.get("title") or "").lower()]
        if not recs:
            print(f"  subvenções {ano}: sem ficheiro"); continue
        for rec in recs:
            destino = cache / f"subv-{ano}-{rec.get('id', '')[:8]}.ods"
            if not destino.exists() or destino.stat().st_size != (rec.get("filesize") or -1):
                destino.write_bytes(obter(rec["url"], timeout=(15, 600)).content)
            t0 = time.time()
            df = ler_ano(destino.read_bytes())
            df = df[df["nif_eo"].isin(nifs)]
            df["ano"] = str(ano)
            print(f"  subvenções {ano}: {len(df)} linhas de câmaras ({time.time() - t0:.0f}s)", flush=True)
            partes.append(df)
    if not partes:
        raise RuntimeError("sem listas de subvenções")
    tudo = pd.concat(partes, ignore_index=True)
    tudo = tudo[tudo["montante"].notna() & (tudo["montante"] > 0)]
    out: dict[str, dict] = {}
    for nif, g in tudo.groupby("nif_eo"):
        por_ano = g.groupby("ano")["montante"].agg(["sum", "count"])
        g = g.sort_values("montante", ascending=False).head(MAX_LINHAS)
        linhas = []
        for r in g.itertuples(index=False):
            anon = pessoa_singular(r.nif_b)
            linhas.append([
                r.ano, r.data if r.data != "nan" else "",
                ("P" + hashlib.sha256(r.nif_b.encode()).hexdigest()[:8]) if anon else r.nif_b,
                "Pessoa singular" if anon else re.sub(r"\s+", " ", r.beneficiario).strip()[:120],
                round(float(r.montante), 2),
                re.sub(r"\s+", " ", r.finalidade if r.finalidade != "nan" else "").strip()[:160],
            ])
        out[nif] = {
            "por_ano": {a: [round(float(v["sum"]), 2), int(v["count"])] for a, v in por_ano.iterrows()},
            "colunas": ["ano", "data", "nif", "beneficiario", "montante", "finalidade"],
            "linhas": linhas,
            "fonte": "IGF, listas da Lei 64/2013 (dados.gov.pt)",
        }
    return out
