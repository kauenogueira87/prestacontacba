"""Lê (OCR) as atas das sessões ordinárias e monta a presença de cada vereador.

Uso: python robo/presenca.py ANTERIOR NOVO
  ANTERIOR: pasta da última coleta boa (lê ANTERIOR/presenca.json)
  NOVO:     pasta da coleta nova (lê NOVO/atas/*.jpg e NOVO/meta.json; grava NOVO/presenca.json)

Roda no GitHub (precisa do tesseract com português). As imagens vêm do computador (robo/atas.py).
O texto lido de cada ata fica guardado, então cada ata passa pelo OCR uma vez só; a interpretação
(quem estava presente ou ausente) é refeita a cada execução, com a regra mais nova.

A regra, igual para todos:
- Lista de PRESENTES: do "VEREADORES PRESENTES" até "AUSENTES"/"AUSÊNCIA" (ou até o início do texto da sessão,
  "Às 09h…").
- Lista de AUSENTES: até o início do texto da sessão. Cada ausente recebe o motivo escrito logo depois do nome,
  entre parênteses. "(JUSTIFICADAS)", no plural, vale para todos os nomes anteriores ainda sem motivo.
    licença, afastamento  -> fora do cargo naquele dia (não conta: o suplente ocupou a vaga)
    justificada, férias, missão, representação, atestado -> ausência justificada
    sem nada              -> ausente sem justificativa escrita na ata
- A ata só conta se fechar a conta: presentes + ausentes que ocupavam a vaga = 27 cadeiras.
  Se não fechar (OCR ruim, lista cortada), a ata fica como "não lida" e não entra na conta de ninguém.
"""
import difflib, glob, json, os, re, subprocess, sys, unicodedata

CADEIRAS = 27
VERSAO_REGRA = 1

# outros jeitos que a ata escreve os nomes (além do nome do cadastro e do nome de urna)
APELIDOS = {
    "T. CORONEL DIAS": ["T CEL DIAS", "TEN CORONEL DIAS", "TENENTE CORONEL DIAS", "T CORONEL DIAS", "TEN CEL DIAS", "CORONEL DIAS"],
    "PROF. MARIO NADAF": ["MARIO NADAF", "PROF MARIO NADAF", "PROFESSOR MARIO NADAF", "PROFO MARIO NADAF", "PROF O MARIO NADAF"],
    "MARCUS BRITO JUNIOR": ["MARCUS BRITO JR", "MARCUS BRITO"],
    "RANALLI": ["RAFAEL RANALLI", "POLICIAL FEDERAL RAFAEL RANALLI"],
    "KATIUSCIA MANTELI": ["KATIUSCIA MANTELLI", "KATIUSCIA"],
    "JEFERSON SIQUEIRA": ["JEFFERSON SIQUEIRA"],
    "DRA. MARA": ["DRA MARA", "DOUTORA MARA"],
    "SAMANTHA IRIS": ["SAMANTHA IRIS DO ABILIO"],
    "FRED GAHYVA": ["FRED GAHIVA", "FRED GAYVA"],
    "FELLIPE CORREA": ["FELIPE CORREA"],
    "BAIXINHA GIRALDELLI": ["BAIXINHA GIRALDELI"],
    "DILEMARIO ALENCAR": ["DILEMARIO"],
    "KASSIO COELHO": ["KASSIO"],
}
PARTIDOS = {"PL", "PT", "PP", "PV", "PSB", "PSD", "PSDB", "MDB", "PMB", "DC", "SOL", "PSOL", "UNIAO", "UNIAO BRASIL", "PODEMOS", "PODE",
            "REPUBLICANOS", "SOLIDARIEDADE", "CIDADANIA", "DEM", "NOVO", "AVANTE", "PCDOB", "PC DO B", "PRD", "AGIR", "MOBILIZA", "REDE", "PDT", "PTB"}


def sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def norm(s):
    s = sem_acento(s).upper().replace("º", "O").replace("°", "O")
    s = re.sub(r"[“”\"'’`´]", " ", s)
    return re.sub(r"\s+", " ", s)


def chave(s):
    """Nome reduzido a letras, números e espaço."""
    s = re.sub(r"[^A-Z0-9 ]", " ", norm(s))
    return re.sub(r"\s+", " ", s).strip()


def ocr(img):
    r = subprocess.run(["tesseract", img, "-", "-l", "por"], capture_output=True, timeout=300)
    return r.stdout.decode("utf-8", "replace")


