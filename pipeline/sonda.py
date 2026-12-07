"""Sonda 6: nomes das ilhas no anuário e Tribunal de Contas."""
import io, re, sys
from pathlib import Path
import requests
sys.path.insert(0, "pipeline")
H = {"User-Agent": "Mozilla/5.0 (dinheiro-concelho; dados abertos)"}

def anuario_ilhas():
    import anuario as an, pdfplumber
    url = an.ANUARIOS[0][1]
    pdf = requests.get(url, headers=H, timeout=(15, 300)).content
    with pdfplumber.open(io.BytesIO(pdf)) as p:
        for i, page in enumerate(p.pages):
            for l in an.linhas_com_palavras(page):
                t = " ".join(l)
                if re.search(r"Calheta|Lagoa", t):
                    print("  p", i, repr(t[:160]))

def tc():
    base = "https://www.tcontas.pt"
    urls = [
        "/pt-pt/ProdutosTC/Relatorios/RelatoriosAuditoria/_api/web/lists?$select=Title,ItemCount,Id",
        "/pt-pt/ProdutosTC/acordaos/1sss/_api/web/lists?$select=Title,ItemCount,Id",
        "/pt-pt/ProdutosTC/_api/web/lists?$select=Title,ItemCount,Id",
        "/pt-pt/_api/web/lists?$select=Title,ItemCount,Id",
        "/pt-pt/ProdutosTC/Relatorios/RelatoriosAuditoria/Pages/RelatoriosAuditoria-2025.aspx",
        "/pt-pt/ProdutosTC/Relatorios/RelatoriosAuditoria/Pages/Anos.aspx",
        "/pt-pt/ProdutosTC/acordaos/1sss/Paginas/acordaos-1ss.aspx",
    ]
    for u in urls:
        try:
            r = requests.get(base + u, headers={**H, "Accept": "application/json;odata=nometadata"}, timeout=(15, 60))
            t = r.text
            print("TC", r.status_code, u, len(t), r.headers.get("content-type"))
            if "json" in (r.headers.get("content-type") or ""):
                print("   ", t[:3000])
            else:
                links = re.findall(r'href="([^"]+\.(?:pdf|aspx))"', t)
                mun = [l for l in links if re.search(r"munic|camara|cm-", l, re.I)]
                print("    links", len(links), "municipais", len(mun), mun[:15])
                print("    menções Município:", len(re.findall(r"Munic[ií]pio d", t)), re.findall(r".{60}Munic[ií]pio d.{80}", t)[:5])
        except Exception as e:
            print("TC erro", u, e)

anuario_ilhas()
tc()
