"""Explora fontes de dados (corre no GitHub Actions, onde a rede chega a estes sites)."""
import json, re, sys
import requests

UA = {"User-Agent": "dinheiro-concelho/0.1 (dados abertos)"}
S = requests.Session(); S.headers.update(UA)


def tit(t): print(f"\n===== {t} =====", flush=True)


def tentar(f, *a):
    try:
        f(*a)
    except Exception as e:
        print("  ERRO:", type(e).__name__, str(e)[:300])


def dados_gov(q):
    r = S.get("https://dados.gov.pt/api/1/datasets/", params={"q": q, "page_size": 25}, timeout=60)
    r.raise_for_status()
    for d in r.json().get("data", []):
        org = (d.get("organization") or {}).get("name", "")
        res = [(x.get("format"), x.get("title"), x.get("url")) for x in d.get("resources", [])][:6]
        print(f"- [{org}] {d.get('title')} | slug={d.get('slug')} | atualizado={d.get('last_update', '')[:10]}")
        for x in res:
            print("     ", x)


def ine(cod):
    r = S.get("https://www.ine.pt/ine/json_indicador/pindica.jsp",
              params={"op": "2", "varcd": cod, "lang": "PT"}, timeout=120)
    print("  status", r.status_code, "bytes", len(r.content))
    j = r.json()
    j = j[0] if isinstance(j, list) else j
    print("  campos:", {k: (v if not isinstance(v, (dict, list)) else type(v).__name__) for k, v in j.items() if k != "Dados"})
    dados = j.get("Dados", {})
    anos = sorted(dados.keys())
    print("  anos:", anos[:3], "...", anos[-3:], "n", len(anos))
    if anos:
        ult = dados[anos[-1]]
        print("  n registos último ano:", len(ult))
        for x in ult[:4]:
            print("   ", x)
        pen = [x for x in ult if "Penafiel" in json.dumps(x, ensure_ascii=False)]
        print("  Penafiel:", pen[:6])
        dims = {}
        for x in ult:
            for k, v in x.items():
                if k.startswith("dim_"):
                    dims.setdefault(k, set()).add(str(v))
        for k, v in dims.items():
            print("  ", k, len(v), sorted(v)[:15])


def pagina(url, padroes):
    r = S.get(url, timeout=60)
    print("  status", r.status_code, "bytes", len(r.text))
    for p in padroes:
        print("  ", p, sorted(set(re.findall(p, r.text)))[:40])
    return r.text


def transparencia():
    html = pagina("https://transparencia.gov.pt/pt/fundos-europeus/prr/beneficiarios-projetos/beneficiario/501073663/",
                  [r'src="([^"]+\.js)"', r'https?://[a-zA-Z0-9.\-]+/[a-zA-Z0-9_\-/]*api[a-zA-Z0-9_\-/]*'])
    for js in sorted(set(re.findall(r'src="([^"]+\.js)"', html)))[:15]:
        u = js if js.startswith("http") else "https://transparencia.gov.pt" + js
        try:
            t = S.get(u, timeout=60).text
        except Exception:
            continue
        achados = sorted(set(re.findall(r'["\'`](https?://[^"\'`\s]{5,120})["\'`]', t)))
        rel = sorted(set(re.findall(r'["\'`](/[a-zA-Z0-9_\-/]*(?:api|prr|beneficiar|dados)[a-zA-Z0-9_\-/.]*)["\'`]', t)))
        if achados or rel:
            print("  JS", u)
            print("    abs:", [a for a in achados if "transparencia" in a or "api" in a][:20])
            print("    rel:", rel[:40])


tit("dados.gov.pt: PRR")
for q in ["PRR beneficiarios", "plano de recuperacao e resiliencia", "PRR projetos", "fundos europeus beneficiarios"]:
    print(f"\n-- q={q}"); tentar(dados_gov, q)
tit("dados.gov.pt: despesa municipal por função")
for q in ["despesa municipios classificacao funcional", "execucao orcamental municipios", "DGAL", "despesas dos municipios por dominio", "orcamento municipal"]:
    print(f"\n-- q={q}"); tentar(dados_gov, q)
tit("INE")
for cod in ["0013909", "0012078"]:
    print(f"\n-- indicador {cod}"); tentar(ine, cod)
tit("transparencia.gov.pt PRR")
tentar(transparencia)
tit("Portal Autárquico DGAL")
tentar(pagina, "https://www.portalautarquico.dgal.gov.pt/pt-PT/financas-locais/", [r'href="([^"]*(?:financ|orcament|execu|dados|siial|indicador)[^"]*)"'])
