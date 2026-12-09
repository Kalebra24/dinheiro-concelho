"""Sonda 14: os links "Ver contrato no Portal BASE" funcionam?

Compara os id_base do nosso JSON (Penafiel) com o que o portal BASE devolve,
pelo mesmo pedido que a página de detalhe faz em JavaScript, e pela pesquisa
de contratos da câmara (para ver que ids o portal usa para os mesmos contratos).
"""
import json, re, sys
from pathlib import Path
import requests

S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (dinheiro-concelho sonda)", "X-Requested-With": "XMLHttpRequest",
                  "Referer": "https://www.base.gov.pt/Base4/pt/pesquisa/?type=contratos"})
RES = "https://www.base.gov.pt/Base4/pt/resultados/"

# 1) Página de detalhe e JS: que pedido faz a página?
r = S.get("https://www.base.gov.pt/Base4/pt/detalhe/?type=contratos&id=16002245", timeout=60)
print("GET detalhe", r.status_code, r.url, len(r.text))
scripts = re.findall(r'src="([^"]+\.js[^"]*)"', r.text)
print("scripts", scripts)
for s in scripts:
    if "jquery" in s.lower() or "bootstrap" in s.lower():
        continue
    u = s if s.startswith("http") else "https://www.base.gov.pt" + (s if s.startswith("/") else "/Base4/" + s)
    try:
        js = S.get(u, timeout=60).text
    except Exception as e:
        print("  js erro", u, e); continue
    for m in re.finditer(r"detail_contratos|resultados|version|detalhe", js):
        print("  ", u.rsplit("/", 1)[-1], js[max(0, m.start() - 150):m.end() + 150].replace("\n", " "))
        break
    for m in list(re.finditer(r"version\W{1,6}([\d.]+)", js))[:3]:
        print("  version em", u.rsplit("/", 1)[-1], m.group(0))

def detalhe(i, version="140.0"):
    try:
        r = S.post(RES, data={"type": "detail_contratos", "version": version, "id": str(i)}, timeout=60)
        t = r.text.strip()
        try:
            j = r.json()
            return r.status_code, {k: j.get(k) for k in ("id", "objectBriefDescription", "description", "signingDate", "publicationDate", "initialContractualPrice") if isinstance(j, dict)}
        except Exception:
            return r.status_code, t[:200]
    except Exception as e:
        return "erro", str(e)

d = json.loads(Path("site/data/501073663.json").read_text())
cs = sorted(d["contratos"], key=lambda c: c[0])
amostra = cs[:: max(1, len(cs) // 25)] + cs[-5:]
print("\n2) detalhe por id (amostra de Penafiel, por data)")
for c in amostra:
    print(c[0], c[6], "|", c[5][:50], "|", c[1], "->", detalhe(c[6]))

print("\n3) pesquisa de contratos da câmara no portal (ids que o portal usa)")
for q in ("adjudicante=501073663", "texto=&adjudicante=501073663&desdedatacontrato=2025-01-01"):
    try:
        r = S.post(RES, data={"type": "search_contratos", "version": "140.0", "query": q, "sort": "-publicationDate", "page": "0", "size": "15"}, timeout=60)
        print("query", q, r.status_code, r.text[:300].replace("\n", " "))
        j = r.json()
        nossos = {c[6]: c for c in cs}
        for it in (j.get("items") or [])[:15]:
            i = str(it.get("id"))
            print("  portal", i, it.get("signingDate") or it.get("publicationDate"), (it.get("objectBriefDescription") or "")[:50], it.get("initialContractualPrice"), "| no nosso JSON:", "SIM" if i in nossos else "não")
    except Exception as e:
        print("query", q, "erro", e)
