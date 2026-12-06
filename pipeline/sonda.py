"""Sonda: que dados de contas municipais (pago, dívidas, prazos) estão disponíveis em ficheiro."""
import io, json, requests
import pandas as pd

S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0 (dinheiro-concelho; dados abertos)"

def ver_xlsx(url):
    print("\n==", url)
    try:
        r = S.get(url, timeout=60); print("estado", r.status_code, len(r.content))
        xl = pd.ExcelFile(io.BytesIO(r.content))
        for nome in xl.sheet_names:
            df = xl.parse(nome, header=None)
            txt = df.astype(str).to_string(max_rows=6, max_cols=10)[:900]
            tem = "Penafiel" in df.astype(str).values
            print(f"-- folha {nome!r} {df.shape} Penafiel={tem}\n{txt}")
    except Exception as e:
        print("ERRO", type(e).__name__, e)

def ver_pdf(url):
    print("\n==", url)
    try:
        from pypdf import PdfReader
        r = S.get(url, timeout=60); print("estado", r.status_code, len(r.content))
        pdf = PdfReader(io.BytesIO(r.content)); print("páginas", len(pdf.pages))
        for i, p in enumerate(pdf.pages):
            t = p.extract_text() or ""
            if i < 2 or "Penafiel" in t:
                linhas = [l for l in t.splitlines() if "Penafiel" in l or i < 2]
                print(f"-- pág {i+1}:", "\n".join(linhas[:25])[:1500])
    except Exception as e:
        print("ERRO", type(e).__name__, e)

ver_xlsx("https://www.cfp.pt/uploads/publicacoes_ficheiros/cfp-rel-06-2026%5B1%5D.xlsx")
ver_pdf("https://www.cfp.pt/uploads/publicacoes_ficheiros/quadro_sintese_rel_al25%5B1%5D.pdf")

print("\n== dados.gov.pt")
for q in ["prazo medio de pagamento", "pagamentos em atraso", "divida municipios", "anuario financeiro municipios", "lei 64/2013 subvencoes", "tribunal de contas visto"]:
    try:
        j = S.get("https://dados.gov.pt/api/1/datasets/", params={"q": q, "page_size": 6}, timeout=60).json()
        print(f"-- {q}: {j.get('total')}")
        for d in j.get("data", []):
            fmts = sorted({(r.get('format') or '').lower() for r in d.get('resources', [])})
            print("   ", d.get("slug"), "|", (d.get("organization") or {}).get("name"), "|", fmts, "|", (d.get("last_update") or "")[:10])
    except Exception as e:
        print("ERRO", q, e)
