"""Quem falou em cada reunião e de que assunto, pelo texto das atas inteiras (robo/ler_atas.py).

gerar.py chama analisar(ESTADO, META, TSE, VIDX) e põe o resultado em IX.falas.
A conta é feita por computador a partir de atas escaneadas: pode ter pequenos erros.
"""
import gzip, json, os, re
from collections import Counter, defaultdict

import presenca as P

VERBOS = (r"fal(ou|a)|diss(e|er)|coment(ou|a)|pedi(u|r)|cobr(ou|a)|destac(ou|a)|solicit(ou|a)|ressalt(ou|a)|agradece(u|r)|parabeniz(ou|a)|"
          r"question(ou|a)|registr(ou|a)|manifest(ou|a)|lembr(ou|a)|afirm(ou|a)|explic(ou|a)|inform(ou|a)|"
          r"us(ou|a) (d)?a palavra|fe[zs] uso da palavra|ocup(ou|a) a tribuna|discurs(ou|a)|defende(u|r)|critic(ou|a)|denunci(ou|a)|"
          r"apresent(ou|a)|cumpriment(ou|a)|relat(ou|a)|reiter(ou|a)|sugeri(u|r)|enfatiz(ou|a)|argument(ou|a)|esclarece(u|r)|convid(ou|a)|"
          r"pronunci(ou|a)|ponder(ou|a)|requere(u|r)|indag(ou|a)|ressalv(ou|a)|observ(ou|a)|abord(ou|a)|propô|prop(õe|os)|aparte|em aparte|encaminh(ou|a)")
ROTINA = re.compile(r"justificativa de aus|justificar (a )?aus|licen[cç]a para|ausentar-se|retirada de pauta|pedido de vista$", re.I)
TEMAS = {
    "Saúde": r"sa[uú]de|hospital|hospitais|\bupa\b|policl[ií]nica|posto de sa|m[eé]dic|\bsus\b|pronto.socorro|\bhmc\b|leito|vacina|rem[eé]dio|medicament",
    "Educação": r"escola|educa[cç][aã]o|creche|professor|alun|\bemeb\b|\bcmei\b|merenda|ensino",
    "Contas e fiscalização da Prefeitura": r"or[cç]amento|\bloa\b|\bldo\b|fiscaliz|licita[cç]|contrato|tribunal de contas|\btce\b|\bcpi\b|empenho|d[ií]vida|presta[cç][aã]o de contas|transpar[eê]ncia",
    "Servidores públicos": r"servidor|servidores|concurso|\brga\b|piso salarial|plano de cargos|folha de pagamento|aposentad",
    "Transporte e trânsito": r"[oô]nibus|transporte|tr[aâ]nsito|sem[aá]foro|\bbrt\b|\bvlt\b|mobilidade|tarifa",
    "Impostos e taxas": r"\biptu\b|\biss\b|imposto|taxa de|tributo|tribut[aá]ri",
    "Obras e bairros": r"asfalto|pavimenta|\bobras?\b|drenagem|buraco|ilumina[cç][aã]o|recape|cascalh|patrol|ponte|viaduto|cal[cç]ada",
    "Cultura, esporte e lazer": r"cultura|esporte|lazer|festival|\bfesta\b|pra[cç]a|parque|cururu|siriri|campeonato|atleta",
    "Segurança pública": r"seguran[cç]a p[uú]blica|pol[ií]cia|guarda municipal|viol[eê]ncia|crime|assalto|roubo",
    "Meio ambiente e limpeza urbana": r"meio ambiente|\blixo\b|limpeza|coleta de|[aá]rvore|queimada|rio cuiab|ro[cç]ada|entulho|saneamento",
    "Mulheres": r"\bmulher(es)?\b|feminic[ií]dio|viol[eê]ncia dom[eé]stica|maria da penha",
    "Assistência social": r"assist[eê]ncia social|\bcras\b|\bcreas\b|vulnerab|\bfome\b|cesta b[aá]sica|situa[cç][aã]o de rua",
    "Pessoas com deficiência": r"defici[eê]ncia|\bpcd\b|autis|\btea\b|acessibilidade",
    "Causa animal": r"\banimal\b|\banimais\b|castra[cç]|\bc[aã]es\b|\bgatos?\b|maus.tratos",
    "Moradia": r"moradia|habita[cç][aã]o|regulariza[cç][aã]o fundi|loteamento|casa pr[oó]pria|\bminha casa\b",
    "Pessoas idosas": r"\bidos[oa]s?\b|terceira idade",
}
TEMAS_RE = {k: re.compile(v, re.I) for k, v in TEMAS.items()}
MENCAO = re.compile(r"(?<![A-Za-zÀ-ú])(Presidente\W{0,6})?(?:[OoAa]\s+)?(?:Senhor(?:a)?\s+)?Vereador(?:a)?\s+"
                    r"([A-ZÁÉÍÓÚÂÊÔÃÕÇ][\wÀ-ú.'’-]*(?:\s+(?:[A-ZÁÉÍÓÚÂÊÔÃÕÇ0-9][\wÀ-ú.'’-]*|de|da|do|dos|das)){0,4})")


def limpar(t):
    t = re.sub(r"\[\[página \d+\]\]", " ", t)
    t = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", t)
    return re.sub(r"\s+", " ", t)


def quem(nome, A):
    w = nome.split()
    for n in range(min(4, len(w)), 0, -1):
        vid, _ = P.achar(" ".join(w[:n]), A)
        if vid:
            return vid
    return None


