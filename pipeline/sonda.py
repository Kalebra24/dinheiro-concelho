"""Explora fontes de dados (corre no GitHub Actions, onde a rede chega a estes sites)."""
import io, json, re
import requests
import pandas as pd

UA = {"User-Agent": "dinheiro-concelho/0.1 (dados abertos)"}
S = requests.Session(); S.headers.update(UA)
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 60); pd.set_option("display.max_colwidth", 60)


def tit(t): print(f"\n===== {t} =====", flush=True)


def tentar(f, *a, **k):
    try:
        f(*a, **k)
    except Exception as e:
        print("  ERRO:", type(e).__name__, str(e)[:300])


def dados_gov(q):
    r = S.get("https://dados.gov.pt/api/1/datasets/", params={"q": q, "page_size": 15}, timeout=60)
    for d in r.json().get("data", []):
        org = (d.get("organization") or {}).get("name", "")
        print(f"- [{org}] {d.get('title')} | slug={d.get('slug')} | {d.get('last_update', '')[:10]}")
        for x in d.get("resources", [])[:3]:
            print("     ", x.get("format"), x.get("url"))


def ficheiro(url, procurar=("501073663", "Penafiel")):
    r = S.get(url, timeout=300, allow_redirects=True)
    print("  url final:", r.url, "status", r.status_code, "bytes", len(r.content), "tipo", r.headers.get("content-type"))
    nome = r.url.lower()
    if nome.endswith(".csv") or "csv" in (r.headers.get("content-type") or ""):
        for sep in (";", ","):
            df = pd.read_csv(io.BytesIO(r.content), sep=sep, dtype=str, encoding_errors="replace")
            if df.shape[1] > 3:
                break
    elif nome.endswith(".json"):
        j = r.json(); print("  json:", str(j)[:800]); return
    else:
        xl = pd.ExcelFile(io.BytesIO(r.content))
        print("  folhas:", xl.sheet_names)
        df = xl.parse(xl.sheet_names[0], dtype=str)
    print("  forma:", df.shape)
    print("  colunas:", list(df.columns))
    print(df.head(3).T.to_string()[:3000])
    texto = df.astype(str).agg(" | ".join, axis=1)
    for p in procurar:
        m = df[texto.str.contains(p, regex=False)]
        print(f"  linhas com {p}: {len(m)}")
        if len(m):
            print(m.head(4).T.to_string()[:3000])


def ine(cod, extra=None):
    params = {"op": "2", "varcd": cod, "lang": "PT"}
    params.update(extra or {})
    r = S.get("https://www.ine.pt/ine/json_indicador/pindica.jsp", params=params, timeout=120)
    j = r.json(); j = j[0] if isinstance(j, list) else j
    print("  ", {k: v for k, v in j.items() if k in ("IndicadorDsg", "UltimoPref", "Sucesso")})
    dados = j.get("Dados", {})
    for ano in sorted(dados):
        pen = [x for x in dados[ano] if x.get("geodsg") == "Penafiel"]
        print("   ano", ano, "registos", len(dados[ano]), "Penafiel:", [(x.get("dim_3_t"), x.get("valor")) for x in pen][:20])


tit("PRR: listagem de projetos (Estrutura de Missão)")
tentar(ficheiro, "https://dados.gov.pt/s/resources/dataset-estrutura-de-missao-prr-projetos-2/20261204-174326-ac8c428c/listagem-de-projetos-prr-20261204.xlsx")
for rid in ["04691670-dca3-42f1-8730-a1f42e0b7e7e", "55c1048f-41c8-46cf-a201-9f4184d53b1c", "8f4746e3-9867-43a0-87d1-f8ff7c833040"]:
    tit(f"recurso dados.gov.pt {rid} (ligado no portal da transparência)")
    tentar(ficheiro, f"https://dados.gov.pt/api/1/datasets/r/{rid}")
tit("dados.gov.pt: mais pesquisas")
for q in ["despesas camaras municipais", "despesas municipios cultura desporto", "despesas municipios educacao", "PRR beneficiarios pagamentos", "PRR"]:
    print(f"\n-- q={q}"); tentar(dados_gov, q)
tit("INE 0013909 por ano")
for ano in range(2019, 2026):
    tentar(ine, "0013909", {"Dim1": f"S7A{ano}"})
tit("INE 0012078 (ambiente)")
tentar(ine, "0012078", {"Dim1": "S7A2023"})
tit("DGAL")
for u in ["https://portalautarquico.dgal.gov.pt/pt-PT/financas-locais/", "https://portalautarquico.dgal.gov.pt/"]:
    try:
        r = S.get(u, timeout=60)
        print(u, r.status_code, len(r.text))
        print(sorted(set(re.findall(r'href="([^"]*(?:financ|orcament|execu|dados|siial|indicador|contas)[^"]*)"', r.text, re.I)))[:60])
    except Exception as e:
        print(u, "ERRO", str(e)[:200])
