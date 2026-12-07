"""Sonda 13: anúncios do BASE e PT2030 via extra.py (só estas fontes)."""
import json, os, subprocess, sys
from pathlib import Path
r = subprocess.run([sys.executable, "-u", "pipeline/extra.py"], env=dict(os.environ, FONTES="anuncios,pt2030"))
for nif in ("501073663", "500051070"):
    d = json.loads(Path(f"site/data/extra/{nif}.json").read_text())
    print(nif, sorted(d), d.get("datas"))
    a = d.get("anuncios") or {}
    print("  anuncios", json.dumps({k: a.get(k) for k in ("por_ano", "mediana", "n", "nacional")}), json.dumps(a.get("curtos", [])[:5], ensure_ascii=False))
    p = d.get("pt2030") or {}
    print("  pt2030", len(p.get("operacoes", [])), json.dumps(p.get("operacoes", [])[:5], ensure_ascii=False))
sys.exit(r.returncode)
