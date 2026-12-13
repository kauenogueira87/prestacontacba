"""Regras para as leis aprovadas e as emendas ao orçamento (usadas por gerar.py)."""
import re, unicodedata


def _n(s):
    s = "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s.upper())


# ---------- leis ----------
TIPOS_LEI = {5: "Lei", 3: "Lei Complementar", 1: "Emenda à Lei Orgânica"}
NAO_CONTA = [
    ("nome", r"\bDENOMIN|\bDA NOME\b|\bDA O NOME\b|\bNOMEIA\b|\bRENOMEIA\b"),
    ("titulo", r"\bTITULO\b|\bCIDADA(O|NIA) (HONORARI|CUIABAN)|\bHONORIFIC|\bCOMENDA\b|\bMEDALHA\b|\bORDEM DO MERITO\b|\bHONRA AO MERITO\b|\bDIPLOMA\b"),
    ("utilidade", r"\bUTILIDADE PUBLICA\b"),
    ("data", r"\bCALENDARIO (OFICIAL|DE EVENTOS)\b|\bDATA COMEMORATIVA\b|\b(DIA|SEMANA|MES) MUNICIPAL\b"
             r"|\b(INSTITUI|INCLUI|CRIA)\b.{0,60}?\b(O|A|NO|NA)\s*[\"“”']?\s*(DIA|SEMANA|MES|DATA|ANO|JORNADA ANUAL)\b"),
]
NOMES_NAO_CONTA = {"nome": "nome de rua, praça ou prédio", "titulo": "título ou honraria", "utilidade": "utilidade pública", "data": "data comemorativa"}


def categoria_norma(tipo, ementa):
    """'lei' (conta), 'nome'/'titulo'/'utilidade'/'data' (não conta) ou 'outra' (decreto legislativo, resolução)."""
    e = _n(ementa)
    for k, rx in NAO_CONTA:
        if re.search(rx, e):
            return k
    return "lei" if tipo in TIPOS_LEI else "outra"


# ---------- emendas ao orçamento ----------
ORCAMENTO = re.compile(r"or[çc]ament|\bLOA\b|PLOA|diretrizes or|plurianual|fixa(r|ção|cao)? a despesa|estima a receita|emenda impositiva", re.I)


def alvo_emenda(ementa, txt=""):
    e = _n(ementa + " " + (txt or "")[:1500])
    ano = re.search(r"EXERCICIO( FINANCEIRO)?( DE)? (20\d\d)", e)
    ano = ano.group(3) if ano else ""
    if "DIRETRIZES ORCAMENTARIAS" in e or re.search(r"\bLDO\b", e):
        return ("LDO " + ano).strip()
    if "PLURIANUAL" in e or re.search(r"\bPPA\b", e):
        return "PPA"
    return ("LOA " + ano).strip()


def _valor(s):
    try:
        return float(s.replace(".", "").replace(",", "."))
    except Exception:
        return None


def destino_emenda(txt):
    """(destino, valor) lidos do texto da emenda, ou (None, None)."""
    if not txt:
        return None, None
    t = txt.replace("—", "–")
    # 1) quadro da justificativa: "ORGÃO VALOR / 16 – Secretaria Municipal de Saúde 1.444.444,44"
    m = re.search(r"[ÓO]RG[ÃA]O\s+VALOR\s*\n(.+?)\n\s*TOTAL\s+([\d.]+,\d{2})", t, re.S | re.I)
    if m:
        linhas = [re.sub(r"\s+[\d.]+,\d{2}\s*$", "", l).strip() for l in m.group(1).splitlines() if re.search(r"\d,\d{2}\s*$", l)]
        linhas = [re.sub(r"^\d+\s*[–-]\s*", "", l) for l in linhas if l]
        if linhas:
            return "; ".join(linhas)[:160], _valor(m.group(2))
    # 2) artigo que diz para onde vai o dinheiro (o que vem depois de "Art. 2")
    a2 = re.search(r"Art\.?\s*2", t)
    bloco = t[a2.start():] if a2 else t
    a3 = re.search(r"Art\.?\s*3", bloco)
    bloco = bloco[:a3.start()] if a3 else bloco[:2500]
    proj = re.search(r"Projeto/Atividade\s+\d+\s*[–-]\s*(.+?)(?:\n(?:Natureza|Fonte|Valor|Elemento)|$)", bloco, re.S)
    fun = re.search(r"Fun[çc][ãa]o\s+\d+\s*[–-]\s*([^\n]+)", bloco)
    val = re.search(r"Valor\s*(?:Total)?\s*R\$\s*([\d.]+,\d{2})", bloco)
    dest = None
    if proj:
        dest = re.sub(r"\s+", " ", proj.group(1)).strip()
        if fun and fun.group(1).strip().lower() not in dest.lower():
            dest = f"{fun.group(1).strip()} · {dest}"
    elif fun:
        dest = fun.group(1).strip()
    return (dest[:160] if dest else None), (_valor(val.group(1)) if val else None)
