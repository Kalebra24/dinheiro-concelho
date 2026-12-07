"""Sonda 11: o cabeçalho publicado tem o donativo e o ícone do tema?"""
import requests
h = requests.get("https://kalebra24.github.io/dinheiro-concelho/", timeout=30).text
cab = h[h.find("<header"):h.find("</header>")]
print("cabecalho doar:", "botao-doar" in cab and "link-doar" in cab, "tema:", "botao-tema" in cab)
