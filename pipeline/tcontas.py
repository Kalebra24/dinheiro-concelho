"""Tribunal de Contas: relatórios de auditoria e acórdãos da 1.ª Secção que nomeiam uma câmara.

O site do Tribunal (SharePoint) expõe as listas de documentos em _api/web/lists, com o título,
o resumo (normalmente a entidade auditada) e o ficheiro. Ligamos à câmara quando o resumo diz
"Município de X" ou "Câmara Municipal de X".
"""
from __future__ import annotations

import re
import unicodedata

B = "https://www.tcontas.pt"
LISTAS = [
    ("auditoria", "/pt-pt/ProdutosTC/Relatorios/RelatoriosAuditoria", "Documents"),
    ("acordao_1s", "/pt-pt/ProdutosTC/acordaos/1sss", "Documentos"),
    ("acordao_1s_recurso", "/pt-pt/ProdutosTC/acordaos/1spl", "Documentos"),
    ("acordao_1s_recurso", "/pt-pt/ProdutosTC/acordaos/1spl", "Documents"),
]
CAMPOS = "Id,Titulo,Title,Resumo,DocumentoCategoria,DataHora,Ano,FileRef"


def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]", " ", t)).strip()


def itens_lista(obter, site: str, lista: str) -> list[dict]:
    url = f"{B}{site}/_api/web/lists/getbytitle('{lista}')/items?$select={CAMPOS}&$top=500"
    out = []
    while url:
        r = obter(url, headers={"Accept": "application/json;odata=nometadata"})
        if r.status_code != 200:
            break
        j = r.json()
        out += j.get("value", [])
        url = j.get("odata.nextLink")
    return out


def padroes(municipios: list[dict]):
    """(regex, nif) por nome, do mais comprido para o mais curto."""
    base = {}
    for m in municipios:
        n = norm(re.sub(r"\s*(\(.*\)|-\s*s[aã]o jorge)$", "", m["nome"], flags=re.I))
        base.setdefault(n, []).append(m)
    out = []
    for n, ms in base.items():
        for m in ms:
            dica = ""
            if len(ms) > 1:  # Calheta e Lagoa: exigir a região no texto
                r = norm(m.get("regiao", "")) + " " + norm(m["nome"])
                dica = "acores|s jorge|sao jorge|r a a|sratc" if "acores" in r else "madeira|r a m|srmtc" if "madeira" in r else "algarve"
            rx = re.compile(r"\b(?:municipio|camara municipal|municipalidade)s? (?:de |do |da |dos |das )?" + re.escape(n) + r"\b")
            bare = re.compile(r"\b" + re.escape(n) + r"\b")
            out.append((len(n), rx, m["nif"], dica, bare))
    out.sort(key=lambda x: -x[0])
    return out


def limpar(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<br\s*/?>", " · ", str(t or ""), flags=re.I)).strip()


def tcontas(municipios: list[dict], obter) -> dict[str, dict]:
    pads = padroes(municipios)
    out: dict[str, dict] = {}
    vistos = set()
    total = 0
    sem: list[str] = []
    for tipo, site, lista in LISTAS:
        try:
            its = itens_lista(obter, site, lista)
        except Exception as e:  # noqa: BLE001
            print(f"  TC {site} {lista}: {type(e).__name__}"); continue
        print(f"  TC {tipo} ({site}): {len(its)} documentos", flush=True)
        for it in its:
            ref = it.get("FileRef") or ""
            if not ref or ref in vistos:
                continue
            vistos.add(ref)
            total += 1
            resumo = limpar(it.get("Resumo"))
            titulo = limpar(it.get("Titulo") or it.get("Title"))
            texto = norm(resumo + " " + titulo)
            achados = set()
            # "Municípios de A, B e C": procurar os nomes na enumeração
            leve = unicodedata.normalize("NFKD", resumo + ". " + titulo).encode("ascii", "ignore").decode().lower()
            listas = [norm(m.group(1)) for m in re.finditer(r"\b(?:municipios|camaras municipais) (?:de |do |da |dos |das )?([^.;:()\[\]–-]{0,240})", leve)]
            for _, rx, nif, dica, bare in pads:
                if dica and not re.search(dica, texto):
                    continue
                for m in rx.finditer(texto):
                    achados.add(nif)
                    texto = texto[:m.start()] + " " * (m.end() - m.start()) + texto[m.end():]
                for i, seg in enumerate(listas):
                    if bare.search(seg):
                        achados.add(nif)
                        listas[i] = bare.sub(" ", seg)
            if not achados and re.search(r"munic|camara", norm(resumo + " " + titulo)):
                sem.append(resumo[:120])
            data = (it.get("DataHora") or "")[:10]
            for nif in achados:
                out.setdefault(nif, {"itens": []})["itens"].append(
                    [data, tipo, titulo, resumo[:300], it.get("DocumentoCategoria") or "", B + ref])
    for v in out.values():
        v["itens"].sort(key=lambda x: x[0], reverse=True)
        v["colunas"] = ["data", "tipo", "titulo", "resumo", "categoria", "url"]
        v["fonte"] = "Tribunal de Contas (tcontas.pt)"
    print(f"  TC: {total} documentos, {sum(len(v['itens']) for v in out.values())} ligações a {len(out)} câmaras")
    print(f"  TC: {len(sem)} documentos falam de municípios sem ligação; exemplos: {sem[:40]}")
    if not total:
        raise RuntimeError("sem documentos do Tribunal de Contas")
    return out
