"""Sonda 12: anúncios do BASE, lista de operações PT2030 e Diário da República (dados.gov.pt)."""
import io, json, requests, pandas as pd
H = {"User-Agent": "dinheiro-concelho/0.1 (dados abertos)"}
def ds(slug):
    j = requests.get(f"https://dados.gov.pt/api/1/datasets/{slug}/", headers=H, timeout=60).json()
    print("==", slug, j.get("title"), "|", (j.get("last_modified") or "")[:10])
    for r in j.get("resources", []):
        print("   ", r.get("title"), r.get("format"), r.get("filesize"), r.get("url"))
    return j.get("resources", [])
def amostra(url, n=4):
    c = requests.get(url, headers=H, timeout=(15, 600)).content
    print("   bytes", len(c))
    try:
        if url.lower().endswith(".csv"):
            for sep in (";", ","):
                for enc in ("utf-8-sig", "latin-1"):
                    try:
                        df = pd.read_csv(io.BytesIO(c), sep=sep, encoding=enc, nrows=2000, dtype=str)
                        if df.shape[1] > 3: raise StopIteration
                    except StopIteration: raise
                    except Exception: pass
        else:
            df = pd.read_excel(io.BytesIO(c), nrows=2000, dtype=str)
    except StopIteration:
        pass
    print("   colunas", list(df.columns))
    for _, r in df.head(n).iterrows():
        print("   ", json.dumps({k: str(v)[:120] for k, v in r.items()}, ensure_ascii=False)[:2500])
    return df
an = ds("contratos-publicos-portal-base-impic-anuncios-de-2012-a-2026")
x = [r for r in an if "2025" in (r.get("title") or "") or "2025" in (r.get("url") or "")]
if x: amostra(x[0]["url"])
pt = ds("datasets-pt2030-03-lista-de-operacoes-pt2030")
if pt: amostra(pt[0]["url"])
for q in ("diario da republica", "procedimento concursal autarquias", "transparencia autarquicas"):
    j = requests.get("https://dados.gov.pt/api/1/datasets/", params={"q": q, "page_size": 8}, headers=H, timeout=60).json()
    print("?", q, [(d["slug"], d["title"]) for d in j.get("data", [])])
