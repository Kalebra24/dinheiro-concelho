"""Junta ao site, por câmara municipal:
- PRR (Estrutura de Missão Recuperar Portugal, via dados.gov.pt): projetos em que a câmara é
  beneficiária final e o total de projetos localizados no concelho.
- INE (fonte DGAL): despesa da câmara por classificação económica, por ano; despesa em ambiente
  e em cultura e desporto.

Corre depois de base_contratos.py (usa site/data/index.json para saber os concelhos e NIF).
Escreve site/data/extra/<NIF>.json.
"""
from __future__ import annotations

import json
import time
import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd
import requests

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "site" / "data"
SAIDA = DADOS / "extra"
CACHE = RAIZ / ".cache" / "extra"
UA = {"User-Agent": "dinheiro-concelho/0.1 (dados abertos)"}
S = requests.Session(); S.headers.update(UA)

PRR_DATASETS = {
    "projetos": "dataset-estrutura-de-missao-prr-projetos-2",
    "entidades": "dataset-estrutura-de-missao-prr-entidades-1",
    "localizacoes": "dataset-estrutura-de-missao-prr-localizacoes-1",
}
INE_ECON = "0013909"      # Despesas (€) das câmaras municipais por classificador económico (DGAL)
INE_AMBIENTE = "0012078"  # Despesas em ambiente (€) dos municípios
INE_ANOS = range(2019, time.localtime().tm_year + 1)
ALIAS_CONCELHOS = {"vila da praia da vitoria": "praia da vitoria"}


def obter(url, params=None, tentativas=3, **kw):
    """GET com novas tentativas: o INE corta ligações quando recebe pedidos seguidos."""
    for i in range(tentativas):
        try:
            r = S.get(url, params=params, timeout=kw.get("timeout", 60))
            if r.status_code < 500:
                return r
        except requests.RequestException as e:
            print(f"  tentativa {i + 1} falhou: {type(e).__name__}")
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"sem resposta de {url}")


def limpo(v) -> str:
    if v is None or (isinstance(v, float) and v != v):
        return ""
    return re.sub(r'^[\s"“”]+|[\s"“”]+$', "", str(v))


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().lower()


def num(v) -> float:
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return 0.0


# ---------------- PRR ----------------
def recurso_xlsx(slug: str) -> pd.DataFrame:
    r = S.get(f"https://dados.gov.pt/api/1/datasets/{slug}/", timeout=60)
    r.raise_for_status()
    recs = [x for x in r.json().get("resources", []) if (x.get("format") or "").lower() in ("xlsx", "csv")]
    recs.sort(key=lambda x: x.get("last_modified") or "", reverse=True)
    rec = recs[0]
    CACHE.mkdir(parents=True, exist_ok=True)
    destino = CACHE / f"{slug}-{rec['id']}.{rec['format'].lower()}"
    if not destino.exists():
        print(f"  a descarregar {rec.get('title')}", flush=True)
        destino.write_bytes(S.get(rec["url"], timeout=600).content)
    if destino.suffix == ".csv":
        return pd.read_csv(destino, dtype=str, sep=None, engine="python")
    return pd.read_excel(destino, dtype=str)


