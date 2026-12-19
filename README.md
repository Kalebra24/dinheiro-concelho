# O Dinheiro Público no Meu Concelho

Site estático que mostra a quem paga cada câmara municipal e como contrata, a partir dos contratos públicos do Portal BASE (IMPIC), publicados em dados abertos no dados.gov.pt.

## Como funciona

1. `pipeline/base_contratos.py` descarrega os ficheiros de contratos do dados.gov.pt, filtra os contratos das câmaras em `pipeline/municipios.json` (ou de todas, com `--todos`) e escreve `site/data/<NIF>.json` e `site/data/index.json`.
2. `pipeline/paginas.py` cria uma página por concelho em `site/c/<nome>/` (título, descrição e imagem de partilha próprios, para o Google e para a pré-visualização no WhatsApp e Facebook), um feed Atom dos contratos mais recentes de cada câmara, `sitemap.xml` e `robots.txt`. O endereço público vem de `SITE_URL` (para um domínio próprio, mudar aí).
3. `pipeline/indice_extra.py` (depois do `extra.py`) acrescenta ao índice os habitantes e a dimensão de cada câmara, lidos do Anuário, para comparar concelhos por habitante e por grupo de dimensão.
4. `site/` é HTML, CSS e JavaScript simples, sem dependências. Lê os ficheiros JSON e desenha os gráficos no navegador.
5. `.github/workflows/atualizar.yml` corre o script todas as segundas-feiras e publica o site no GitHub Pages.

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

## Versão para CoLABs e CTIs

`colabs/` é um site à parte (publicado em `/colabs/`) sobre os Centros de Tecnologia e Inovação (CTIs) e os Laboratórios Colaborativos (CoLABs) certificados pela ANI: o que compram, a quem, que contratos públicos ganham, sinais a investigar e financiamento (PRR, Portugal 2030, Horizonte).

- `colabs/pipeline/entidades.json`: lista das entidades (nome, tipo, NIF), gerada por `python colabs/pipeline/ani_lista.py` a partir das listas da ANI (https://ani.pt/pesquisa-cti/ e https://ani.pt/pesquisa-colab/). Executar de novo quando a ANI certificar novas entidades.
- `python colabs/pipeline/colabs.py` gera `colabs/site/data/`; o workflow semanal faz isto e copia o site para `site/colabs/`.
- `node colabs/pipeline/indice.js` (depois do `colabs.py` e do `financiamento.py`) acrescenta ao índice, por entidade, os contratos com sinais e o dinheiro de fundos (PRR, Portugal 2030 e 2020, Horizonte), com as mesmas regras do `sinais.js`.
- `python colabs/pipeline/paginas.py` (depois de copiar o site para `site/colabs/`) gera uma página por entidade em `colabs/e/<slug>/`, com título, descrição e imagem de partilha próprios, e acrescenta-as ao `sitemap.xml`.
