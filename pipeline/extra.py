"""Junta ao site, por câmara municipal:
- PRR (Estrutura de Missão Recuperar Portugal, via dados.gov.pt): projetos em que a câmara é
  beneficiária final e o total de projetos localizados no concelho.
- INE (fonte DGAL): despesa da câmara por classificação económica, por ano; despesa em ambiente
  e em cultura e desporto.

Corre depois de base_contratos.py (usa site/data/index.json para saber os concelhos e NIF).
Escreve site/data/extra/<NIF>.json.
"""
from __future__ import annotations

import io
import json
import os
import time
import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "site" / "data"
SAIDA = DADOS / "extra"
CACHE = RAIZ / ".cache" / "extra"
ANTERIOR = RAIZ / ".anterior" / "extra"  # última versão publicada (ramo "dados"), para quando uma fonte falha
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


class SemLigacao(RuntimeError):
    """O servidor não aceita ligações (ex.: o INE não responde a partir dos servidores do GitHub)."""


def obter(url, params=None, tentativas=3, **kw):
    """GET com novas tentativas: o INE corta ligações quando recebe pedidos seguidos."""
    so_ligacao = True
    for i in range(tentativas):
        try:
            r = S.get(url, params=params, headers=kw.get("headers"), timeout=kw.get("timeout", (15, 90)))
            if r.status_code < 500:
                return r
            so_ligacao = False
        except (requests.ConnectTimeout, requests.ConnectionError) as e:
            print(f"  tentativa {i + 1} falhou: {type(e).__name__}", flush=True)
        except requests.RequestException as e:
            so_ligacao = False
            print(f"  tentativa {i + 1} falhou: {type(e).__name__}", flush=True)
        time.sleep(3 * (i + 1))
    if so_ligacao:
        raise SemLigacao(f"sem ligação a {url}")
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
    # perc_valor_pago é a taxa de execução do projeto, não a parte do concelho:
    # o pago reparte-se pela mesma percentagem do aprovado.
    loc["pago"] = loc["valor_pago"].fillna(0) * loc["perc_valor_aprovado"] / 100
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


# ---------------- CFP: prazo médio de pagamento, dívida e saldo ----------------
# Apêndice do relatório anual do Conselho de Finanças Públicas sobre a Administração Local
# (dados SISAL/DGAL). Uma linha por município: PMP (dias) 2 anos, rácio da dívida total (%) 2 anos, saldo (M€) 2 anos.
CFP_APENDICES = [
    ("2025", "https://www.cfp.pt/uploads/publicacoes_ficheiros/quadro_sintese_rel_al25%5B1%5D.pdf"),
    ("2024", "https://www.cfp.pt/uploads/publicacoes_ficheiros/quadro_sintese_rel_al24.pdf"),
]
RE_NUM_CFP = r"(\(?-?[\d.,]+\)?|n\.d\.)"
RE_LINHA_CFP = re.compile(r"^([A-ZÀ-Ý][A-ZÀ-Ý' .\-]+(?:\([A-ZÀ-Ý' .\-]+\))?)\s+" + r"\s+".join([RE_NUM_CFP] * 9) + r"\s*$")


def num_cfp(t: str):
    t = t.strip()
    if t == "n.d.":
        return None
    neg = t.startswith("(") or t.startswith("-")
    t = t.strip("()-").replace(".", "").replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


