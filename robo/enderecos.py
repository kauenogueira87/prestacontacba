"""Acha rua, bairro e tipo de pedido no texto (ementa) de cada proposta.

Regra única, por palavras, aplicada igual a todas as propostas.
"""
import re, unicodedata

def sem_acento(s):
    s = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in s if unicodedata.category(c) != "Mn")

def base(s):
    s = sem_acento(s).lower()
    s = re.sub(r"[“”\"'´`’‘]", " ", s)
    s = re.sub(r"[º°ª]", "", s)
    s = re.sub(r"\bres\.\s*", "residencial ", s)
    s = re.sub(r"\bjd\.\s*", "jardim ", s)
    s = re.sub(r"\bdr\.?\s+", "doutor ", s)
    ab = {"ver": "vereador", "hist": "historiador", "pres": "presidente", "gov": "governador", "cel": "coronel", "prof": "professor",
          "des": "desembargador", "dep": "deputado", "eng": "engenheiro", "sen": "senador", "pe": "padre", "sto": "santo", "sta": "santa",
          "mal": "marechal", "gal": "general", "cap": "capitao", "ten": "tenente", "sgt": "sargento", "com": "comendador"}
    s = re.sub(r"\b(" + "|".join(ab) + r")\.\s*", lambda m: ab[m.group(1)] + " ", s)
    s = re.sub(r"\br\s*:\s*", "rua ", s)
    s = re.sub(r"\bdr(?=[a-z])", "doutor ", s) if False else s
    return re.sub(r"\s+", " ", s).strip()

# ---------- tipo de pedido ----------
PEDIDOS = [  # (código, nome, padrão) — vale o primeiro que bater, nesta ordem
    ("buraco", "Tapa-buraco e asfalto", r"buraco|asfalt|pavimenta|recape|malha viaria|capa asfaltica|micro.?revestimento"),
    ("terra", "Patrolamento e cascalho", r"patrol|cascalh|encascalh|terraplan|nivelamento"),
    ("luz", "Iluminação pública", r"ilumina|lampada|luminaria|\bled\b|\bleds\b|poste|braco de luz|bracos de luz|refletor"),
    ("bueiro", "Bueiros e drenagem", r"bueiro|boca de lobo|bocas de lobo|manilha|drenagem|galeria pluvial|aguas pluviais|pluvia|escoamento|alagamento|desobstru"),
    ("esgoto", "Água e esgoto", r"esgoto|vazamento|rede de agua|abastecimento de agua|falta de agua|saneamento|fossa"),
    ("poda", "Poda e árvores", r"\bpoda|arvore|galhos|supressao"),
    ("limpeza", "Limpeza, roçada e lixo", r"limpeza|lixo|entulho|rocad|rocagem|capina|varricao|coleta|caiacao|residuos|mato\b|mutirao|cata.?treco"),
    ("transito", "Sinalização e trânsito", r"sinaliza|faixa de pedestre|faixas de pedestre|faixa elevada|quebra.?mola|lombada|redutor de velocidade|semaforo|placa|rotatoria"),
    ("calcada", "Calçada, meio-fio e obras", r"calcada|meio.?fio|sarjeta|ponte|passarela|construcao|reforma|obra"),
    ("praca", "Praças, parques e quadras", r"\bpraca|parque|quadra de esporte|quadra poliesportiva|academia ao ar livre|playground"),
]
PEDIDOS_RE = [(c, n, re.compile(p)) for c, n, p in PEDIDOS]
NOMES_PEDIDO = {c: n for c, n, _ in PEDIDOS} | {"outro": "Outros pedidos"}

def tipo_pedido(texto_base):
    for c, _, p in PEDIDOS_RE:
        if p.search(texto_base):
            return c
    return "outro"

# ---------- rua ----------
PREF = r"(rua|avenida|av|travessa|tv|alameda|estrada|rodovia|praca|beco|viela)"
PARA = (r"(?=,|;|\.(?!\w)|\s-\s|\s–\s|–|\(|:|\bn\s*[o°º]?\.?\s*\d|\bno?\s*[°º]|\bnumero\b|\bn\.?\s*\d|\b(no|do|da|em|ao|na)\s+bairro\b|\bbairro\b"
        r"|\bem toda\b|\bem todo\b|\bem toda a\b|\blocaliz|\besquina\b|\bproxim|\bem frente\b|\bao lado\b|\bnesta\b|\bem cuiaba\b|\bcuiaba\b"
        r"|\bentre\b|\bquadra\b|\bqd\b|\blote\b|\bs/n\b|\bsetor\b|\bno cpa\b|\bpara\b|\bcom\b|\bque\b|\bonde\b|\bperimetro\b|\bextensao\b|\bem\b|$)")
