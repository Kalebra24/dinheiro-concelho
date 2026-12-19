"""Descarrega os contratos públicos do Portal BASE (via dados.gov.pt) e gera
um ficheiro JSON por câmara municipal para o site.

Uso:
    python pipeline/base_contratos.py                 # concelhos em pipeline/municipios.json
    python pipeline/base_contratos.py --todos         # todas as câmaras encontradas nos dados
    python pipeline/base_contratos.py --ficheiros a.xlsx b.csv   # ficheiros locais (testes)

Fonte: "Contratos Públicos - Portal Base - IMPIC - Contratos de 2012 a 2026"
https://dados.gov.pt/pt/datasets/contratos-publicos-portal-base-impic-contratos-de-2012-a-2026/
Licença: domínio público (segundo o dados.gov.pt).
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd
import requests

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "site" / "data"
CACHE = RAIZ / ".cache" / "base"
DATASET = "contratos-publicos-portal-base-impic-contratos-de-2012-a-2026"
API = f"https://dados.gov.pt/api/1/datasets/{DATASET}/"
UA = {"User-Agent": "dinheiro-concelho/0.1 (dados abertos)"}

# Nomes de colunas possíveis nos ficheiros do IMPIC (normalizados: minúsculas, sem acentos).
COLUNAS = {
    "id": ["idcontrato", "id contrato", "id"],
    "adjudicante": ["adjudicante", "adjudicantes", "entidade adjudicante"],
    "adjudicatario": ["adjudicatarios", "adjudicatario", "entidades adjudicatarias"],
    "procedimento": ["tipoprocedimento", "tipo procedimento", "tipo de procedimento"],
    "objeto": ["objectocontrato", "objetocontrato", "objeto do contrato", "objecto do contrato", "desccontrato"],
    "preco": ["precocontratual", "preco contratual"],
    "data": ["datacelebracaocontrato", "data de celebracao do contrato", "datapublicacao", "data de publicacao"],
    "tipo": ["tipocontrato", "tipo de contrato", "tipo contrato"],
    "cpv": ["cpv"],
    "preco_base": ["precobaseprocedimento"],
    "preco_efetivo": ["precototalefetivo"],
    "concorrentes": ["concorrentes"],
    "fundamento": ["fundamentajustedireto"],
    "base_legal": ["fundamentacao"],
    "causas_preco": ["causasalterapreco"],
    "causas_prazo": ["causasalteraprazo"],
    "prazo": ["prazoexecucao"],
    "local": ["localexecucao"],
    "fim": ["tipofimcontrato"],
}

# Áreas de gasto a partir da divisão CPV (2 primeiros dígitos; alguns grupos com 3).
AREAS_CPV = [
    ("45", "Obras"), ("44", "Materiais de construção"), ("71", "Projetos e engenharia"),
    ("09", "Energia e combustíveis"), ("65", "Energia e água"),
    ("15", "Alimentação e refeições"), ("55", "Alimentação e refeições"),
    ("923", "Cultura, eventos e espetáculos"), ("925", "Cultura, eventos e espetáculos"),
    ("92", "Cultura, desporto e lazer"), ("799", "Cultura, eventos e espetáculos"),
    ("72", "Informática"), ("48", "Informática"), ("30", "Informática"), ("32", "Telecomunicações"),
    ("64", "Telecomunicações e correio"), ("90", "Resíduos, limpeza e ambiente"),
    ("77", "Espaços verdes"), ("50", "Manutenção e reparação"),
    ("34", "Veículos e transportes"), ("60", "Veículos e transportes"), ("63", "Veículos e transportes"),
    ("66", "Seguros e serviços financeiros"), ("79", "Consultoria, publicidade e serviços"),
    ("80", "Educação e formação"), ("85", "Saúde e ação social"), ("33", "Saúde e ação social"),
    ("22", "Impressos e publicações"), ("39", "Mobiliário e equipamento"),
    ("31", "Equipamento elétrico e iluminação"), ("42", "Máquinas e equipamento"),
    ("43", "Máquinas e equipamento"), ("18", "Vestuário e fardamento"),
    ("70", "Imobiliário"), ("98", "Outros serviços"),
]
RE_CPV = re.compile(r"(\d{8})(?:-\d)?\s*[-,]?\s*([^|;\n]*)")

RE_ENTIDADE = re.compile(r"(\d{9})\s*-\s*([^|\n;]+)")
RE_CAMARA = re.compile(r"^(munic[ií]pio|c[aâ]mara municipal)\s+d[eoa]s?\s+\S", re.I)
RE_PREFIXO = re.compile(r"^(munic[ií]pio|c[aâ]mara municipal)\s+d[eoa]s?\s+", re.I)
RE_NUTS = re.compile(r"NUTsDesc=([^|;\n]+)")
MIN_CONTRATOS = 5  # no modo --todos, ignora entidades com poucos contratos (ruído)


def norm(txt: str) -> str:
    txt = unicodedata.normalize("NFKD", str(txt)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", txt).strip().lower()


def mapear_colunas(cols) -> dict[str, str]:
    por_norm = {norm(c): c for c in cols}
    mapa = {}
    for chave, nomes in COLUNAS.items():
        for n in nomes:
            if n in por_norm:
                mapa[chave] = por_norm[n]
                break
    falta = {"adjudicante", "adjudicatario", "procedimento", "preco", "data"} - mapa.keys()
    if falta:
        raise ValueError(f"Colunas em falta: {sorted(falta)}. Colunas do ficheiro: {list(cols)}")
    return mapa


RE_ENTIDADE_PAR = re.compile(r"([^|\n;()]+?)\s*\((\d{9})\)")
RE_NIF = re.compile(r"(?<!\d)(\d{9})(?!\d)")


def entidades(txt) -> list[tuple[str, str]]:
    """Extrai (NIF, nome) de textos como "501073663 - Município de Penafiel",
    "Município de Penafiel (501073663)" ou só "501073663"."""
    if txt is None or (isinstance(txt, float) and pd.isna(txt)):
        return []
    if isinstance(txt, (int, float)):
        txt = str(int(txt))
    txt = str(txt)
    if "nifEntContrato=" in txt:
        # Formato atual do IMPIC: "nifEntContrato=501073663|descEntContrato=Município de Penafiel|..."
        # Vários adjudicatários vêm em blocos seguidos, cada um começado por nifEntContrato=.
        achados = []
        for bloco in txt.split("nifEntContrato=")[1:]:
            campos = dict(
                parte.split("=", 1) for parte in ("nifEntContrato=" + bloco).split("|") if "=" in parte
            )
            nif = re.sub(r"\D", "", campos.get("nifEntContrato", ""))
            nome = re.sub(r"[;\s]+$", "", campos.get("descEntContrato", "")).strip()
            if nome or nif:
                achados.append((nif if len(nif) == 9 else "", nome))
        return achados
    achados = [(nif, nome.strip()) for nif, nome in RE_ENTIDADE.findall(txt)]
    if not achados:
        achados = [(nif, nome.strip(" -")) for nome, nif in RE_ENTIDADE_PAR.findall(txt)]
    if not achados:
        resto = RE_NIF.sub("", txt).strip(" -|;")
        achados = [(nif, resto) for nif in RE_NIF.findall(txt)]
    return achados


def preco(v) -> float | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if "," in s:  # formato português: 1.234,56
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def data_iso(v) -> str | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, (dt.date, dt.datetime, pd.Timestamp)):
        return pd.Timestamp(v).date().isoformat()
    d = pd.to_datetime(str(v), dayfirst=True, errors="coerce")
    return None if pd.isna(d) else d.date().isoformat()


def procedimento(txt) -> str:
    t = norm(txt or "")
    if "ajuste direto" in t or "ajuste directo" in t:
        return "Ajuste direto"
    if "consulta previa" in t:
        return "Consulta prévia"
    if "concurso" in t:
        return "Concurso"
    return "Outros"


def cpv(txt) -> tuple[str, str, str]:
    """Devolve (código, descrição, área) do primeiro CPV do contrato."""
    if not isinstance(txt, str):
        txt = "" if txt is None or (isinstance(txt, float) and pd.isna(txt)) else str(txt)
    if "cpvID=" in txt:
        # Formato atual: "cpvID=22200000-2|cpvdescricao=Jornais...|cpvValor=...|CPVObjeto=Principal"
        primeiro = "cpvID=" + txt.split("cpvID=")[1]
        campos = dict(p.split("=", 1) for p in primeiro.split("|") if "=" in p)
        m = re.match(r"(\d{8})", campos.get("cpvID", ""))
        if not m:
            return "", "", "Sem classificação"
        codigo, desc = m.group(1), campos.get("cpvdescricao", "").strip()
    else:
        m = RE_CPV.search(txt)
        if not m:
            return "", "", "Sem classificação"
        codigo, desc = m.group(1), m.group(2).strip(" -")
    area = next((a for pre, a in sorted(AREAS_CPV, key=lambda x: -len(x[0])) if codigo.startswith(pre)), "Outros")
    return codigo, desc[:120], area


def preco_efetivo(valor: float, efetivo: float | None) -> float | None:
    """O preço efetivo vem a 0 quando não foi reportado, e por vezes registado sem a vírgula
    decimal (em cêntimos). Corrige o segundo caso e descarta valores implausíveis."""
    if not efetivo or not valor:
        return None
    r = efetivo / valor
    if r > 20 and 0.3 <= r / 100 <= 5:
        efetivo /= 100
        r = efetivo / valor
    return None if r > 5 else efetivo


def contar_concorrentes(txt) -> int | None:
    if txt is None or (isinstance(txt, float) and pd.isna(txt)):
        return None
    t = str(txt).strip()
    if not t:
        return None
    n = t.count("nifEntContrato=")
    if n:
        return n
    # Formato atual: uma entidade por linha, "502317124-Marka Lda" ou "--Nome" (sem NIF).
    linhas = [l for l in re.split(r"[\n;|]+", t) if l.strip(" -")]
    return len(linhas) or None


def texto(v, n=300) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()[:n]


def pessoa_singular(nif: str) -> bool:
    # NIF começado por 1, 2 ou 3 = pessoa singular. Não mostramos nomes de pessoas (RGPD).
    return len(nif) == 9 and nif[:1] in {"1", "2", "3"}


def listar_recursos() -> list[dict]:
    r = requests.get(API, headers=UA, timeout=60)
    r.raise_for_status()
    recursos = r.json().get("resources", [])
    bons = [x for x in recursos if (x.get("format") or "").lower() in {"xlsx", "csv", "xls"}]
    # Preferir CSV quando há os dois formatos para o mesmo título.
    bons.sort(key=lambda x: (x.get("title", ""), (x.get("format") or "").lower() != "csv"))
    vistos, escolhidos = set(), []
    for x in bons:
        base = re.sub(r"\.(csv|xlsx?)$", "", (x.get("title") or "").lower())
        if base not in vistos:
            vistos.add(base)
            escolhidos.append(x)
    return escolhidos


def descarregar(rec: dict) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    fmt = (rec.get("format") or "xlsx").lower()
    destino = CACHE / f"{rec['id']}.{fmt}"
    marca = destino.with_suffix(destino.suffix + ".modificado")
    modificado = rec.get("last_modified") or ""
    if destino.exists() and marca.exists() and marca.read_text() == modificado:
        return destino
    print(f"  a descarregar {rec.get('title')} ...", flush=True)
    with requests.get(rec["url"], headers=UA, timeout=600, stream=True) as r:
        r.raise_for_status()
        with open(destino, "wb") as f:
            for bloco in r.iter_content(1 << 20):
                f.write(bloco)
    marca.write_text(modificado)
    return destino


def ler(caminho: Path) -> pd.DataFrame:
    if caminho.suffix.lower() == ".csv":
        for sep in (";", ",", "\t"):
            for enc in ("utf-8-sig", "latin-1"):
                try:
                    df = pd.read_csv(caminho, sep=sep, encoding=enc, dtype=str, low_memory=False)
                    if df.shape[1] > 5:
                        return df
                except (UnicodeDecodeError, pd.errors.ParserError):
                    continue
        raise ValueError(f"Não consegui ler {caminho}")
    return pd.read_excel(caminho, dtype=object)


def diagnostico(df: pd.DataFrame, c: dict[str, str], nomes_cfg: dict[str, str]) -> None:
    print("  colunas:", list(df.columns))
    print("  mapa:", c)
    for chave in c:
        col = df[c[chave]].dropna()
        print(f"  exemplos {chave}:", [repr(v)[:200] for v in col.head(3).tolist()])
    adj = df[c["adjudicante"]].astype(str)
    for nome in nomes_cfg.values():
        m = adj[adj.map(norm).str.contains(norm(nome), regex=False)]
        print(f"  linhas com '{nome}' no adjudicante: {len(m)}; exemplos: {m.drop_duplicates().head(5).tolist()}")


# Primeiro contrato público (com qualquer entidade) de cada empresa, para estimar quando nasceu.
PRIMEIRO: dict[str, str] = {}
RE_NIPC = re.compile(r"(?<!\d)(5\d{8})(?!\d)")


def estimar_nascimento() -> dict[str, str]:
    """Os NIPC das sociedades (começados por 5) são atribuídos por ordem. Para cada bloco de
    10 000 números, o 3.º primeiro-contrato mais antigo dá uma boa estimativa de quando o bloco
    começou a ser usado. Só confiamos nos blocos que começaram depois do primeiro ano do BASE."""
    blocos: dict[str, list[str]] = collections.defaultdict(list)
    for nif, d in PRIMEIRO.items():
        blocos[nif[:5]].append(d)
    if not blocos:
        return {}
    todas = sorted(PRIMEIRO.values())
    inicio = todas[len(todas) // 20]  # quando o BASE passa a ter volume (as empresas antigas aparecem todas aí)
    limite = f"{int(inicio[:4]) + 1}{inicio[4:]}"
    est = {b: sorted(ds)[2] for b, ds in blocos.items() if len(ds) >= 15}
    # Um bloco não pode ter começado depois de um bloco seguinte.
    menor = "9999"
    for b in sorted(est, reverse=True):
        menor = min(menor, est[b])
        est[b] = menor
    confiaveis = {b: d for b, d in est.items() if d >= limite}
    print(f"Nascimento das empresas: {len(est)} blocos, {len(confiaveis)} depois de {limite}; "
          f"exemplos: {[(b, est[b]) for b in sorted(est) if b >= '513'][::8][:25]}")
    return confiaveis


def processar(caminhos: list[Path], nifs_alvo: set[str] | None, nomes_cfg: dict[str, str]) -> dict[str, dict]:
    """Devolve {nif_camara: {"nome":..., "contratos":[...]}}."""
    camaras: dict[str, dict] = {}
    # Plano B: reconhecer a câmara pelo nome quando o NIF não aparece no texto.
    padroes_nome = {
        nif: re.compile(rf"\b(municipio|camara municipal) (de|do|da|dos|das) {re.escape(norm(nome))}\b")
        for nif, nome in nomes_cfg.items()
    } if nifs_alvo else {}
    for i, caminho in enumerate(caminhos):
        print(f"- {caminho.name}", flush=True)
        df = ler(caminho)
        c = mapear_colunas(df.columns)
        if i == len(caminhos) - 1:
            diagnostico(df, c, nomes_cfg)
        for linha in df.itertuples(index=False):
            reg = dict(zip(df.columns, linha))
            fr = reg.get(c["adjudicatario"])
            if isinstance(fr, str) and "5" in fr:
                d0 = data_iso(reg.get(c["data"]))
                if d0 and d0 >= "2008":
                    for n5 in RE_NIPC.findall(fr):
                        if d0 < PRIMEIRO.get(n5, "9999"):
                            PRIMEIRO[n5] = d0
            bruto = reg.get(c["adjudicante"])
            adj = entidades(bruto)
            alvo = [
                (nif, nome) for nif, nome in adj
                if (nif in nifs_alvo if nifs_alvo else (nif.startswith("5") and RE_CAMARA.match(nome)))
            ]
            if not alvo and padroes_nome and isinstance(bruto, str):
                t = norm(bruto)
                alvo = [(nif, nomes_cfg[nif]) for nif, rx in padroes_nome.items() if rx.search(t)]
            if not alvo:
                continue
            fornecedores = entidades(reg.get(c["adjudicatario"]))
            valor = preco(reg.get(c["preco"]))
            data = data_iso(reg.get(c["data"]))
            if valor is None or data is None:
                continue
            # Pessoas singulares: nem nome nem NIF saem do pipeline; fica um código anónimo.
            forn = [
                ["P" + hashlib.sha256(nif.encode()).hexdigest()[:8], "Pessoa singular"]
                if pessoa_singular(nif) else [nif or ("X:" + norm(nome)[:60]), nome or "Desconhecido"]
                for nif, nome in fornecedores
            ] or [["", "Desconhecido"]]
            g = lambda k: reg.get(c[k]) if k in c else None
            cod_cpv, desc_cpv, area = cpv(g("cpv"))
            efetivo = preco_efetivo(valor, preco(g("preco_efetivo")))
            base = preco(g("preco_base"))
            contrato = [
                data,
                round(valor, 2),
                procedimento(g("procedimento")),
                forn[0][0],
                forn[0][1],
                texto(g("objeto"), 200),
                texto(g("id"), 20),
                area,
                cod_cpv,
                desc_cpv,
                round(base, 2) if base else None,
                round(efetivo, 2) if efetivo else None,
                contar_concorrentes(g("concorrentes")),
                texto(g("tipo"), 60),
                texto(g("fundamento"), 200),
                texto(g("causas_preco"), 200),
                texto(g("prazo"), 40),
                texto(g("local"), 120),
                texto(g("base_legal"), 160),  # artigo do CCP invocado (ex.: 20.º n.º 1 d))
                texto(g("procedimento"), 80),
            ]
            m_nuts = RE_NUTS.search(bruto) if isinstance(bruto, str) else None
            for nif, nome in alvo:
                cam = camaras.setdefault(nif, {"nomes": collections.Counter(), "nuts": collections.Counter(), "contratos": {}})
                cam["nomes"][nome] += 1
                if m_nuts:
                    cam["nuts"][m_nuts.group(1).strip()] += 1
                chave = contrato[6] or f"{data}|{valor}|{forn[0][0]}|{contrato[5][:40]}"
                cam["contratos"][chave] = contrato  # remove duplicados entre ficheiros
    return camaras


# Alguns contratos vêm com a região "PORTUGAL" (nível NUTS I): ignora-se; sem outra, usa-se esta tabela.
REGIAO_MANUAL = {"505311313": "Alentejo Litoral", "506657957": "Região de Coimbra", "501834117": "Alentejo Central", "512074771": "Região Autónoma dos Açores"}
MINUSCULAS = {"de", "da", "do", "das", "dos", "e", "a", "o"}


def arranjar_nome(nome: str) -> str:
    """Nomes todos em maiúsculas (AROUCA, VENDAS NOVAS) passam a "Arouca", "Vendas Novas"."""
    if not nome.isupper():
        return nome
    palavras = nome.lower().split(" ")
    return " ".join(p if (i and p in MINUSCULAS) else p[:1].upper() + p[1:] for i, p in enumerate(palavras))


def escolher_regiao(nuts, nif: str) -> str:
    for r, _ in nuts.most_common():
        if r.strip().upper() != "PORTUGAL":
            return r
    return REGIAO_MANUAL.get(nif, "")


def escrever(camaras: dict[str, dict], nomes_cfg: dict[str, str]) -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    hoje = dt.date.today().isoformat()
    indice = []
    nascimento = estimar_nascimento()
    for nif, cam in camaras.items():
        bruto = cam["nomes"].most_common(1)[0][0] if cam["nomes"] else nif
        cam["nome"] = nomes_cfg.get(nif) or arranjar_nome(re.sub(r"\s*[-–]\s*c[aâ]mara municipal\s*$", "", RE_PREFIXO.sub("", bruto).strip(), flags=re.I) or bruto)
        cam["regiao"] = escolher_regiao(cam["nuts"], nif)
    # Nomes repetidos (ex.: Calheta na Madeira e nos Açores) levam a região.
    contagem = collections.Counter(c["nome"] for c in camaras.values())
    for cam in camaras.values():
        if contagem[cam["nome"]] > 1:
            cam["nome"] = f'{cam["nome"]} ({cam["regiao"] or "?"})'
    for nif, cam in sorted(camaras.items(), key=lambda kv: norm(kv[1]["nome"])):
        contratos = sorted(cam["contratos"].values(), key=lambda x: x[0])
        if len(contratos) < MIN_CONTRATOS and nif not in nomes_cfg:
            continue
        nome = cam["nome"]
        doc = {
            "nif": nif,
            "nome": nome,
            "regiao": cam["regiao"],
            "atualizado": hoje,
            "fonte": "Portal BASE (IMPIC), via dados.gov.pt",
            "colunas": ["data", "valor", "procedimento", "nif_fornecedor", "fornecedor", "objeto", "id_base",
                        "area", "cpv", "cpv_desc", "preco_base", "preco_efetivo", "n_concorrentes",
                        "tipo_contrato", "fundamento", "causas_preco", "prazo", "local", "base_legal", "procedimento_original"],
            "contratos": contratos,
        }
        # Empresas que ganharam contratos até 2 anos depois de nascer (data estimada pelo NIPC).
        novas = {}
        for ct in contratos:
            f = ct[3]
            est = nascimento.get(f[:5]) if RE_NIPC.fullmatch(f or "") else None
            if est:
                est = min(est, PRIMEIRO.get(f, est))  # nunca depois do primeiro contrato da própria empresa
            if est and (dt.date.fromisoformat(ct[0][:10]) - dt.date.fromisoformat(est[:10])).days <= 730:
                novas[f] = [est, PRIMEIRO.get(f, "")]
        if nascimento:
            doc["empresas_novas"] = novas
        (SAIDA / f"{nif}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
        # Resumo dos últimos 5 anos com contratos, para o mapa de comparação.
        anos5 = sorted({c[0][:4] for c in contratos})[-5:]
        recentes = [c for c in contratos if c[0][:4] in anos5]
        v5 = sum(c[1] for c in recentes)
        ad5 = sum(c[1] for c in recentes if c[2] == "Ajuste direto")
        indice.append({"nif": nif, "nome": nome, "regiao": cam["regiao"], "n": len(contratos),
                       "v5": round(v5), "ad5": round(ad5 / v5, 3) if v5 else 0, "anos5": [anos5[0], anos5[-1]] if anos5 else []})
        if nif in nomes_cfg or len(indice) % 50 == 0:
            print(f"  {nome}: {len(contratos)} contratos")
    print(f"{len(indice)} câmaras escritas")
    (SAIDA / "index.json").write_text(
        json.dumps({"atualizado": hoje, "municipios": indice}, ensure_ascii=False, indent=1)
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--todos", action="store_true", help="todas as câmaras municipais encontradas")
    ap.add_argument("--ficheiros", nargs="*", type=Path, help="usar ficheiros locais em vez de descarregar")
    args = ap.parse_args()

    cfg = json.loads((RAIZ / "pipeline" / "municipios.json").read_text())
    nomes_cfg = {m["nif"]: m["nome"] for m in cfg}
    alvo = None if args.todos else set(nomes_cfg)

    if args.ficheiros:
        caminhos = args.ficheiros
    else:
        recursos = listar_recursos()
        print(f"{len(recursos)} ficheiros no dados.gov.pt")
        caminhos = [descarregar(r) for r in recursos]

    camaras = processar(caminhos, alvo, nomes_cfg)
    if not camaras:
        print("Nenhum contrato encontrado para os concelhos pedidos.", file=sys.stderr)
        return 1
    escrever(camaras, nomes_cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
