"""Portugal 2030: operações aprovadas em que a câmara é a beneficiária (dados.gov.pt, AD&C)."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

SLUG = "datasets-pt2030-03-lista-de-operacoes-pt2030"


def num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def pt2030(municipios: list[dict], obter, cache: Path) -> dict[str, dict]:
    nifs = {m["nif"] for m in municipios}
    j = obter(f"https://dados.gov.pt/api/1/datasets/{SLUG}/").json()
    rec = next(r for r in j.get("resources", []) if (r.get("format") or "").lower() in ("xlsx", "xls"))
    destino = cache / "pt2030-operacoes.xlsx"
    if not destino.exists() or destino.stat().st_size != (rec.get("filesize") or -1):
        destino.write_bytes(obter(rec["url"], timeout=(15, 600)).content)
    df = pd.read_excel(destino, dtype=str)
    df = df[df["Nif Beneficiário"].isin(nifs)]
    data_ref = str(df["Data"].dropna().iloc[0])[:10] if len(df) else ""
    out: dict[str, dict] = {}
    for nif, g in df.groupby("Nif Beneficiário"):
        ops = []
        for _, d in g.iterrows():
            ops.append([
                re.sub(r"\s+", " ", str(d.get("Nome da Operação") or ""))[:160],
                str(d.get("Designação do Programa") or ""),
                str(d.get("Área Temática") or ""),
                num(d.get("Custo Total Elegível Aprovado")), num(d.get("Fundo Aprovado")), num(d.get("Fundo Pago")),
                str(d.get("Designação do estado da Operação") or ""),
                str(d.get("Data de Conclusão Prevista") or "")[:10].replace("nan", ""),
                str(d.get("Data de Conclusão Efetiva") or "")[:10].replace("nan", ""),
            ])
        ops.sort(key=lambda o: -o[4])
        out[nif] = {"data": data_ref, "operacoes": ops,
                    "colunas": ["operacao", "programa", "area", "custo_elegivel", "fundo_aprovado", "fundo_pago", "estado", "conclusao_prevista", "conclusao_efetiva"]}
    print(f"  PT2030 ({data_ref}): {len(df)} operações de {len(out)} câmaras")
    if not out:
        raise RuntimeError("sem operações PT2030 de câmaras")
    return out