def prr(municipios: list[dict]) -> dict[str, dict]:
    print("PRR", flush=True)
    proj = recurso_xlsx(PRR_DATASETS["projetos"])
    ent = recurso_xlsx(PRR_DATASETS["entidades"])
    loc = recurso_xlsx(PRR_DATASETS["localizacoes"])
    print("  projetos", proj.shape, "entidades", ent.shape, "localizações", loc.shape)
    proj = proj.drop_duplicates("cd_projeto").set_index("cd_projeto")
    for c in ("valor_aprovado", "valor_pago"):
        proj[c] = proj[c].map(num)

    nifs = {m["nif"] for m in municipios}
    por_nome = {norm(re.sub(r"\s*\(.*\)$", "", m["nome"])): m["nif"] for m in municipios}
    out: dict[str, dict] = {m["nif"]: {"camara": [], "territorio": {}} for m in municipios}

    # 1. Projetos em que a câmara é beneficiária final.
    benef = ent[ent["nif_entidade"].isin(nifs) & ent["papel_entidade"].str.contains("Final", na=False)]
    for linha in benef.itertuples(index=False):
        p = proj.loc[linha.cd_projeto] if linha.cd_projeto in proj.index else None
        out[linha.nif_entidade]["camara"].append({
            "codigo": linha.cd_projeto,
            "projeto": limpo(p["ds_projeto"]) if p is not None else "",
            "contratado": num(linha.valor_contratado),
            "pago": num(linha.valor_pago),
            "inicio": limpo(p["dt_inicio"])[:10] if p is not None else "",
            "conclusao_prevista": limpo(p["dt_prevista_conclusao"])[:10] if p is not None else "",
            "conclusao_efetiva": limpo(p["dt_efetiva_conclusao"])[:10] if p is not None else "",
            "investimento": limpo(p["cd_investimento"]) if p is not None else "",
        })
    for o in out.values():
        o["camara"].sort(key=lambda x: -x["contratado"])

    # 2. Tudo o que o PRR financia no território do concelho (repartido pela % de cada local).
    loc["perc_valor_aprovado"] = loc["perc_valor_aprovado"].map(num)
    loc["perc_valor_pago"] = loc["perc_valor_pago"].map(num)
    loc["nif"] = loc["ds_concelho"].map(lambda n: por_nome.get(ALIAS_CONCELHOS.get(norm(n), norm(n))))
    sem = loc[loc["nif"].isna()]["ds_concelho"].dropna().unique()
    print("  concelhos do PRR sem correspondência:", len(sem), list(sem)[:15])
    loc = loc.dropna(subset=["nif"]).join(proj[["valor_aprovado", "valor_pago", "cd_investimento"]], on="cd_projeto")
    loc["aprovado"] = loc["valor_aprovado"].fillna(0) * loc["perc_valor_aprovado"] / 100
    loc["pago"] = loc["valor_pago"].fillna(0) * loc["perc_valor_pago"] / 100
    amostra = loc[loc["nif"] == "501073663"].sort_values("pago", ascending=False).head(6)
    print("  Penafiel, maiores pagos no território:")
    print(amostra[["cd_projeto", "valor_aprovado", "valor_pago", "perc_valor_aprovado", "perc_valor_pago", "aprovado", "pago"]].to_string())
    print("  perc_valor_pago: max", loc["perc_valor_pago"].max(), "perc_valor_aprovado: max", loc["perc_valor_aprovado"].max())
    loc["componente"] = loc["cd_investimento"].fillna("").str.extract(r"^(C\d+)", expand=False).fillna("Outros")
    for nif, g in loc.groupby("nif"):
        comp = g.groupby("componente")[["aprovado", "pago"]].sum().sort_values("aprovado", ascending=False)
        out[nif]["territorio"] = {
            "projetos": int(g["cd_projeto"].nunique()),
            "aprovado": round(g["aprovado"].sum(), 2),
            "pago": round(g["pago"].sum(), 2),
            "por_componente": [[k, round(v.aprovado, 2), round(v.pago, 2)] for k, v in comp.iterrows()],
        }
    return out


# ---------------- INE ----------------
def ine_meta(cod: str) -> dict:
    try:
        j = obter("https://www.ine.pt/ine/json_indicador/pindicaMeta.jsp", {"varcd": cod, "lang": "PT"}).json()
        j = j[0] if isinstance(j, list) else j
        return j
    except Exception as e:  # noqa: BLE001
        print("  meta falhou", cod, e)
        return {}