LISTA = re.compile(r"(?:fizeram uso da palavra|usaram (?:d)?a palavra|fizeram uso da tribuna|ocuparam a tribuna|utilizaram a orat[oó]ria|fizeram uso da orat[oó]ria)[^:]{0,60}?(?:a saber)?\s*:\s*([^.]{3,600})"
                   r"|contribui[cç][oõ]es d[oa]s? (?:Edis|Vereador[ae]s?)\s+([^.;]{3,300})"
                   r"|(?:fez uso da palavra|usou da palavra|ocupou a tribuna)\s+[oa]\s+(?:Senhor[a]?\s+)?Vereador[a]?\s+([^.,;(]{3,60})", re.I)


def nomes_lista(trecho, A):
    trecho = re.sub(r"\([^)]*\)", " ", trecho)
    out = []
    for parte in re.split(r",|\se\s|;", trecho):
        parte = re.sub(r"^\s*(Presidente|Vereador[a]?|Edis?)\s+", "", parte.strip())
        if len(parte) < 3:
            continue
        vid = quem(parte, A)
        if vid:
            out.append(vid)
    return out


def falas_da_ata(texto, A):
    """{id do vereador: [trechos em que ele fala]}.
    As atas de Cuiabá trazem a lista de quem usou a palavra em cada fase (Pequeno e Grande Expediente)
    e, às vezes, o que o vereador disse (questão de ordem, aparte)."""
    t = limpar(texto)
    t = re.sub(r"\b(Dra|Dr|Profa|Prof|T|Cel|Ten|Sgt|Jr|Sto|Sta)\.\s*", r"\1 ", t)
    out = defaultdict(list)
    for m in LISTA.finditer(t):
        grupo_txt = next(g for g in m.groups() if g)
        fase = re.search(r"(Pequeno|Grande) Expediente|Explica[cç][oõ]es Pessoais|Tribuna Livre|Ordem do Dia", t[max(0, m.start() - 160):m.start()], re.I)
        rot = ("Usou a palavra no " + fase.group(0)) if fase else "Usou a palavra"
        for vid in nomes_lista(grupo_txt, A):
            out[vid].append(rot + ".")
    ini = re.search(r"\b(Às|As)\s+\d{1,2}h|declarou aberta", t)
    t = t[ini.start():] if ini else t
    ms = list(MENCAO.finditer(t))
    for i, m in enumerate(ms):
        if m.group(1):          # "Presidente — Vereadora Fulana": fala de quem conduz a sessão, não conta
            continue
        depois = t[m.end():m.end() + 90]
        if not re.search(r"^\W{0,3}(?:\w+\W+){0,6}?(?:" + VERBOS + r")\b", depois, re.I):
            continue
        vid = quem(m.group(2), A)
        if not vid:
            continue
        fim = ms[i + 1].start() if i + 1 < len(ms) else len(t)
        trecho = t[m.start():min(fim, m.start() + 700)].strip()
        if ROTINA.search(trecho[:200]):
            continue
        out[vid].insert(0, trecho)
    return out


def analisar(estado, meta, tse, vidx, pres_sessoes):
    pasta = os.path.join(estado, "atas_texto")
    arq = os.path.join(pasta, "indice.json")
    if not os.path.exists(arq):
        return None
    indice = json.load(open(arq, encoding="utf-8"))
    sit = {}
    if os.path.exists(os.path.join(pasta, "situacao.json")):
        sit = json.load(open(os.path.join(pasta, "situacao.json"), encoding="utf-8"))
    A = P.apelidos(meta, tse)
    # período de mandato de cada um, pela presença nas atas das sessões ordinárias
    periodo = {}
    for s in pres_sessoes.values():
        if not s.get("ok") or not s.get("data"):
            continue
        for vid in list(s.get("pres") or []) + [k for k, m in (s.get("aus") or {}).items() if m != "l"]:
            a, b = periodo.get(str(vid), (s["data"], s["data"]))
            periodo[str(vid)] = (min(a, s["data"]), max(b, s["data"]))
    ultima = max((m.get("data") or "" for m in indice.values()), default="")
    falou, temas_v, exemplos = Counter(), defaultdict(Counter), defaultdict(list)
    no_periodo = Counter()
    datas = {}
    for sid, m in indice.items():
        d = m.get("data") or ""
        datas[sid] = d
        try:
            texto = gzip.open(os.path.join(pasta, f"{sid}.txt.gz"), "rt", encoding="utf-8").read()
        except Exception:
            continue
        F = falas_da_ata(texto, A)
        for vid, (a, b) in periodo.items():
            if a <= d <= (ultima if b >= max(x[1] for x in periodo.values()) else b):
                no_periodo[vid] += 1
        for vid, trechos in F.items():
            vid = str(vid)
            falou[vid] += 1
            junto = " ".join(trechos)
            for tema, rx in TEMAS_RE.items():
                if len(rx.findall(junto)) >= 2:
                    temas_v[vid][tema] += 1
            exemplos[vid].append([d, m.get("tipo") or "Sessão", trechos[0][:320] + ("…" if len(trechos[0]) > 320 else ""), m.get("url")])
    v = {vid: [n, max(n, no_periodo.get(vid, 0))] for vid, n in falou.items()}
    tot_temas = Counter()
    for c in temas_v.values():
        tot_temas.update(c)
    top = sorted(((vidx[int(vid)], n, t) for vid, (n, t) in v.items() if int(vid) in vidx and t >= 10), key=lambda x: -x[1] / x[2])[:3]
    return {"natas": len(indice), "total": sit.get("total") or len(indice), "v": v, "vt": {k: dict(c) for k, c in temas_v.items()},
            "ex": {vid: sorted(x, key=lambda e: e[0], reverse=True)[:5] for vid, x in exemplos.items()},
            "top": [list(x) for x in top], "tema": tot_temas.most_common(1)[0][0] if tot_temas else None,
            "temas": [k for k, _ in tot_temas.most_common()] or list(TEMAS)}