def cfp(municipios: list[dict]) -> dict[str, dict]:
    from pypdf import PdfReader
    print("CFP", flush=True)
    por_nome = {}
    for m in municipios:
        nome = m["nome"]
        base = norm(re.sub(r"\s*\(.*\)$", "", nome))
        regiao = norm(m.get("regiao", ""))
        if "(" in nome:  # nomes repetidos: Calheta (Madeira / Açores), Lagoa (Algarve / Açores)
            chave = base + " (" + ("madeira" if "madeira" in regiao else "acores" if "acores" in regiao else regiao) + ")"
            por_nome[chave] = m["nif"]
        else:
            por_nome[base] = m["nif"]
    ALIAS = {"calheta (sao jorge)": "calheta (acores)", "lagoa (sao miguel)": "lagoa (acores)", "lagoa (faro)": "lagoa (algarve)"}
    out: dict[str, dict] = {}
    for ano_rel, url in CFP_APENDICES:
        try:
            r = obter(url)
            if r.status_code != 200:
                print("  CFP", ano_rel, "estado", r.status_code); continue
            pdf = PdfReader(io.BytesIO(r.content))
        except Exception as e:  # noqa: BLE001
            print("  CFP", ano_rel, "falhou", type(e).__name__, e); continue
        anos = (str(int(ano_rel) - 1), ano_rel)
        vistos, sem = 0, []
        for pag in pdf.pages:
            for linha in (pag.extract_text() or "").splitlines():
                m = RE_LINHA_CFP.match(re.sub(r"\s+", " ", linha.strip()))
                if not m:
                    continue
                nome = norm(m.group(1))
                nome = ALIAS.get(nome, nome)
                nif = por_nome.get(nome) or por_nome.get(re.sub(r"\s*\(.*\)$", "", nome))
                if not nif:
                    sem.append(m.group(1)); continue
                v = [num_cfp(x) for x in m.groups()[1:]]
                d = out.setdefault(nif, {"pmp": {}, "divida": {}, "saldo": {}, "fonte": "CFP, com dados SISAL/DGAL"})
                for i, ano in enumerate(anos):
                    # O relatório mais recente prevalece sobre o anterior para o mesmo ano.
                    if ano not in d["pmp"] or ano_rel == CFP_APENDICES[0][0]:
                        d["pmp"][ano] = v[i]
                        d["divida"][ano] = v[3 + i]
                        d["saldo"][ano] = v[6 + i]
                vistos += 1
        print(f"  CFP {ano_rel}: {vistos} municípios; sem correspondência: {len(sem)} {sem[:10]}")
    if not out:
        raise RuntimeError("sem dados do CFP")
    return out


# ---------------- Anuário Financeiro (OCC) e subvenções (IGF) ----------------
def anuario_fonte(municipios: list[dict]) -> dict[str, dict]:
    import anuario as an
    print("Anuário", flush=True)
    out: dict[str, dict] = {}
    for ano, url in an.ANUARIOS:
        destino = CACHE / f"anuario-{ano}.pdf"
        CACHE.mkdir(parents=True, exist_ok=True)
        if not destino.exists():
            r = obter(url, timeout=(15, 300))
            if r.status_code != 200 or r.content[:4] != b"%PDF":
                print("  anuário", ano, "estado", r.status_code); continue
            destino.write_bytes(r.content)
        res = an.ler(destino.read_bytes(), municipios)
        for nif, v in res.items():
            out[nif] = {"ano": ano, **v}
        print(f"  anuário {ano}: anexo {sum(1 for v in res.values() if 'anexo' in v)}, rankings {sum(1 for v in res.values() if v.get('rankings'))}")
    if not out:
        raise RuntimeError("sem anuário")
    comparar_anuario(out)
    return out


