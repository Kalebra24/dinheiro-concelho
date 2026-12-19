"""Extrai da lista de operações do Portugal 2020 (relatórios finais) as operações dos CTIs e CoLABs.

Uso: python pt2020_lista.py <lista.xlsx>
Escreve pt2020.json (operações por NIF). A lista não tem identificador de projeto
nem de consórcio: cada operação tem um só beneficiário, por isso não serve para
ligar co-promotores e só entra como fonte de financiamento.
"""
import json
import sys
from pathlib import Path

import openpyxl

AQUI = Path(__file__).parent


def num(v) -> float:
    return float(v) if isinstance(v, (int, float)) else 0.0


def main(ficheiro: str) -> int:
    nifs = {e["nif"] for e in json.loads((AQUI / "entidades.json").read_text())["entidades"] if e["nif"]}
    ws = openpyxl.load_workbook(ficheiro, read_only=True).worksheets[0]
    out: dict[str, list] = {}
    for r in list(ws.iter_rows(values_only=True))[1:]:
        if not r[0] or str(r[6]).strip() not in nifs:
            continue
        data = lambda v: v.strftime("%Y-%m-%d") if hasattr(v, "strftime") else ""  # noqa: E731
        out.setdefault(str(r[6]).strip(), []).append(
            [str(r[8] or "").strip(), str(r[1] or "").strip(), num(r[12]), num(r[10]), data(r[13]), data(r[14]), str(r[0]).strip(), str(r[21] or "").strip()]
        )
    for v in out.values():
        v.sort(key=lambda x: -x[2])
    doc = {"_fonte": "Lista de operações Portugal 2020 (relatórios finais), AD&C",
           "_colunas": ["operacao", "programa", "fundo_aprovado", "despesa_elegivel", "inicio", "fim", "codigo", "aviso"],
           "operacoes": out}
    (AQUI / "pt2020.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
    print(len(out), "entidades,", sum(len(v) for v in out.values()), "operações,", round(sum(x[2] for v in out.values() for x in v) / 1e6, 1), "M€")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
