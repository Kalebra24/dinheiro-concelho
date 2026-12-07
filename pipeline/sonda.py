"""Sonda 8: Tribunal de Contas e anuário (ilhas) via extra.py."""
import json, os, subprocess, sys
from pathlib import Path
r = subprocess.run([sys.executable, "-u", "pipeline/extra.py"], env=dict(os.environ, FONTES="anuario,tcontas"))
saida = Path("site/data/extra")
n = {"anexo": 0, "grupo": 0, "tc": 0}; tipos = {}
for fp in saida.glob("*.json"):
    d = json.loads(fp.read_text())
    a = d.get("anuario") or {}
    n["anexo"] += bool(a.get("anexo")); n["grupo"] += bool(a.get("grupo"))
    t = d.get("tcontas") or {}
    if t.get("itens"):
        n["tc"] += 1
        for i in t["itens"]:
            tipos[i[1] + "|" + i[4]] = tipos.get(i[1] + "|" + i[4], 0) + 1
print(n, tipos)
for nif in ("501073663", "500051070", "511233639"):
    d = json.loads((saida / f"{nif}.json").read_text())
    print(nif, json.dumps(d.get("anuario", {}).get("grupo"), ensure_ascii=False), json.dumps(d.get("anuario", {}).get("indicadores")))
    print(nif, "TC", json.dumps((d.get("tcontas") or {}).get("itens", [])[:12], ensure_ascii=False))
sys.exit(r.returncode)
