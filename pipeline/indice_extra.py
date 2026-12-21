"""Acrescenta a site/data/index.json dados que só existem depois do extra.py:
habitantes ("hab") e dimensão da câmara ("dim": P, M ou G), lidos do Anuário em site/data/extra/<NIF>.json.
O site usa-os para comparar concelhos (por habitante, por grupo de dimensão). Correr depois do extra.py."""
import json
import sys
from pathlib import Path

DADOS = Path(__file__).resolve().parent.parent / "site" / "data"


def main() -> int:
    f = DADOS / "index.json"
    if not f.exists():
        print("sem index.json", file=sys.stderr)
        return 1
    indice = json.loads(f.read_text(encoding="utf-8"))
    n = 0
    for m in indice["municipios"]:
        ex = DADOS / "extra" / f'{m["nif"]}.json'
        try:
            anexo = (json.loads(ex.read_text(encoding="utf-8")).get("anuario") or {}).get("anexo") or {}
        except (OSError, ValueError):
            anexo = {}
        hab = anexo.get("habitantes")
        if hab:
            m["hab"] = int(hab)
            n += 1
        else:
            m.pop("hab", None)
        if anexo.get("dimensao"):
            m["dim"] = anexo["dimensao"]
        else:
            m.pop("dim", None)
    f.write_text(json.dumps(indice, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"index.json: habitantes em {n} de {len(indice['municipios'])} concelhos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
