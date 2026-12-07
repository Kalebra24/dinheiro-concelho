"""Sonda 4: testar a leitura do Anuário (pipeline/anuario.py)."""
import json, sys, requests
sys.path.insert(0, "pipeline")
import anuario
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0"
ms = json.load(open("site/data/index.json"))["municipios"]
c = S.get(anuario.ANUARIOS[0][1], timeout=180).content
r = anuario.ler(c, ms)
print("câmaras com anexo:", sum(1 for v in r.values() if "anexo" in v), "com rankings:", sum(1 for v in r.values() if v.get("rankings")))
sem = [m["nome"] for m in ms if "anexo" not in r.get(m["nif"], {})]
print("sem anexo:", len(sem), sem[:30])
for nif in ["501073663", "500051070", "506556590", "512044023"]:
    print(nif, json.dumps(r.get(nif), ensure_ascii=False)[:1800])
from collections import Counter
print(Counter(x["r"] for v in r.values() for x in v.get("rankings", [])).most_common(200))
