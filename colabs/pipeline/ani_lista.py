"""Atualiza colabs/pipeline/entidades.json a partir das listas oficiais da ANI:
CTIs (https://ani.pt/pesquisa-cti/) e CoLABs (https://ani.pt/pesquisa-colab/), lidas pela API WordPress
da ANI (tipos "cti" e "colab"). O NIF vem da ficha de cada entidade ("Número Fiscal").

    python colabs/pipeline/ani_lista.py

Se duas fichas tiverem o mesmo NIF, a entidade aparece uma vez com os dois tipos; um NIF repetido por
engano na ANI (ex.: c5Lab e BUILT CoLAB) vai para REPETIDOS_ANI, que fixa o dono e deixa as outras sem NIF.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

import requests

API = "https://ani.pt/wp-json/wp/v2/{tipo}?per_page=100&_fields=slug,title,link,content"
SAIDA = Path(__file__).resolve().parent / "entidades.json"
# NIF indicado em duas fichas: fica com a entidade certa (confirmada nos nomes do BASE).
REPETIDOS_ANI = {"515674036": "built-colab"}


def ler(tipo: str) -> list[dict]:
    r = requests.get(API.format(tipo=tipo), headers={"User-Agent": "dinheiro-concelho/0.1"}, timeout=60)
    r.raise_for_status()
    out = []
    for x in r.json():
        txt = re.sub(r"\s+", " ", re.sub(r"<.*?>", " ", re.sub(r"\[/?et_pb[^\]]*\]", " ", html.unescape(x["content"]["rendered"]))))
        m = re.search(r"N[úu]mero Fiscal\s*(\d{9})", txt)
        out.append({"slug": x["slug"], "nome": html.unescape(x["title"]["rendered"]).strip(),
                    "nif": m.group(1) if m else "", "ani": x["link"]})
    return out


def main() -> None:
    por_nif: dict[str, dict] = {}
    sem_nif: list[dict] = []
    for tipo, rotulo in (("cti", "CTI"), ("colab", "CoLAB")):
        for e in ler(tipo):
            e["tipo"] = rotulo
            nif = e["nif"]
            if nif in REPETIDOS_ANI and REPETIDOS_ANI[nif] != e["slug"]:
                nif = e["nif"] = ""
            if not nif:
                sem_nif.append({**e, "tipos": [rotulo], "padroes": [re.escape(e["nome"].lower())]})
            elif nif in por_nif:
                por_nif[nif]["tipos"].append(rotulo)
            else:
                por_nif[nif] = {**e, "tipos": [rotulo]}
    entidades = []
    for e in sorted([*por_nif.values(), *sem_nif], key=lambda e: e["nome"].lower()):
        e.pop("tipo", None)
        e["slug"] = re.sub(r"[^a-z0-9]+", "-", e["nome"].lower()).strip("-") or e["slug"]
        entidades.append(e)
    SAIDA.write_text(json.dumps({"_fonte": "ANI: https://ani.pt/pesquisa-cti/ e https://ani.pt/pesquisa-colab/ (python colabs/pipeline/ani_lista.py)",
                                 "entidades": entidades}, ensure_ascii=False, indent=1))
    print(f"{len(entidades)} entidades ({sum('CTI' in e['tipos'] for e in entidades)} CTIs, "
          f"{sum('CoLAB' in e['tipos'] for e in entidades)} CoLABs, {len(sem_nif)} sem NIF)")


if __name__ == "__main__":
    main()