def comparar_anuario(out: dict[str, dict]) -> None:
    """Indicadores por habitante e comparação com as câmaras da mesma dimensão (P, M, G)."""
    def ind(a: dict) -> dict:
        hab = a.get("habitantes") or 0
        if hab <= 0:
            return {}
        r = {}
        if a.get("divida_financiamentos") is not None and a.get("divida_outras") is not None:
            r["divida_hab"] = (a["divida_financiamentos"] + a["divida_outras"]) / hab
        if a.get("trabalhadores") is not None:
            r["trab_1000"] = a["trabalhadores"] / hab * 1000
        if a.get("indice_divida_total") is not None:
            r["indice_divida"] = a["indice_divida_total"]
        if a.get("resultado_liquido") is not None:
            r["resultado_hab"] = a["resultado_liquido"] / hab
        return r
    grupos: dict[str, list] = {}
    for nif, v in out.items():
        a = v.get("anexo")
        if a and a.get("dimensao"):
            v["indicadores"] = ind(a)
            grupos.setdefault(a["dimensao"], []).append(nif)
    for dim, nifs in grupos.items():
        for nif in nifs:
            meu = out[nif]["indicadores"]
            comp = {}
            for k, x in meu.items():
                vals = sorted(out[n]["indicadores"][k] for n in nifs if k in out[n]["indicadores"])
                m = len(vals)
                med = vals[m // 2] if m % 2 else (vals[m // 2 - 1] + vals[m // 2]) / 2
                acima = sum(1 for y in vals if y > x)
                comp[k] = {"mediana": med, "pos": acima + 1, "n": m}
            out[nif]["grupo"] = {"dimensao": dim, "n": len(nifs), "comp": comp}


def subvencoes_fonte(municipios: list[dict]) -> dict[str, dict]:
    import subvencoes as sv
    print("Subvenções", flush=True)
    return sv.subvencoes(municipios, obter, CACHE)


def tcontas_fonte(municipios: list[dict]) -> dict[str, dict]:
    import tcontas as tc
    print("Tribunal de Contas", flush=True)
    return tc.tcontas(municipios, obter)


def anuncios_fonte(municipios: list[dict]) -> dict[str, dict]:
    import anuncios as an
    print("Anúncios do BASE", flush=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    return an.anuncios(municipios, obter, CACHE)


def pt2030_fonte(municipios: list[dict]) -> dict[str, dict]:
    import pt2030 as pt
    print("Portugal 2030", flush=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    return pt.pt2030(municipios, obter, CACHE)


# ---------------- INE ----------------
def ine_meta(cod: str) -> dict:
    try:
        j = obter("https://www.ine.pt/ine/json_indicador/pindicaMeta.jsp", {"varcd": cod, "lang": "PT"}).json()
        j = j[0] if isinstance(j, list) else j
        return j
    except SemLigacao:
        raise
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
        except SemLigacao:
            if not dados:
                raise
            continue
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
    out = {m["nif"]: {"economica": {}, "ambiente": {}, "unidade": "euro"} for m in municipios}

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
    if not vistos:
        raise RuntimeError("o INE não devolveu dados de nenhuma câmara")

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
    anteriores = {}
    if ANTERIOR.is_dir():
        for fp in ANTERIOR.glob("*.json"):
            try:
                anteriores[fp.stem] = json.loads(fp.read_text())
            except ValueError:
                pass
    print(f"versão anterior: {len(anteriores)} ficheiros")
    hoje = time.strftime("%Y-%m-%d")
    so = set(filter(None, os.environ.get("FONTES", "").split(",")))  # só estas fontes (o resto fica como está)
    if so:
        # Juntar ao que já foi escrito neste run (ou, se não houver, à versão publicada).
        for nif, doc in resultado.items():
            fp = SAIDA / f"{nif}.json"
            base = json.loads(fp.read_text()) if fp.exists() else anteriores.get(nif)
            if base:
                doc.update({k: v for k, v in base.items() if k not in so and k != "datas"})
                doc["datas"] = {k: v for k, v in (base.get("datas") or {}).items() if k not in so}
    for nome, f in (("prr", prr), ("cfp", cfp), ("anuario", anuario_fonte), ("subvencoes", subvencoes_fonte),
                    ("tcontas", tcontas_fonte), ("anuncios", anuncios_fonte), ("pt2030", pt2030_fonte), ("ine", ine)):
        if so and nome not in so:
            continue
        try:
            for nif, v in f(municipios).items():
                resultado[nif][nome] = v
                resultado[nif].setdefault("datas", {})[nome] = hoje
        except Exception as e:  # noqa: BLE001 - uma fonte em baixo não deve parar as outras
            print(f"ERRO em {nome}: {type(e).__name__}: {e}", file=sys.stderr)
            # Manter os últimos dados bons desta fonte, com a data em que foram obtidos.
            n = 0
            for nif, doc in resultado.items():
                ant = anteriores.get(nif, {})
                if ant.get(nome) and (nome != "ine" or ant[nome].get("economica")):
                    doc[nome] = ant[nome]
                    if nome == "ine" and ant[nome].get("unidade") != "euro":
                        # Versões antigas guardavam milhares de euros.
                        for anod in ant[nome].get("economica", {}).values():
                            for v in anod.values():
                                v[1] = v[1] * 1000
                        for anod in ant[nome].get("ambiente", {}).values():
                            for k in anod:
                                anod[k] = anod[k] * 1000
                        ant[nome]["unidade"] = "euro"
                    doc.setdefault("datas", {})[nome] = ant.get("datas", {}).get(nome, "")
                    n += 1
            print(f"  {nome}: mantidos os dados anteriores de {n} câmaras")
    for nif, doc in resultado.items():
        (SAIDA / f"{nif}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    pen = resultado.get("501073663")
    if pen:
        print("Penafiel PRR território:", json.dumps(pen.get("prr", {}).get("territorio"), ensure_ascii=False)[:1500])
        print("Penafiel CFP:", json.dumps(pen.get("cfp"), ensure_ascii=False))
        print("Penafiel anuário:", json.dumps(pen.get("anuario"), ensure_ascii=False)[:1500])
        sv = pen.get("subvencoes") or {}
        print("Penafiel subvenções:", json.dumps(sv.get("por_ano"), ensure_ascii=False), json.dumps(sv.get("linhas", [])[:5], ensure_ascii=False))
        print("Penafiel INE:", json.dumps(pen.get("ine"), ensure_ascii=False)[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
