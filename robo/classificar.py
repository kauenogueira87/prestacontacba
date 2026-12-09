"""Regra única de classificação das propostas da Câmara de Cuiabá.

Cada proposta cai em exatamente um grupo. A regra olha primeiro o TIPO oficial
e, só para os tipos que misturam assuntos, o TEXTO DA EMENTA (resumo oficial).
A ordem das checagens é fixa e vale igual para todos os vereadores.
"""
import re, unicodedata

GRUPOS = {
    "bairro": "Pedidos de melhoria nos bairros",
    "cobranca": "Perguntas e cobranças",
    "homenagem": "Homenagens",
    "lei": "Propostas de lei",
    "outros": "Outros",
}

def norm(s):
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s.lower()).strip()

# Tipos que decidem sozinhos o grupo
POR_TIPO = {
    116: ("bairro", "Tipo oficial: Indicação (pedido à Prefeitura)"),
    125: ("cobranca", "Tipo oficial: Requerimento de Informações"),
    126: ("cobranca", "Tipo oficial: Requerimento de Convocação de autoridade"),
    132: ("cobranca", "Tipo oficial: Requerimento de CPI"),
    133: ("cobranca", "Tipo oficial: Requerimento de Comissão Processante"),
    159: ("cobranca", "Tipo oficial: Requerimento de Processo Ético"),
    135: ("homenagem", "Tipo oficial: Moção de Aplausos"),
    137: ("homenagem", "Tipo oficial: Moção de Congratulação"),
    140: ("homenagem", "Tipo oficial: Moção de Pesar"),
    129: ("homenagem", "Tipo oficial: Requerimento de Sessão Solene"),
    138: ("outros", "Tipo oficial: Moção de Repúdio"),
    124: ("outros", "Tipo oficial: Requerimento de Audiência Pública"),
    128: ("outros", "Tipo oficial: Requerimento de Comissão Especial"),
    130: ("outros", "Tipo oficial: Requerimento de Sessão Especial"),
    131: ("outros", "Tipo oficial: Requerimento de Sessão Itinerante"),
    134: ("outros", "Tipo oficial: Requerimento de Grande Expediente"),
    119: ("outros", "Tipo oficial: Requerimento de Urgência"),
    120: ("outros", "Tipo oficial: Requerimento de Urgência"),
}

# Tipos de proposta de lei (viram "Propostas de lei" se não forem homenagem)
TIPOS_LEI = {103: "Projeto de Lei", 101: "Projeto de Lei Complementar",
             107: "Proposta de Emenda à Lei Orgânica", 113: "Projeto de Lei Substitutivo",
             108: "Emenda a outro projeto"}

# Palavras da ementa que indicam homenagem. Cada linha: (motivo mostrado, padrão)
HOMENAGEM = [
    ("nome de rua, praça ou prédio público", r"\bdenomin|\bda nome\b|\bdar nome\b|\bconfere (o )?nome\b|\batribui (o )?nome\b"),
    ("data comemorativa", r"\binstitui (o |a )?(dia|semana|mes|ano|data)\b|\bdia municipal\b|\bsemana municipal\b|\bmes municipal\b|\bcalendario oficial\b|\bcalendario de eventos\b|\bdata comemorativa\b"),
    ("título, medalha ou honraria", r"(?<!a )\btitulo (de|honorifico|honorario)\b|\bcidada(o|ania) (honorari|cuiaban)|\bcomenda\b|\bmedalha\b|\bhonra ao merito\b|\bordem do merito\b|\bhonorific"),
    ("parabéns, aplauso ou pesar", r"\bmocao de (aplauso|congratula|pesar)|\bvoto de (pesar|congratula|aplauso)|\bhomenag"),
    ("prêmio ou diploma de honra", r"\b(cria|institui|concede) (o |a )?(diploma|premio|premiacao)\b"),
]
HOMENAGEM = [(m, re.compile(p)) for m, p in HOMENAGEM]
UTILIDADE = re.compile(r"\butilidade publica\b")
INFORMACAO = re.compile(r"\binforma(c|ç)|\besclarec|\bconvoca|\bcpi\b|\bcomissao parlamentar de inquerito")

def classificar(tipo, ementa):
    """Devolve (grupo, motivo)."""
    if tipo in POR_TIPO:
        return POR_TIPO[tipo]
    e = norm(ementa)
    for motivo, pad in HOMENAGEM:
        if pad.search(e):
            return "homenagem", f"Ementa fala de {motivo}"
    if UTILIDADE.search(e):
        return "outros", "Ementa declara entidade de utilidade pública"
    if tipo in TIPOS_LEI:
        return "lei", f"Tipo oficial: {TIPOS_LEI[tipo]}"
    if tipo == 117 and INFORMACAO.search(e):
        return "cobranca", "Requerimento antigo que pede informação ou convocação"
    if tipo == 136:
        return "outros", "Tipo oficial: Moção de Apoio"
    return "outros", "Não se encaixa nos outros grupos"