def ine_anos(cod: str) -> dict[str, list]:
    dados = {}
    inicio = time.time()
    for ano in INE_ANOS:
        if time.time() - inicio > 600:  # o INE às vezes fica lento: não prender a publicação
            print(f"  INE {cod}: parado por tempo no ano {ano}")
            break
        time.sleep(1)
        try:
            r = obter("https://www.ine.pt/ine/json_indicador/pindica.jsp",
                      {"op": "2", "varcd": cod, "Dim1": f"S7A{ano}", "lang": "PT"})
            j = r.json(); j = j[0] if isinstance(j, list) else j
        except (ValueError, RuntimeError):
            continue
        for a, regs in (j.get("Dados") or {}).items():
            dados[a] = regs
    print(f"  INE {cod}: anos {sorted(dados)}")
    return dados


def escala(meta: dict) -> float:
    # O INE indica a potência de 10 dos valores (3 = milhares de euros).
    try:
        p = int(str(meta.get("Potencia10", "0")).strip() or 0)
        if p:
            return float(10 ** p)
    except ValueError:
        pass
    txt = norm(json.dumps(meta, ensure_ascii=False))
    if "milhares de euros" in txt or "milhares" in txt and "euro" in txt:
        return 1000.0
    if "milhoes de euros" in txt:
        return 1e6
    return 1.0


def ine(municipios: list[dict]) -> dict[str, dict]:
    print("INE", flush=True)
    por_nome = {norm(re.sub(r"\s*\(.*\)$", "", m["nome"])): m["nif"] for m in municipios}
    out = {m["nif"]: {"economica": {}, "ambiente": {}} for m in municipios}

    meta = ine_meta(INE_ECON)
    print("  meta económica:", json.dumps(meta, ensure_ascii=False)[:1500])
    f = escala(meta)
    print("  fator de escala:", f)
    vistos = set()
    for ano, regs in ine_anos(INE_ECON).items():
        for x in regs:
            if len(str(x.get("geocod", ""))) != 7:  # só municípios
                continue
            nif = por_nome.get(norm(x.get("geodsg", "")))
            if not nif:
                continue
            vistos.add(nif)
            out[nif]["economica"].setdefault(ano, {})[x.get("dim_3")] = [x.get("dim_3_t"), num(x.get("valor")) * f]
    print(f"  económica: {len(vistos)} câmaras com dados")

    meta_a = ine_meta(INE_AMBIENTE)
    fa = escala(meta_a)
    print("  meta ambiente:", json.dumps(meta_a, ensure_ascii=False)[:600], "fator", fa)
    amostra = True
    for ano, regs in ine_anos(INE_AMBIENTE).items():
        for x in regs:
            if len(str(x.get("geocod", ""))) != 7:
                continue
            nif = por_nome.get(norm(x.get("geodsg", "")))
            if not nif:
                continue
            if amostra:
                print("  exemplo ambiente:", x); amostra = False
            # Guardar só o total económico por domínio de ambiente.
            econ = norm(x.get("dim_3_t", ""))
            if econ not in ("total", "despesas", "despesa total"):
                continue
            out[nif]["ambiente"].setdefault(ano, {})[x.get("dim_4_t", "Total")] = num(x.get("valor")) * fa
    return out


def main() -> int:
    indice = json.loads((DADOS / "index.json").read_text())
    municipios = indice["municipios"]
    SAIDA.mkdir(parents=True, exist_ok=True)
    resultado = {m["nif"]: {"nif": m["nif"], "nome": m["nome"]} for m in municipios}
    for nome, f in (("prr", prr), ("ine", ine)):
        try:
            for nif, v in f(municipios).items():
                resultado[nif][nome] = v
        except Exception as e:  # noqa: BLE001 - uma fonte em baixo não deve parar as outras
            print(f"ERRO em {nome}: {type(e).__name__}: {e}", file=sys.stderr)
    for nif, doc in resultado.items():
        (SAIDA / f"{nif}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    pen = resultado.get("501073663")
    if pen:
        print("Penafiel PRR território:", json.dumps(pen.get("prr", {}).get("territorio"), ensure_ascii=False)[:1500])
        print("Penafiel INE:", json.dumps(pen.get("ine"), ensure_ascii=False)[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
