"""Sonda 10: o site publicado tem o link de doações?"""
import requests
b = "https://kalebra24.github.io/dinheiro-concelho/"
js = requests.get(b + "app.js", timeout=30).text
print("app.js LINK_DOAR:", [l for l in js.splitlines() if l.startswith("const LINK_DOAR")])
print("index.html link-doar:", "link-doar" in requests.get(b, timeout=30).text)
