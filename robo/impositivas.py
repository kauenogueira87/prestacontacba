"""Emendas parlamentares do Portal da Transparência da Prefeitura (robo/prefeitura.py grava emendas_parl.json).

montar(pasta_pref, meta, tse, saida) grava saida/emendas-imp.json e devolve o resumo para o índice:
  {"v": {id_vereador: [n, indicado, empenhado, pago]}, "info": {...}}
Cada linha do arquivo: [i_vereador ou -1, ano, numero, para, cnpj, destino, objeto, indicado, empenhado, pago, situacao, id, autor, tipo, rastreio]
rastreio: [empenhos, valor empenhado, valor pago] de TODAS as despesas da Prefeitura para aquele CNPJ naquele ano, ou null se o ano não foi baixado.
"""
import gzip, json, os, re
from presenca import apelidos, achar

# mesma regra de robo/prefeitura.py (não importa de lá: aquele arquivo usa requests, que o gerador não tem)
CNPJ_RE = re.compile(r"\b(\d{1,2})\.?(\d{3})\.?(\d{3})\s*/\s*(\d{4})\s*-?\s*(\d{2})\b")


def cnpjs_do_texto(t):
    return ["".join(m.groups()).zfill(14) for m in CNPJ_RE.finditer(t or "")]

LINK = "https://transparencia.cuiaba.mt.gov.br/api/emenda-parlamentar/"


def _n(x):
    try:
        return round(float(x or 0), 2)
    except ValueError:
        return 0.0


def limpa_autor(a):
    return re.sub(r"^((VEREADORA?|VEDERADORA?)\s+)+", "", (a or "").strip(), flags=re.I).strip()


def cap(s):
    pequenas = {"de", "da", "do", "das", "dos", "e", "a", "o", "para", "em", "no", "na"}
    out = []
    for i, w in enumerate((s or "").lower().split()):
        out.append(w if i and w in pequenas else (w.upper() if len(w) <= 4 and w.isalpha() and w.upper() in {"APAE", "MT", "UPA", "PSF", "CAPS", "EMEB", "SUS", "CCI", "CCIS"} else w[:1].upper() + w[1:]))
    return " ".join(out)


def montar(pasta, meta, tse, saida):
    arq = os.path.join(pasta, "emendas_parl.json")
    if not os.path.exists(arq):
        return None
    E = json.load(open(arq, encoding="utf-8"))
    cad = {}
    if os.path.exists(os.path.join(pasta, "cnpj.json")):
        cad = json.load(open(os.path.join(pasta, "cnpj.json"), encoding="utf-8"))
    gasto = {}
    for nome in os.listdir(pasta):
        m = re.match(r"empenhos_(\d{4})\.json\.gz$", nome)
        if not m:
            continue
        D = json.load(gzip.open(os.path.join(pasta, nome), "rt", encoding="utf-8"))
        ci = {c: k for k, c in enumerate(D["campos"])}
        g = gasto.setdefault(int(m.group(1)), {})
        for l in D["linhas"]:
            doc = re.sub(r"\D", "", l[ci["credor_cpf_cnpj"]] or "")
            if len(doc) == 14:
                r = g.setdefault(doc, [0, 0.0, 0.0])
                r[0] += 1; r[1] += _n(l[ci["valor"]]); r[2] += _n(l[ci["valor_pago"]])
    A = apelidos(meta, tse)
    idx = {v["id"]: i for i, v in enumerate(meta["V"])}
    linhas, porv, sem, sinc = [], {}, {}, ""
    for e in E:
        if e.get("esfera") != "Municipal" or e.get("classificacao") != "Impositiva":
            continue
        vid, _ = achar(limpa_autor(e.get("autor")), A)
        txt = (e.get("objeto") or "").strip()
        cs = cnpjs_do_texto(txt + " " + (e.get("justificativa") or ""))
        cn = cs[0] if cs else ""
        para = ""
        if cn and cad.get(cn, {}).get("razao"):
            para = cad[cn]["razao"]
        dest = cap(e.get("area_governo_nome") or "")
        if not cn and re.search(r"EXECU[CÇ][AÃ]O DIRETA", txt, re.I):
            m = re.search(r"SECRETARIA (MUNICIPAL |ADJUNTA )?DE [A-ZÁÉÍÓÚÂÊÔÃÕÇ ,]+", txt)
            para = cap(re.split(r"\s(?:PARA|VISANDO|COM|QUE|NO|NA|EM|DESTINAD)\b", m.group(0).split(",")[0])[0]) if m else "Execução direta pela Prefeitura"
        ind, emp, pag = _n(e.get("valor")), _n(e.get("valor_empenhado")), _n(e.get("valor_pago"))
        i = idx.get(vid, -1) if vid else -1
        linhas.append([i, int(e.get("exercicio") or 0), str(e.get("numero") or ""), para, cn, dest, re.sub(r"\s+", " ", txt)[:600],
                       ind, emp, pag, e.get("situacao") or "", e.get("id"), limpa_autor(e.get("autor")), e.get("tipo") or "", None])
        ano = linhas[-1][1]
        if cn and ano in gasto:
            r = gasto[ano].get(cn, [0, 0, 0])
            linhas[-1][14] = [r[0], round(r[1], 2), round(r[2], 2)]
        sinc = max(sinc, e.get("sincronizado_em") or "")
        if vid:
            r = porv.setdefault(vid, [0, 0.0, 0.0, 0.0])
            r[0] += 1; r[1] += ind; r[2] += emp; r[3] += pag
        else:
            sem[limpa_autor(e.get("autor"))] = sem.get(limpa_autor(e.get("autor")), 0) + 1
    linhas.sort(key=lambda x: (-x[1], -x[7]))
    with open(os.path.join(saida, "emendas-imp.json"), "w", encoding="utf-8") as f:
        json.dump(linhas, f, ensure_ascii=False, separators=(",", ":"))
    anos = sorted({x[1] for x in linhas}, reverse=True)
    porano = {a: [sum(1 for x in linhas if x[1] == a), round(sum(x[7] for x in linhas if x[1] == a), 2),
                  round(sum(x[8] for x in linhas if x[1] == a), 2), round(sum(x[9] for x in linhas if x[1] == a), 2)] for a in anos}
    info = {"total": len(linhas), "anos": anos, "porano": porano, "sinc": sinc[:10], "fora": sum(sem.values()),
            "ind": round(sum(x[7] for x in linhas), 2), "emp": round(sum(x[8] for x in linhas), 2), "pago": round(sum(x[9] for x in linhas), 2),
            "link": LINK, "compara": sum(1 for x in linhas if x[4])}
    print(f"emendas impositivas: {len(linhas)}; {len(porv)} vereadores atuais ligados; autores fora da lista atual: {sem}")
    return {"v": {k: [v[0], round(v[1], 2), round(v[2], 2), round(v[3], 2)] for k, v in porv.items()}, "info": info}
