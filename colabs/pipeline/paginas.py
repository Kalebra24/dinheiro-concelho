"""Páginas estáticas por entidade (CoLABs e CTIs), para o Google e para a pré-visualização
no WhatsApp, LinkedIn e Facebook: colabs/e/<slug>/index.html + partilha.png, e sitemap.

Corre depois de o site de CoLABs ter sido copiado para site/colabs/ (ver o workflow) e depois de pipeline/paginas.py
(que cria site/sitemap.xml). Reutiliza o desenho da imagem de partilha dos concelhos.
O endereço público vem de SITE_URL, como em pipeline/paginas.py.
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ / "pipeline"))
import paginas as pg  # noqa: E402  (pipeline/paginas.py)

SITE = RAIZ / "site" / "colabs"
DADOS = SITE / "data"
NOME_SITE = "Ciência em contratos: CoLABs e CTIs"


def descricao(e: dict) -> str:
    partes = []
    total = (e.get("v_fundos") or 0) + e["v_vende"]
    if total > 0:
        partes.append(f"{e['nome']} recebeu {pg.eur_compacto(total)} de dinheiro público: "
                      f"{pg.eur_compacto(e.get('v_fundos') or 0)} em fundos (PRR, Portugal 2030 e 2020, Horizonte) "
                      f"e {pg.eur_compacto(e['v_vende'])} em contratos públicos ganhos.")
    if e["v_compra"]:
        partes.append(f"Compra {pg.eur_compacto(e['v_compra'])} em {pg.milhares(e['n_compra'])} contratos, {pg.pct(e['ad'])} por ajuste direto.")
    partes.append("Veja os contratos, os fundos e os sinais a investigar.")
    return " ".join(partes)


def pagina(modelo: str, e: dict, desc: str) -> str:
    s = e["slug"]
    url = f"{pg.SITE_URL}colabs/e/{s}/"
    titulo = f"{e['nome']}: contratos e fundos públicos | {NOME_SITE}"
    p = re.sub(r"<title>.*?</title>", f"<title>{html.escape(titulo)}</title>", modelo, count=1)
    p = re.sub(r'<meta name="description" content="[^"]*">',
               f'<meta name="description" content="{html.escape(desc, quote=True)}">', p, count=1)
    # Os ficheiros do site ficam dois níveis acima (e/<slug>/).
    p = re.sub(r'(href|src)="(?!https?:|data:|#|/)([^"]*)"', lambda m: f'{m[1]}="../../{m[2]}"', p)
    meta = pg.meta_partilha(titulo, desc, url, f"{url}partilha.png").replace(pg.NOME_SITE, NOME_SITE)
    p = p.replace("</head>", meta + f'<script>window.RAIZ = "../../"; window.ENTIDADE = "{s}";</script>\n</head>', 1)
    p = p.replace('<main id="app" aria-live="polite"><p class="carregar">A carregar…</p></main>',
                  f'<main id="app" aria-live="polite"><p class="carregar"><strong>{html.escape(e["nome"])}.</strong> {html.escape(desc)} A carregar…</p></main>')
    return p


def main() -> int:
    idx_f = DADOS / "index.json"
    if not idx_f.exists() or not (SITE / "index.html").exists():
        print("sem site/colabs: correr antes colabs.py e copiar o site", file=sys.stderr)
        return 1
    indice = json.loads(idx_f.read_text(encoding="utf-8"))
    # Se já correu antes, tirar o que acrescentou à página inicial.
    modelo = re.sub(r"<!--partilha-->.*?<!--/partilha-->", "", (SITE / "index.html").read_text(encoding="utf-8"), flags=re.S)
    urls = [f"{pg.SITE_URL}colabs/"]
    for e in indice["entidades"]:
        s = e["slug"]
        desc = descricao(e)
        pasta = SITE / "e" / s
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / "index.html").write_text(pagina(modelo, e, desc), encoding="utf-8")
        total = (e.get("v_fundos") or 0) + e["v_vende"]
        numeros = []
        if total > 0:
            numeros.append((pg.eur_compacto(total), "de dinheiro público recebido", "#ffffff"))
        if e.get("v_fundos"):
            numeros.append((pg.eur_compacto(e["v_fundos"]), "em fundos aprovados", pg.AMBAR))
        if e["v_compra"]:
            numeros.append((pg.pct(e["ad"]), "das compras por ajuste direto", pg.COBALTO))
        numeros = numeros[:3] or [(pg.milhares(e["n_compra"] + e["n_vende"]), "contratos públicos", "#ffffff")]
        pg.imagem(pasta / "partilha.png", e["nome"], f"{e['tipo']}: contratos e fundos públicos", numeros,
                  "Veja os contratos, os fundos e os sinais a investigar.", etiqueta="CIÊNCIA EM CONTRATOS")
        urls.append(f"{pg.SITE_URL}colabs/e/{s}/")
    indice["paginas"] = True
    idx_f.write_text(json.dumps(indice, ensure_ascii=False, indent=1), encoding="utf-8")

    # Página inicial dos CoLABs: etiquetas de partilha.
    total = sum((e.get("v_fundos") or 0) + e["v_vende"] for e in indice["entidades"])
    desc = (f"Para onde vai o dinheiro da ciência aplicada: contratos públicos e fundos (PRR, Portugal 2030 e 2020, Horizonte) "
            f"de {len(indice['entidades'])} CoLABs e CTIs, com sinais a investigar.")
    pg.imagem(SITE / "partilha.png", "Para onde vai o dinheiro da ciência aplicada?", "CoLABs e CTIs",
              [(pg.eur_compacto(total), "de dinheiro público recebido", "#ffffff"), (str(len(indice["entidades"])), "entidades", pg.AMBAR)],
              "Veja os contratos, os fundos e os sinais a investigar.", etiqueta="CIÊNCIA EM CONTRATOS")
    meta = pg.meta_partilha(NOME_SITE, desc, f"{pg.SITE_URL}colabs/", f"{pg.SITE_URL}colabs/partilha.png").replace(pg.NOME_SITE, NOME_SITE)
    raiz = modelo.replace("</head>", "<!--partilha-->\n" + meta + "<!--/partilha-->\n</head>", 1)
    (SITE / "index.html").write_text(raiz, encoding="utf-8")

    # Sitemap do site: acrescenta estas páginas (sem repetir).
    sm = RAIZ / "site" / "sitemap.xml"
    if sm.exists():
        txt = sm.read_text(encoding="utf-8")
        novas = "".join(f"<url><loc>{pg.xesc(u)}</loc><changefreq>weekly</changefreq></url>\n" for u in urls if pg.xesc(u) not in txt)
        sm.write_text(txt.replace("</urlset>", novas + "</urlset>"), encoding="utf-8")
    print(f"{len(urls) - 1} páginas de entidade geradas em site/colabs/e/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
