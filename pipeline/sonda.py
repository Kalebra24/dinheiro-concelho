"""Sonda 3: detalhe do Anuário (anexos), colunas das subvenções (IGF) e listas do Tribunal de Contas."""
import io, json, re, unicodedata, requests
import pandas as pd
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
from pypdf import PdfReader
pdf = PdfReader(io.BytesIO(S.get("https://www.occ.pt/sites/default/files/public/2026-11/DIG_anuario2025_capa.pdf", timeout=180).content))
def txt(i): return pdf.pages[i].extract_text() or ""
print("== Anexo I, p360"); print(txt(359)[:2500])
print("== p344 (Figura 2)"); print(txt(343)[:1500])
for i in range(373, 451):
    t = txt(i)
    if "Penafiel" in t:
        print(f"== Anexo II p{i+1}"); print(t[:5000]); break
for modo in ["layout"]:
    try:
        print("== Anexo II p%d (layout)" % (i+1)); print(pdf.pages[i].extract_text(extraction_mode="layout")[:6000])
    except Exception as e: print("layout falhou", e)

print("\n== IGF")
c = S.get("https://dados.gov.pt/s/resources/listas-de-subvencoes-e-beneficios-publicos-e-de-doacoes-ano-2025/20260303-144821/registos.subvencoes.ano.2025.ods", timeout=300).content
df = pd.read_excel(io.BytesIO(c), engine="odf", header=None)
print("forma", df.shape)
for k in range(0, 12): print(k, [str(x)[:40] for x in df.iloc[k].tolist() if str(x) != "nan"][:20])
pen = df[df.apply(lambda r: r.astype(str).str.contains("501073663|Penafiel", case=False).any(), axis=1)]
print("Penafiel linhas:", len(pen)); print(pen.head(8).to_string()[:3000])

print("\n== Tribunal de Contas")
base = "https://www.tcontas.pt"
r = S.get(base + "/pt-pt/ProdutosTC/Relatorios/RelatoriosAuditoria/Pages/Anos.aspx", timeout=60)
ls = sorted(set(re.findall(r'href="([^"#]+)"', r.text))); print([l for l in ls if re.search(r"20\d\d|ano", l, re.I)][:30])
for u in ["/pt-pt/ProdutosTC/Relatorios/RelatoriosAuditoria/Pages/RelatoriosAuditoria-2026.aspx", "/pt-pt/ProdutosTC/acordaos/1sss/Paginas/acordaos-1ss.aspx"]:
    r = S.get(base + u, timeout=60); print(u, r.status_code, len(r.text))
    t = re.sub(r"<[^>]+>", " ", r.text); t = re.sub(r"\s+", " ", t)
    for m in re.finditer(r"[^.]{0,120}(Munic[ií]pio|C[aâ]mara Municipal)[^.]{0,160}", t): print("   ", m.group(0)[:280])
    print("   pdfs:", [l for l in set(re.findall(r'href="([^"#]+\.pdf)"', r.text))][:10])