def apelidos(meta, tse):
    """{chave do apelido: id do vereador}"""
    A = {}
    for v in meta["V"]:
        nome = re.sub(r"\s*\(Câmara Digital\)\s*", "", v["nome"]).strip().rstrip(".")
        nome = re.sub(r"^Vereador\s+", "", nome)
        nomes = {nome}
        t = tse.get(str(v["id"]))
        if t:
            nomes.add(t[1])
        for k, outros in APELIDOS.items():
            if chave(k) in {chave(n) for n in nomes}:
                nomes.update(outros)
        for n in nomes:
            A[chave(n)] = v["id"]
    return A


def achar(nome, A):
    k = chave(nome)
    k = re.sub(r"^(E|VEREADOR(A|ES)?|VER|O|A) ", "", k).strip()
    k = re.sub(r" E$", "", k).strip()
    if not k:
        return None, k
    if k in A:
        return A[k], k
    melhores = difflib.get_close_matches(k, list(A), n=2, cutoff=0.84)
    if melhores:
        if len(melhores) == 1 or A[melhores[0]] == A[melhores[1]] or difflib.SequenceMatcher(None, k, melhores[0]).ratio() - difflib.SequenceMatcher(None, k, melhores[1]).ratio() > 0.05:
            return A[melhores[0]], k
    return None, k


def achar_varios(nome, A):
    """Como achar(), mas tenta separar dois nomes que o OCR juntou sem vírgula."""
    i, k = achar(nome, A)
    if i:
        return [i], k
    w = k.split()
    for c in range(1, len(w)):
        a, b = achar(" ".join(w[:c]), A)[0], achar(" ".join(w[c:]), A)[0]
        if a and b and a != b:
            return [a, b], k
    return [], k


def motivo(txt):
    t = chave(txt)
    if re.search(r"LICEN|AFAST|SUSPENS", t):
        return "l"
    if re.search(r"JUSTIFIC|FERIAS|MISSAO|REPRESENT|ATESTADO|VIAGEM|OFICIAL|SAUDE|LUTO|NOJO", t):
        return "j"
    return None


def nomes_de(trecho):
    """Separa uma lista 'A, B e C' em nomes."""
    trecho = re.sub(r"\([^)]*\)", ",", trecho)
    trecho = re.sub(r"\b(DRA|DR|PROFA|PROFO|PROF|TEN|T|CEL|SGT|JR|STO|STA)\s*\.\s*(O\s+)?", r"\1 ", trecho)
    partes = re.split(r"[,;.]| E (?=[A-Z])", trecho)
    return [p.strip() for p in partes if len(chave(p)) >= 3]


