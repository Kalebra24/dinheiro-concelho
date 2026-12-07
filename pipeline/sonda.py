"""Sonda 2: estrutura do Anuário Financeiro (OCC) e das listas de subvenções (IGF)."""
import io, json, re, unicodedata, requests
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
def norm(t): return unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().lower().strip()
nomes = [norm(re.sub(r"\s*\(.*\)$", "", m["nome"])) for m in json.load(open("site/data/index.json"))["municipios"]]
from pypdf import PdfReader
pdf = PdfReader(io.BytesIO(S.get("https://www.occ.pt/sites/default/files/public/2026-11/DIG_anuario2025_capa.pdf", timeout=180).content))
print("páginas", len(pdf.pages))
for i in list(range(321, 366)) + list(range(366, 451, 3)):
    t = pdf.pages[i].extract_text() or ""
    ls = [l.strip() for l in t.splitlines() if l.strip()]
    n = sum(1 for l in ls if any(norm(l).find(" " + x + " ") >= 0 or norm(l).startswith(x + " ") for x in nomes))
    print(f"--- p{i+1} linhas={len(ls)} com_municipio={n}")
    for l in ls[:5]: print("   ", l[:200])
    for l in [l for l in ls if "Penafiel" in l][:2]: print("   PEN", l[:220])
    if i in (334, 342, 343, 421): 
        for l in ls[5:25]: print("   +", l[:200])

print("\n== IGF")
j = S.get("https://dados.gov.pt/api/1/datasets/listas-de-subvencoes-e-beneficios-publicos-e-de-doacoes-ano-2025/", timeout=60).json()
for r in j.get("resources", []):
    print("  ", r.get("title"), r.get("format"), r.get("filesize"), r.get("url"))
import pandas as pd
for r in j.get("resources", [])[:2]:
    try:
        c = S.get(r["url"], timeout=300).content
        xl = pd.ExcelFile(io.BytesIO(c), engine="odf")
        for sh in xl.sheet_names[:4]:
            df = pd.read_excel(xl, sh, header=None, nrows=12)
            print(f"-- {r.get('title')} / {sh}\n", df.to_string(max_cols=14)[:2500])
    except Exception as e:
        print("ERRO", type(e).__name__, e)
