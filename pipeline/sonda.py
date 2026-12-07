"""Sonda 7: Tribunal de Contas (listas SharePoint)."""
import json, re, requests
H = {"User-Agent": "Mozilla/5.0 (dinheiro-concelho; dados abertos)", "Accept": "application/json;odata=nometadata"}
B = "https://www.tcontas.pt"
def g(u, n=2500):
    try:
        r = requests.get(B + u, headers=H, timeout=(15, 60))
        print("TC", r.status_code, u); print("   ", r.text[:n].replace("\n", " "))
        return r
    except Exception as e:
        print("erro", u, e)
for site in ("/pt-pt/ProdutosTC/Relatorios/RelatoriosAuditoria", "/pt-pt/ProdutosTC/acordaos/1sss", "/pt-pt/ProdutosTC/acordaos", "/pt-pt/ProdutosTC/Relatorios", "/pt-pt/ProdutosTC"):
    g(site + "/_api/web/webs?$select=Title,ServerRelativeUrl", 1500)
    g(site + "/_api/web/lists?$select=Title,ItemCount", 1500)
for site in ("/pt-pt/ProdutosTC/Relatorios/RelatoriosAuditoria", "/pt-pt/ProdutosTC/acordaos/1sss"):
    for lst in ("Documents", "Pages", "Documentos", "Paginas"):
        g(site + f"/_api/web/lists/getbytitle('{lst}')/items?$top=20&$orderby=Modified desc", 3000)
