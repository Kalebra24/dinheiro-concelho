# O Dinheiro Público no Meu Concelho

Site estático que mostra a quem paga cada câmara municipal e como contrata, a partir dos contratos públicos do Portal BASE (IMPIC), publicados em dados abertos no dados.gov.pt.

## Como funciona

1. `pipeline/base_contratos.py` descarrega os ficheiros de contratos do dados.gov.pt, filtra os contratos das câmaras em `pipeline/municipios.json` (ou de todas, com `--todos`) e escreve `site/data/<NIF>.json` e `site/data/index.json`.
2. `site/` é HTML, CSS e JavaScript simples, sem dependências. Lê os ficheiros JSON e desenha os gráficos no navegador.
3. `.github/workflows/atualizar.yml` corre o script todas as segundas-feiras e publica o site no GitHub Pages.

## Correr localmente

```
pip install -r requirements.txt
python pipeline/base_contratos.py
python -m http.server -d site 8000
```

Abrir http://localhost:8000/?c=501073663 (Penafiel).

## Notas

- Os nomes de adjudicatários que são pessoas singulares (NIF começado por 1, 2 ou 3) são substituídos por "Pessoa singular".
- Os valores são o preço contratual registado no BASE, sem IVA. Podem não coincidir com o valor final pago.
- Para ativar donativos, preencher `LINK_DOAR` em `site/app.js`.