RUA_RE = re.compile(r"(?<![a-z])" + PREF + r"\.?\s*:?\s*(?!s\b|das\b|dos\b)([a-z0-9][a-z0-9 .\-/]*?)\s*" + PARA)
CANON = {"av": "avenida", "tv": "travessa"}
ROMANOS = {str(i): r for i, r in enumerate(["", "i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"]) if i}

def rua_norm(pref, nome):
    pref = CANON.get(pref, pref)
    nome = re.sub(r"\s+", " ", nome.replace(".", " ").strip(" -/"))
    nome = re.sub(r"^(dr|doutor|prof|professor|vereador|ver|cel|coronel|gov|governador|des|desembargador|dep|deputado|eng|engenheiro|pe|padre|sen|senador)\s+", lambda m: {"dr": "doutor", "prof": "professor", "ver": "vereador", "cel": "coronel", "gov": "governador", "des": "desembargador", "dep": "deputado", "eng": "engenheiro", "pe": "padre", "sen": "senador"}.get(m.group(1), m.group(1)) + " ", nome)
    if not nome or len(nome) > 60:
        return None
    return f"{pref} {nome}"

def achar_rua(tb):
    for m in RUA_RE.finditer(tb):
        r = rua_norm(m.group(1), m.group(2))
        if r and not re.match(r"(praca|beco|viela) (na|da|do|no) (rua|avenida)", r):
            return r
    return None

# ---------- bairro ----------
BAIRRO_RE = re.compile(r"\b(?:bairros?|comunidade)\s*:?\s*(?!de |do |da |dos |das )([a-z0-9][a-z0-9 .\-/]*?)\s*"
    r"(?=,|;|\.(?!\w)|\s-\s|\s–\s|–|\(|:|\b(na|no|nas|nos|em|nesta|neste|(?<!parque )(?<!jardim )(?<!nova )(?<!vila )cuiaba|proxim|para|localiz|com|que|onde|esquina|entre|ao lado|em frente|regiao|municipio|a ser|anualmente|comemorad|celebrad|realizad)\b|\bmt\b|$)")
CPA_RE = re.compile(r"\b(cpa\s*(?:[ivx]+|\d)(?:\s*setor\s*(?:[ivx]+|\d))?)\b")

def bairro_norm(s):
    s = re.sub(r"\s+", " ", s.replace(".", " ")).strip(" -/")
    s = re.sub(r"^jd\b", "jardim", s)
    s = re.sub(r"^res\b", "residencial", s)
    s = re.sub(r"^conj\b", "conjunto", s)
    toks = s.split(" ")
    out = []
    for i, t in enumerate(toks):
        nxt = toks[i+1] if i + 1 < len(toks) else ""
        if t in ROMANOS and i > 0 and nxt not in ("de", "do", "da"):
            t = ROMANOS[t]
        out.append(t)
    s = " ".join(out)
    if not s or len(s) > 50 or s in ("cuiaba", "centro de cuiaba", "local", "mesmo", "citado", "acima", "supracitado"):
        return None
    return s

def achar_bairro(tb):
    m = BAIRRO_RE.search(tb)
    if m:
        b = bairro_norm(m.group(1))
        if b:
            return b
    m = CPA_RE.search(tb)
    if m:
        return bairro_norm(re.sub(r"cpa\s*", "cpa ", m.group(1)))
    return None

def analisar(ementa):
    tb = base(ementa)
    return achar_rua(tb), achar_bairro(tb), tipo_pedido(tb)

def generica(rua):
    """Rua sem nome próprio (Rua A, Rua 12): só vale junto com o bairro."""
    nome = rua.split(" ", 1)[1] if rua and " " in rua else ""
    return len(nome) <= 3 or bool(re.fullmatch(r"[a-z]?\d+[a-z]?|[a-z]-?\d*|(um|dois|tres|quatro|cinco|seis|sete|oito|nove|dez|projetada|publica|existente)( .*)?", nome))

def exibir(s):
    """Nome para mostrar: primeira letra maiúscula em cada palavra, exceto conectivos."""
    peq = {"de", "da", "do", "das", "dos", "e"}
    return " ".join(w.upper() if re.fullmatch(r"[ivx]+|cpa|[a-z]", w) and w not in peq else (w if w in peq else w.capitalize()) for w in s.split())