def interpretar(texto, A):
    """Devolve dict com presentes, ausentes {id: motivo}, desconhecidos e status."""
    t = norm(texto)
    m = re.search(r"PRESENTES\s*:?", t) or re.search(r"SECRETARI[AO]S?\s*(\(S\))?\s*:[^.]*\.", t)
    if not m:
        return {"ok": False, "motivo": "não achei a lista de presentes"}
    resto = t[m.end():]
    fim = re.search(r"\bAS\s*\d{1,2}\s*(H|:)", resto)
    if not fim:
        return {"ok": False, "motivo": "não achei o fim da lista"}
    lista = resto[:fim.start()]
    corte = re.search(r"(VEREADOR(A|AS|ES|\(ES\)|\(AS\))?\s+)?AUSEN[A-Z]*\s*(\(S\))?\s*:?", lista)
    pres_txt, aus_txt = (lista[:corte.start()], lista[corte.end():]) if corte else (lista, "")
    padrao_aus = "s"
    rot = re.match(r"\s*/\s*(JUSTIFICAD[A-Z]*)\s*:?", aus_txt)
    if rot:   # "AUSENTES/JUSTIFICADOS:" — todos os ausentes da lista estão justificados
        padrao_aus = "j"
        aus_txt = aus_txt[rot.end():]
    presentes, desconhecidos, ruins = [], [], []
    for n in nomes_de(pres_txt):
        ii, k = achar_varios(n, A)
        if ii:
            presentes.extend(ii)
        elif re.fullmatch(r"[A-Z ]{5,40}", k) and len(k.split()) <= 5:
            desconhecidos.append(k)
        else:
            ruins.append(k)
    ausentes, pendentes = {}, []
    for tok in re.findall(r"\([^)]*\)?|[^,;()]+", aus_txt):
        if tok.startswith("("):
            dentro = chave(tok)
            if dentro in PARTIDOS or not dentro:
                continue
            mo = motivo(dentro)
            if mo is None:
                continue
            plural = any(w.endswith(("DAS", "DOS")) or w == "AUSENCIAS" for w in dentro.split())
            alvo = pendentes[:] if plural else pendentes[-1:]
            for x in alvo:
                ausentes[x] = mo
            pendentes = [] if plural else pendentes[:-1]
            continue
        for n in nomes_de(tok):
            ii, k = achar_varios(n, A)
            if ii:
                for i in ii:
                    ausentes[i] = padrao_aus
                    pendentes.append(i)
            elif k in PARTIDOS or (motivo(k) and len(k.split()) <= 2):
                continue
            elif re.fullmatch(r"[A-Z ]{5,40}", k) and len(k.split()) <= 5:
                desconhecidos.append(k)
                ausentes["?" + k] = padrao_aus
                pendentes.append("?" + k)
            else:
                ruins.append(k)
    dup = set(presentes) & {x for x in ausentes if isinstance(x, int)}
    ocupantes = len(set(presentes)) + len([d for d in desconhecidos if "?" + d not in ausentes]) + sum(1 for x, mo in ausentes.items() if mo != "l")
    r = {"pres": sorted(set(presentes)), "aus": {str(k): v for k, v in ausentes.items() if isinstance(k, int)},
         "desconhecidos": sorted(set(desconhecidos)), "ocupantes": ocupantes, "ruins": ruins}
    if dup:
        r.update(ok=False, motivo=f"nome nas duas listas: {sorted(dup)}")
    elif not (CADEIRAS - sum(1 for mo in ausentes.values() if mo == "l") <= ocupantes <= CADEIRAS):
        r.update(ok=False, motivo=f"a conta não fecha: {ocupantes} de {CADEIRAS} cadeiras")
    else:
        r["ok"] = True
    return r


def main():
    anterior, novo = sys.argv[1], sys.argv[2]
    prev = {}
    try:
        prev = json.load(open(os.path.join(anterior, "presenca.json"), encoding="utf-8"))
    except Exception:
        pass
    S = prev.get("sessoes", {})
    meta = json.load(open(os.path.join(novo, "meta.json"), encoding="utf-8"))
    raiz = os.path.dirname(os.path.abspath(__file__))
    tse = json.load(open(os.path.join(raiz, "tse2024.json"), encoding="utf-8"))
    A = apelidos(meta, tse)
    pasta = os.path.join(novo, "atas")
    lista = {}
    try:
        lista = {str(x["sid"]): x for x in json.load(open(os.path.join(pasta, "lista.json"), encoding="utf-8"))}
    except Exception:
        pass
    # OCR das imagens novas
    for img in sorted(glob.glob(os.path.join(pasta, "*-1.jpg"))):
        sid = os.path.basename(img).split("-")[0]
        x = lista.get(sid, {})
        try:
            txt = ocr(img)
        except Exception as e:
            print("OCR falhou", sid, e)
            continue
        S[sid] = {"data": x.get("data"), "num": x.get("num"), "url": x.get("url"), "texto": txt[:6000]}
        print("lida", sid, x.get("data"))
    for sid, x in lista.items():   # atualiza link e data
        if sid in S:
            S[sid].update({k: x[k] for k in ("data", "num", "url") if x.get(k)})
    # interpreta tudo de novo com a regra atual
    ok = 0
    for sid, s in S.items():
        r = interpretar(s.get("texto", ""), A)
        s.update({k: r.get(k) for k in ("pres", "aus", "desconhecidos", "ocupantes", "ruins")})
        s["ok"], s["motivo"] = r["ok"], r.get("motivo", "")
        ok += r["ok"]
    out = {"versao_regra": VERSAO_REGRA, "sessoes": S, "lidas": ok, "total": len(S)}
    with open(os.path.join(novo, "presenca.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"atas: {len(S)} guardadas, {ok} fecharam a conta, {len(S) - ok} não lidas")
    for sid, s in sorted(S.items(), key=lambda kv: kv[1].get("data") or ""):
        if not s["ok"]:
            print("  não lida:", sid, s.get("data"), "-", s["motivo"], "| ruins:", (s.get("ruins") or [])[:5])


if __name__ == "__main__":
    main()
