"""Gera uma página própria para cada concelho, para que possa ser encontrada no Google
e partilhada com pré-visualização (WhatsApp, Facebook, X…):

    site/c/<slug>/index.html   cópia de site/index.html com título, descrição e imagem do concelho
    site/c/<slug>/partilha.png imagem 1200x630 com os números principais
    site/c/<slug>/feed.xml     feed Atom com os contratos mais recentes (para seguir num leitor de RSS)
    site/partilha.png          imagem genérica para a página inicial
    site/sitemap.xml, site/robots.txt

Também acrescenta "slug" a cada concelho e "paginas": true em site/data/index.json, para o site
usar os endereços /c/<slug>/ ao mudar de concelho.

Corre depois de base_contratos.py. O endereço público do site vem de SITE_URL
(por omissão, o do GitHub Pages).
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from xml.sax.saxutils import escape as xesc

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parent.parent
SITE = RAIZ / "site"
DADOS = SITE / "data"
FONTE = SITE / "fontes" / "archivo.woff2"
SITE_URL = os.environ.get("SITE_URL", "https://kalebra24.github.io/dinheiro-concelho/").rstrip("/") + "/"
NOME_SITE = "O Dinheiro Público no Meu Concelho"
N_FEED = 40

# Cores do site (style.css, tema claro e barra do topo)
BARRA, BETAO, TEXTO_2 = "#171a21", "#e8ebef", "#a2a9b5"
COBALTO, AMBAR = "#7d98ff", "#f2a900"


def slug(nome: str) -> str:
    s = unicodedata.normalize("NFD", nome)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn").lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


# ---------- números em português de Portugal ----------
def _dec(v: float, casas: int) -> str:
    return f"{v:.{casas}f}".replace(".", ",").removesuffix(",0")


def milhares(n: int) -> str:
    s = f"{n:,}".replace(",", " ")  # espaço fino não separável, como o Intl pt-PT
    return s if n >= 10000 else str(n)


def eur_compacto(v: float) -> str:
    if v >= 1e9:
        return _dec(v / 1e9, 2) + " mil M€"
    if v >= 1e6:
        return _dec(v / 1e6, 1) + " M€"
    if v >= 1e3:
        return f"{round(v / 1e3)} mil €"
    return f"{round(v)} €"


def eur_exato(v: float) -> str:
    inteiro, dec = f"{v:,.2f}".split(".")
    return inteiro.replace(",", "\u00a0") + "," + dec + " €"


def pct(v: float) -> str:
    return f"{round(v * 100)}%"


# ---------- resumo de cada concelho ----------
def resumo(m: dict, doc: dict, rank_ad: dict[str, int], n_rank: int) -> dict:
    anos = m.get("anos5") or []
    ini, fim = (anos + ["", ""])[:2]
    cs = [c for c in doc["contratos"] if ini and ini <= c[0][:4] <= fim] if anos else doc["contratos"]
    total = sum(c[1] for c in cs)
    forn: dict[str, list] = {}
    for c in cs:
        k = c[3] or c[4]
        e = forn.setdefault(k, [c[4], 0.0])
        e[1] += c[1]
    top = max(forn.values(), key=lambda e: e[1]) if forn else None
    ad = sum(c[1] for c in cs if c[2] == "Ajuste direto")
    return {
        "periodo": f"{ini} a {fim}" if ini and ini != fim else (ini or ""),
        "n": len(cs),
        "total": total,
        "ad": ad / total if total else 0,
        "rank_ad": rank_ad.get(m["nif"]),
        "n_rank": n_rank,
        "top": top,
    }


def descricao(nome: str, r: dict) -> str:
    camara = nome_camara(nome)
    partes = [f"De {r['periodo']}, a Câmara Municipal de {camara} assinou {milhares(r['n'])} contratos públicos "
              f"no valor de {eur_compacto(r['total'])}, {pct(r['ad'])} por ajuste direto."]
    if r["top"] and r["top"][0] != "Pessoa singular":
        partes.append(f"Maior fornecedor: {r['top'][0]} ({eur_compacto(r['top'][1])}).")
    partes.append("Veja a quem paga, como contrata e os sinais a investigar.")
    return " ".join(partes)


def nome_camara(nome: str) -> str:
    return re.sub(r"\s*\(.*\)$", "", nome)


# ---------- imagem de partilha ----------
def fonte(tamanho: int, peso: int = 800, largura: int = 68) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FONTE), tamanho)
    try:
        f.set_variation_by_axes([peso, largura])
    except OSError:
        pass
    return f


def caber(d: ImageDraw.ImageDraw, texto: str, maximo: int, largura_max: int, peso=800) -> ImageFont.FreeTypeFont:
    t = maximo
    while t > 40:
        f = fonte(t, peso)
        if d.textlength(texto, font=f) <= largura_max:
            return f
        t -= 4
    return fonte(t, peso)


def imagem(destino: Path, titulo: str, subtitulo: str, numeros: list[tuple[str, str, str]], chamada: str,
           etiqueta: str = "DINHEIRO PÚBLICO NO MEU CONCELHO") -> None:
    W, H, M = 1200, 630, 72
    img = Image.new("RGB", (W, H), BARRA)
    d = ImageDraw.Draw(img)
    # faixa cobalto à esquerda, como a borda dos KPI no site
    d.rectangle([0, 0, 14, H], fill="#2350d8")
    d.text((M, 54), etiqueta, font=fonte(26, 700, 100), fill=TEXTO_2)
    f = caber(d, titulo, 132, W - 2 * M)
    d.text((M, 96), titulo, font=f, fill="#ffffff")
    y = 96 + f.size + 18
    d.text((M, y), subtitulo, font=fonte(32, 500, 100), fill=BETAO)
    # números: até três colunas
    y = 368
    col = (W - 2 * M) / max(1, len(numeros))
    for i, (valor, rotulo, cor) in enumerate(numeros):
        x = M + i * col
        fv = caber(d, valor, 92, int(col) - 24, 850)
        d.text((x, y), valor, font=fv, fill=cor)
        fr = fonte(26, 500, 100)
        for k, linha in enumerate(quebrar(d, rotulo, fr, int(col) - 24)[:2]):
            d.text((x, y + 104 + k * 32), linha, font=fr, fill=TEXTO_2)
    d.line([(M, H - 70), (W - M, H - 70)], fill="#2d323d", width=2)
    d.text((M, H - 52), chamada, font=fonte(28, 650, 100), fill=AMBAR)
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino, "PNG")


def quebrar(d, texto, f, largura):
    linhas, atual = [], ""
    for p in texto.split():
        t = f"{atual} {p}".strip()
        if d.textlength(t, font=f) <= largura or not atual:
            atual = t
        else:
            linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    return linhas


# ---------- página HTML ----------
def meta_partilha(titulo: str, desc: str, url: str, img: str) -> str:
    a = lambda s: html.escape(s, quote=True)
    return (
        f'<link rel="canonical" href="{a(url)}">\n'
        f'<meta property="og:type" content="website">\n'
        f'<meta property="og:site_name" content="{a(NOME_SITE)}">\n'
        f'<meta property="og:locale" content="pt_PT">\n'
        f'<meta property="og:title" content="{a(titulo)}">\n'
        f'<meta property="og:description" content="{a(desc)}">\n'
        f'<meta property="og:url" content="{a(url)}">\n'
        f'<meta property="og:image" content="{a(img)}">\n'
        f'<meta property="og:image:width" content="1200">\n<meta property="og:image:height" content="630">\n'
        f'<meta name="twitter:card" content="summary_large_image">\n'
    )


def pagina(modelo: str, nome: str, nif: str, desc: str, s: str, r: dict) -> str:
    url = f"{SITE_URL}c/{s}/"
    titulo = f"{nome}: a quem paga a câmara | {NOME_SITE}"
    p = modelo
    p = re.sub(r"<title>.*?</title>", f"<title>{html.escape(titulo)}</title>", p, count=1)
    p = re.sub(r'<meta name="description" content="[^"]*">',
               f'<meta name="description" content="{html.escape(desc, quote=True)}">', p, count=1)
    # Os ficheiros do site ficam dois níveis acima.
    p = re.sub(r'(href|src)="(?!https?:|data:|#|/)([^"]*)"', lambda m: f'{m[1]}="../../{m[2]}"', p)
    p = p.replace("<!--partilha-->", meta_partilha(titulo, desc, url, f"{url}partilha.png") +
                  f'<link rel="alternate" type="application/atom+xml" title="Novos contratos da Câmara de {html.escape(nome_camara(nome), quote=True)}" href="feed.xml">')
    p = p.replace("<!--raiz-->", f'<script>window.RAIZ = "../../"; window.CONCELHO = "{nif}";</script>')
    # Texto visível antes de o JavaScript correr (motores de busca, ligações lentas).
    p = p.replace('<p id="estado" class="estado" role="status">A carregar dados…</p>',
                  f'<p id="estado" class="estado" role="status"><strong>{html.escape(nome)}.</strong> {html.escape(desc)} A carregar dados…</p>')
    return p


def feed(nome: str, s: str, doc: dict) -> str:
    url = f"{SITE_URL}c/{s}/"
    recentes = sorted(doc["contratos"], key=lambda c: c[0], reverse=True)[:N_FEED]
    agora = (doc.get("atualizado") or dt.date.today().isoformat()) + "T06:00:00Z"
    entradas = []
    for c in recentes:
        data, valor, proc, _nif, forn, obj, idb = c[:7]
        link = f"https://www.base.gov.pt/Base4/pt/detalhe/?type=contratos&id={idb}" if idb else url
        titulo = f"{eur_compacto(valor)} · {forn} · {proc}"
        d = "/".join(reversed(data.split("-")))
        texto = f"{obj or 'Sem descrição'}. {proc}, {eur_exato(valor)} sem IVA, celebrado a {d}."
        entradas.append(
            f"<entry><id>urn:base:contrato:{xesc(str(idb or data + forn))}</id><title>{xesc(titulo)}</title>"
            f'<link href="{xesc(link)}"/><updated>{data}T00:00:00Z</updated>'
            f"<summary>{xesc(texto)}</summary></entry>")
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="pt-PT">'
        f"<id>{xesc(url)}</id><title>{xesc(f'Novos contratos da Câmara Municipal de {nome_camara(nome)}')}</title>"
        f"<subtitle>Contratos publicados no Portal BASE, atualizados todas as semanas.</subtitle>"
        f'<link rel="alternate" href="{xesc(url)}"/><link rel="self" href="{xesc(url)}feed.xml"/>'
        f"<updated>{agora}</updated><author><name>{xesc(NOME_SITE)}</name></author>"
        + "".join(entradas) + "</feed>\n")


def main() -> int:
    indice_f = DADOS / "index.json"
    if not indice_f.exists():
        print("site/data/index.json não existe: correr primeiro base_contratos.py", file=sys.stderr)
        return 1
    indice = json.loads(indice_f.read_text(encoding="utf-8"))
    # Se já correu antes, tirar as etiquetas de partilha que pôs na página inicial.
    modelo = re.sub(r"<!--partilha-->.*?<!--/partilha-->", "<!--partilha-->",
                    (SITE / "index.html").read_text(encoding="utf-8"), flags=re.S)
    ms = indice["municipios"]

    com_ad = sorted((m for m in ms if m.get("v5")), key=lambda m: -m["ad5"])
    rank_ad = {m["nif"]: i + 1 for i, m in enumerate(com_ad)}
    vistos: dict[str, str] = {}
    urls = [SITE_URL]
    for m in ms:
        s = slug(m["nome"])
        if s in vistos:
            s = f"{s}-{m['nif']}"
        vistos[s] = m["nif"]
        m["slug"] = s
        f = DADOS / f"{m['nif']}.json"
        if not f.exists():
            continue
        doc = json.loads(f.read_text(encoding="utf-8"))
        r = resumo(m, doc, rank_ad, len(com_ad))
        desc = descricao(m["nome"], r)
        pasta = SITE / "c" / s
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / "index.html").write_text(pagina(modelo, m["nome"], m["nif"], desc, s, r), encoding="utf-8")
        (pasta / "feed.xml").write_text(feed(m["nome"], s, doc), encoding="utf-8")
        numeros = [
            (eur_compacto(r["total"]), f"em {milhares(r['n'])} contratos", "#ffffff"),
            (pct(r["ad"]), "por ajuste direto, sem concorrência aberta", AMBAR),
        ]
        if r["rank_ad"]:
            numeros.append((f"{r['rank_ad']}.º", f"de {r['n_rank']} câmaras com mais ajuste direto", COBALTO))
        imagem(pasta / "partilha.png", nome_camara(m["nome"]),
               f"Contratos públicos da câmara, de {r['periodo']}", numeros,
               "A quem paga a sua câmara? Veja os contratos e os sinais a investigar.")
        urls.append(f"{SITE_URL}c/{s}/")

    indice["paginas"] = True
    indice_f.write_text(json.dumps(indice, ensure_ascii=False, indent=1), encoding="utf-8")

    # Página inicial: imagem genérica e etiquetas de partilha.
    total = sum(m.get("v5") or 0 for m in ms)
    anos = next((m["anos5"] for m in ms if m.get("anos5")), ["", ""])
    imagem(SITE / "partilha.png", "Para onde vai o dinheiro da sua câmara?",
           f"Todos os {len(ms)} concelhos, contratos de {anos[0]} a {anos[1]}",
           [(eur_compacto(total), "contratados pelas câmaras", "#ffffff"),
            (milhares(sum(m.get("n") or 0 for m in ms)), "contratos públicos desde 2012", AMBAR)],
           "Escolha o seu concelho e veja a quem paga a câmara.")
    desc_raiz = ("A quem paga a sua câmara municipal e como contrata: os contratos públicos dos "
                 f"{len(ms)} concelhos, em gráficos simples, com sinais a investigar. Dados abertos do Portal BASE.")
    raiz = modelo.replace("<!--partilha-->", "<!--partilha-->\n" + meta_partilha(NOME_SITE, desc_raiz, SITE_URL, f"{SITE_URL}partilha.png") + "<!--/partilha-->")
    (SITE / "index.html").write_text(raiz, encoding="utf-8")

    hoje = indice.get("atualizado") or dt.date.today().isoformat()
    (SITE / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>{xesc(u)}</loc><lastmod>{hoje}</lastmod><changefreq>weekly</changefreq></url>\n" for u in urls)
        + "</urlset>\n", encoding="utf-8")
    (SITE / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}sitemap.xml\n", encoding="utf-8")
    print(f"{len(urls) - 1} páginas de concelho geradas em site/c/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
