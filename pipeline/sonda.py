"""Sonda: Anuário Financeiro dos Municípios (OCC), Tribunal de Contas e subvenções da Lei 64/2013 (IGF)."""
import io, re, requests
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"

def get(url, **kw):
    try:
        r = S.get(url, timeout=120, **kw); print(f"  {r.status_code} {len(r.content)} {r.headers.get('content-type','')[:40]} {url}"); return r
    except Exception as e:
        print("  ERRO", type(e).__name__, url); return None

def links(r, padrao=None, n=60):
    if not r: return []
    ls = sorted(set(re.findall(r'href="([^"#]+)"', r.text)))
    if padrao: ls = [l for l in ls if re.search(padrao, l, re.I)]
    for l in ls[:n]: print("    ->", l)
    return ls

print("== OCC anuário")
r = get("https://www.occ.pt/sites/default/files/public/2026-11/DIG_anuario2025_capa.pdf")
if r is not None and r.ok and r.content[:4] == b"%PDF":
    open("/tmp/anuario.pdf", "wb").write(r.content)
    from pypdf import PdfReader
    pdf = PdfReader(io.BytesIO(r.content)); print("  páginas", len(pdf.pages))
    for i, p in enumerate(pdf.pages):
        t = p.extract_text() or ""
        linhas = [l.strip() for l in t.splitlines() if l.strip()]
        tit = " | ".join(linhas[:3])[:160]
        pen = [l for l in linhas if "Penafiel" in l or "PENAFIEL" in l]
        if re.search(r"ranking|quadro|tabela|indicador", tit, re.I) or pen:
            print(f"  p{i+1}: {tit}")
            for l in pen[:3]: print(f"      PEN: {l[:200]}")
else:
    r2 = get("https://occ.pt/pt-pt/noticias/apresentado-anuario-financeiro-dos-municipios-portugueses-2025"); links(r2, r"\.(pdf|xlsx?)")

print("\n== Tribunal de Contas")
for u in ["https://www.tcontas.pt/pt-pt/ProdutosTC/Relatorios/Pages/default.aspx",
          "https://www.tcontas.pt/pt-pt/ProdutosTC/Relatorios/RelatoriosAuditoria/Pages/default.aspx",
          "https://www.tcontas.pt/pt-pt/ProdutosTC/acordaos/1sss/Pages/default.aspx",
          "https://www.tcontas.pt/pt-pt/Pages/homepage.aspx", "https://www.tcontas.pt/"]:
    r = get(u); links(r, r"relat|acord|pesquis|\.pdf|\.xls", 40)
r = get("https://www.tcontas.pt/_api/search/query", params={"querytext": "'Penafiel'", "rowlimit": "20"}, headers={"Accept": "application/json;odata=nometadata"})
if r is not None: print("   ", r.text[:1500])

print("\n== IGF subvenções")
for u in ["https://www.igf.gov.pt/", "https://www.igf.gov.pt/deveres-de-comunicacao/subvencoes-publicas", "https://www.igf.gov.pt/subvencoes-publicas"]:
    r = get(u); links(r, r"subven|xls|csv|pdf|publicit", 60)

print("\n== dados.gov.pt")
for q in ["subvencoes publicas", "subvencoes lei 64/2013", "tribunal de contas"]:
    try:
        j = S.get("https://dados.gov.pt/api/1/datasets/", params={"q": q, "page_size": 8}, timeout=60).json()
        print(f"-- {q}: {j.get('total')}")
        for d in j.get("data", []):
            print("   ", d.get("slug"), "|", (d.get("organization") or {}).get("name"), "|", sorted({(x.get('format') or '').lower() for x in d.get('resources', [])}), "|", (d.get("last_update") or "")[:10])
    except Exception as e:
        print("ERRO", q, e)
