"""Sonda 5: corre extra.py só com o anuário e as subvenções e resume."""
import json, os, subprocess, sys
from pathlib import Path
env = dict(os.environ, FONTES="anuario,subvencoes")
r = subprocess.run([sys.executable, "-u", "pipeline/extra.py"], env=env)
saida = Path("site/data/extra")
n_an = n_anexo = n_sv = 0; sem = []
tot = {}
for fp in saida.glob("*.json"):
    d = json.loads(fp.read_text())
    a = d.get("anuario") or {}
    if a: n_an += 1
    if a.get("anexo"): n_anexo += 1
    else: sem.append(d.get("nome"))
    s = d.get("subvencoes") or {}
    if s.get("por_ano"):
        n_sv += 1
        for ano, (v, n) in s["por_ano"].items():
            t = tot.setdefault(ano, [0, 0]); t[0] += v; t[1] += n
print("anuário:", n_an, "anexo:", n_anexo, "sem anexo:", sem)
print("subvenções: câmaras", n_sv, "totais", json.dumps(tot))
for nif in ("500051070", "501073663"):
    fp = saida / f"{nif}.json"
    if fp.exists():
        d = json.loads(fp.read_text())
        print(nif, json.dumps({k: d.get(k) for k in ("anuario",)}, ensure_ascii=False)[:2500])
        s = d.get("subvencoes") or {}
        print(nif, "subv", json.dumps(s.get("por_ano")), json.dumps(s.get("linhas", [])[:8], ensure_ascii=False))
sys.exit(r.returncode)
