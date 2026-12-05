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
}

RE_ENTIDADE = re.compile(r"(\d{9})\s*-\s*([^|\n;]+)")
RE_CAMARA = re.compile(r"^(munic[ií]pio|c[aâ]mara municipal)\b", re.I)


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


def entidades(txt) -> list[tuple[str, str]]:
    if not isinstance(txt, str):
        return []
    return [(nif, nome.strip()) for nif, nome in RE_ENTIDADE.findall(txt)]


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


def pessoa_singular(nif: str) -> bool:
    # NIF começado por 1, 2 ou 3 = pessoa singular. Não mostramos nomes de pessoas (RGPD).
    return nif[:1] in {"1", "2", "3"}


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


def processar(caminhos: list[Path], nifs_alvo: set[str] | None) -> dict[str, dict]:
    """Devolve {nif_camara: {"nome":..., "contratos":[...]}}."""
    camaras: dict[str, dict] = {}
    for caminho in caminhos:
        print(f"- {caminho.name}", flush=True)
        df = ler(caminho)
        c = mapear_colunas(df.columns)
        for linha in df.itertuples(index=False):
            reg = dict(zip(df.columns, linha))
            adj = entidades(reg.get(c["adjudicante"]))
            alvo = [
                (nif, nome) for nif, nome in adj
                if (nif in nifs_alvo if nifs_alvo else RE_CAMARA.match(nome))
            ]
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
                if pessoa_singular(nif) else [nif, nome]
                for nif, nome in fornecedores
            ] or [["", "Desconhecido"]]
            contrato = [
                data,
                round(valor, 2),
                procedimento(reg.get(c["procedimento"])),
                forn[0][0],
                forn[0][1],
                str(reg.get(c["objeto"], "") or "")[:200] if "objeto" in c else "",
                str(reg.get(c["id"], "") or "") if "id" in c else "",
            ]
            for nif, nome in alvo:
                cam = camaras.setdefault(nif, {"nome": nome, "contratos": {}})
                chave = contrato[6] or f"{data}|{valor}|{forn[0][0]}|{contrato[5][:40]}"
                cam["contratos"][chave] = contrato  # remove duplicados entre ficheiros
    return camaras


def escrever(camaras: dict[str, dict], nomes_cfg: dict[str, str]) -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    hoje = dt.date.today().isoformat()
    indice = []
    for nif, cam in sorted(camaras.items(), key=lambda kv: nomes_cfg.get(kv[0], kv[1]["nome"])):
        contratos = sorted(cam["contratos"].values(), key=lambda x: x[0])
        nome = nomes_cfg.get(nif, cam["nome"])
        doc = {
            "nif": nif,
            "nome": nome,
            "atualizado": hoje,
            "fonte": "Portal BASE (IMPIC), via dados.gov.pt",
            "colunas": ["data", "valor", "procedimento", "nif_fornecedor", "fornecedor", "objeto", "id_base"],
            "contratos": contratos,
        }
        (SAIDA / f"{nif}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
        indice.append({"nif": nif, "nome": nome, "n": len(contratos)})
        print(f"  {nome}: {len(contratos)} contratos")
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

    camaras = processar(caminhos, alvo)
    if not camaras:
        print("Nenhum contrato encontrado para os concelhos pedidos.", file=sys.stderr)
        return 1
    escrever(camaras, nomes_cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
