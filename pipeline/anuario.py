"""Anuário Financeiro dos Municípios Portugueses (Ordem dos Contabilistas Certificados).

Só existe em PDF. Daqui tiramos, por câmara:
- Anexo I: património líquido, resultado líquido, dívidas a pagar (financiamentos e outras),
  índice de dívida total, dívidas a receber, n.º de trabalhadores e de habitantes;
- os rankings (R1, R2, …) em que a câmara aparece, com a posição.
"""
from __future__ import annotations

import io
import re
import unicodedata

ANUARIOS = [
    ("2025", "https://www.occ.pt/sites/default/files/public/2026-11/DIG_anuario2025_capa.pdf"),
]
RE_RANK = re.compile(r"^R\s?(\d{1,3})\s*[-–]\s*(.+)$")
RE_NUM = re.compile(r"^-?\d{1,3}(?:\d{3})*(?:,\d+)?%?$")


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9() ]", " ", t)).strip()


def chave_nome(nome: str) -> str:
    """'Calheta (R. A. M.)' / 'Calheta (Região Autónoma da Madeira)' -> 'calheta madeira'."""
    n = norm(nome)
    if "(" in n:
        base, resto = n.split("(", 1)
        reg = "madeira" if ("m" == resto.replace(" ", "").replace(")", "")[-1:] and "a" in resto) or "madeira" in resto else \
              "acores" if "acores" in resto or resto.replace(" ", "").startswith("raa") or "s jorge" in resto or "sao jorge" in resto or "sao miguel" in resto else \
              "algarve" if "algarve" in resto or "faro" in resto else resto.strip(" )")
        return f"{base.strip()} {reg}"
    return n


def para_num(t: str):
    t = t.replace(" ", "").replace(" ", "")
    if t in ("-", ""):
        return None
    pct = t.endswith("%")
    t = t.rstrip("%").replace(".", "").replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return None
    return v / 100 if pct else v


def linhas_com_palavras(page):
    """Agrupa as palavras de uma página em linhas e junta os grupos de milhares de cada número
    ("212 177 626" -> "212177626"), usando a distância entre palavras."""
    ws = page.extract_words(x_tolerance=1.2, y_tolerance=2, keep_blank_chars=False, use_text_flow=False)
    grupos: list[list] = []
    for w in sorted(ws, key=lambda w: w["top"]):
        if grupos and abs(w["top"] - grupos[-1][0]["top"]) <= 2.5:
            grupos[-1].append(w)
        else:
            grupos.append([w])
    out = []
    for ws in grupos:
        ws = sorted(ws, key=lambda w: w["x0"])
        toks = []
        for w in ws:
            t = w["text"]
            if toks and re.fullmatch(r"\d{3}(,\d+)?%?", t) and re.fullmatch(r"-?\d{1,3}(?:\d{3})*", toks[-1][0]) \
                    and w["x0"] - toks[-1][2] < 3.6:
                toks[-1] = (toks[-1][0] + t, toks[-1][1], w["x1"])
            else:
                toks.append((t, w["x0"], w["x1"]))
        out.append([t for t, _, _ in toks])
    return out


def ler(conteudo: bytes, municipios: list[dict]) -> dict[str, dict]:
    import pdfplumber
    por_nome = {}
    for m in municipios:
        por_nome[chave_nome(m["nome"])] = m["nif"]
        por_nome.setdefault(norm(re.sub(r"\s*\(.*\)$", "", m["nome"])), m["nif"])
    nomes_ord = sorted(por_nome, key=len, reverse=True)
    out: dict[str, dict] = {}

    def achar(tokens: list[str]):
        """Procura um nome de concelho no início da lista de tokens; devolve (nif, n.º de tokens usados)."""
        for n in range(min(7, len(tokens)), 0, -1):
            k = chave_nome(" ".join(tokens[:n]))
            if k in por_nome:
                return por_nome[k], n
        return None, 0

    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        titulo = None
        for i, page in enumerate(pdf.pages):
            try:
                linhas = linhas_com_palavras(page)
            except Exception:  # noqa: BLE001
                continue
            texto = [" ".join(l) for l in linhas]
            anexo1 = any("Designação" in t for t in texto) and any("Particip" in t for t in texto)
            if anexo1 and not any(l and l[0] == "CM" for l in linhas):
                print("  anexo sem linhas CM, p", i + 1, texto[:6])
            for l, t in zip(linhas, texto):
                m = RE_RANK.match(t)
                if m:
                    titulo = (f"R{m.group(1)}", re.sub(r"(?<=[a-zà-ú])\d+", "", m.group(2)).strip())
                    continue
                if anexo1 and len(l) > 4 and l[0] == "CM" and l[1] in ("P", "M", "G"):
                    nif, n = achar(l[2:])
                    if not nif:
                        continue
                    nums = l[2 + n:]
                    while nums and nums[0] in ("-", "–"):  # coluna "Particip." vazia nas câmaras
                        nums = nums[1:]
                    v = [para_num(x) for x in nums]
                    if nif == "501073663" or len(v) != 8:
                        print("  anexo", l[:5], nums)
                    if len(v) == 8:
                        out.setdefault(nif, {})["anexo"] = {
                            "dimensao": l[1], "patrimonio_liquido": v[0], "resultado_liquido": v[1],
                            "divida_financiamentos": v[2], "divida_outras": v[3], "indice_divida_total": v[4],
                            "dividas_receber": v[5], "trabalhadores": v[6], "habitantes": v[7],
                        }
                    continue
                # Linha de ranking: "23 Penafiel M 9 296 129 …"
                if titulo and l and re.fullmatch(r"\d{1,3}", l[0]):
                    nif, n = achar(l[1:])
                    if nif and len(l) > n + 1 and l[n + 1] in ("P", "M", "G"):
                        lst = out.setdefault(nif, {}).setdefault("rankings", [])
                        if not any(r["r"] == titulo[0] for r in lst):
                            lst.append({"r": titulo[0], "titulo": titulo[1], "pos": int(l[0]), "pagina": i + 1})
    return out
