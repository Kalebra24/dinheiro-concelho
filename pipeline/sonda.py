"""Sonda 9: a página de doações abre?"""
import re, requests
r = requests.get("https://ko-fi.com/kalebra", headers={"User-Agent": "Mozilla/5.0"}, timeout=30, allow_redirects=True)
print("ko-fi", r.status_code, r.url, re.findall(r"<title>([^<]*)", r.text)[:1])
