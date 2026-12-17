"""Baixa da Câmara as leis aprovadas desde 2025 (com autores) e o texto das emendas ao orçamento.

Uso: python robo/documentos.py --anterior estado_bom --saida estado_novo

Roda no computador, depois de robo/coletar.py (precisa de saida/propostas.json). Nunca derruba a coleta:
se algo falhar, fica o que havia na coleta anterior.

- saida/normas.json: todas as normas (leis, leis complementares, emendas à Lei Orgânica, decretos legislativos,
  resoluções) publicadas desde 2025, com autores, temas, situação ("Em Vigor", "Revogada"…) e link do texto.
  A lista vem da API de legislação; os autores vêm da ficha de cada norma (só das que ainda não temos).
- saida/sessoes.json: agenda (sessões desde 2025, inclusive as já marcadas) e pauta/ata das mais recentes.
- saida/emendas.json: texto das emendas ao orçamento (LOA, LDO, PPA) apresentadas desde 2025, extraído do PDF
  oficial de cada emenda (só das que ainda não temos), para o site mostrar para onde vai o dinheiro.
"""
import argparse, io, json, logging, os, re, shutil, sys, time
import requests

logging.getLogger("pypdf").setLevel(logging.ERROR)

BASE = os.environ.get("CAMARA_BASE", "https://legislativo.camaracuiaba.mt.gov.br")
UA = "prestacontacba/1.0 (+https://github.com/kauenogueira87/prestacontacba; robo de transparencia)"
TEMPO_NORMAS = 25 * 60
TEMPO_EMENDAS = 30 * 60
ORCAMENTO = re.compile(r"or[çc]ament|\bLOA\b|PLOA|diretrizes or|plurianual|fixa(r|ção|cao)? a despesa|estima a receita|emenda impositiva", re.I)

S = requests.Session()
S.headers["User-Agent"] = UA


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def jget(url, tent=3):
    for k in range(tent):
        try:
            r = S.get(url, timeout=180)
            r.raise_for_status()
            return r.json()
        except Exception:
            if k == tent - 1:
                raise
            time.sleep(5 * (k + 1))


def ler(pasta, nome, padrao):
    try:
        with open(os.path.join(pasta, nome), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return padrao


def normas(anterior):
    antes = {str(n["id"]): n for n in anterior}
    out, fim = [], time.time() + TEMPO_NORMAS
    for ano in range(2025, time.localtime().tm_year + 1):
        pag = 1
        while True:
            j = jget(f"{BASE}/api/publico/legislacao/?qtd=1000&pag={pag}&ano={ano}")
            for d in j.get("Data") or []:
                out.append(d)
            if not (j.get("Paginacao") or {}).get("proxima"):
                break
            pag += 1
    log(f"normas desde 2025 na API: {len(out)}")
    res, novas, faltou = [], 0, 0
    for d in out:
        sid = str(d["id"])
        n = {"id": d["id"], "tipo": int(d.get("tipoId") or 0), "sigla": d.get("sigla"), "numero": d.get("numero"), "ano": d.get("ano"),
             "data": (d.get("data") or "")[:10], "situacao": d.get("situacao"), "ementa": d.get("ementa") or "", "html": d.get("arquivoHtml") or ""}
        a = antes.get(sid)
        if a and "autores" in a:
            n.update({k: a[k] for k in ("autores", "outros", "temas", "proposicao")})
        elif time.time() < fim:
            try:
                det = jget(f"{BASE}/api/publico/legislacao/{d['id']}").get("Data") or {}
                aut = det.get("Autores") or []
                n["autores"] = sorted({int(x["vereadorId"]) for x in aut if str(x.get("vereadorId") or "").isdigit()})
                n["outros"] = [x.get("autor") for x in aut if not str(x.get("vereadorId") or "").isdigit()]
                n["temas"] = [t.get("tema") for t in (det.get("Temas") or [])]
                n["proposicao"] = (det.get("ProposicaoOriginal") or {}).get("proposicaoId")
                novas += 1
            except Exception:
                faltou += 1
        else:
            faltou += 1
        res.append(n)
    log(f"normas: {novas} fichas novas lidas, {faltou} ficaram para a próxima")
    return res


def texto_pdf(conteudo, paginas=4):
    from pypdf import PdfReader
    rd = PdfReader(io.BytesIO(conteudo))
    partes = []
    for p in rd.pages[:paginas]:
        try:
            partes.append(p.extract_text(extraction_mode="layout") or "")
        except Exception:
            partes.append(p.extract_text() or "")
    t = "\n".join(partes)
    t = re.sub(r"[ \t]+", " ", t)
    return "\n".join(l.strip() for l in t.splitlines() if l.strip())


def emendas(propostas, anterior):
    res = dict(anterior)
    fim, novas, falhas = time.time() + TEMPO_EMENDAS, 0, 0
    alvo = []
    for autor, rows in propostas.get("by", {}).items():
        for r in rows:
            data = r[4] or ""
            if r[1] == 108 and data[-4:] >= "2025" and ORCAMENTO.search(r[5] or "") and r[7]:
                alvo.append(r)
    for r in alvo:
        k = str(r[0])
        if k in res or time.time() > fim:
            continue
        try:
            url = f"{BASE}/Arquivo/Documents/{r[7]}"
            c = S.get(url, timeout=180)
            c.raise_for_status()
            res[k] = {"txt": texto_pdf(c.content)[:8000]}
            novas += 1
        except Exception as e:
            res[k] = {"txt": "", "erro": str(e)[:200]}
            falhas += 1
    log(f"emendas ao orçamento desde 2025: {len(alvo)}; textos novos: {novas}; falhas: {falhas}")
    return res


def gabinetes(anterior):
    """Comissões (API pública) e contato oficial do gabinete (página de cada vereador)."""
    from bs4 import BeautifulSoup
    out = {"comissoes": [], "contato": dict(anterior.get("contato", {}))}
    j = jget(f"{BASE}/api/publico/comissoes/?qtd=100")
    for c in j.get("comissoes") or []:
        nome = re.sub(r"^COMISS[ÃA]O\s+(DE |DO |DA |DOS |DAS )?", "", c.get("comissaoNome") or "", flags=re.I).strip()
        out["comissoes"].append([nome, [[int(p["parlamentarID"]), p.get("comissaoCargo")] for p in c.get("comissaoParlamentar") or []]])
    ids = sorted({int(p["parlamentarID"]) for c in j.get("comissoes") or [] for p in c.get("comissaoParlamentar") or []})
    for vid in ids:
        if str(vid) in out["contato"] and time.time() - out["contato"][str(vid)][2] < 30 * 86400:
            continue
        try:
            t = " ".join(BeautifulSoup(S.get(f"{BASE}/spl/parlamentar.aspx?id={vid}", timeout=120).text, "html.parser").get_text(" ").split())
            tel = re.search(r"Telefone\(s\):\s*(.*?)\s*Celular", t)
            em = re.search(r"E-mail:\s*(\S+@\S+?)(?=\s|FALE)", t)
            out["contato"][str(vid)] = [(tel.group(1).split("/")[0].strip() if tel else ""), (em.group(1) if em else ""), int(time.time())]
        except Exception as e:
            log("contato", vid, e)
    log(f"gabinetes: {len(out['comissoes'])} comissões, {len(out['contato'])} contatos")
    return out


def sessoes():
    """Agenda: as últimas 300 sessões (inclui as já marcadas) e os arquivos (pauta, ata) das mais recentes."""
    from bs4 import BeautifulSoup
    lst = []
    for pag in (1, 2, 3):
        j = jget(f"{BASE}/api/publico/spl/sessoes?pag={pag}&qtd=100")
        for x in j.get("Data") or []:
            d = "-".join(reversed((x.get("data") or "").split("/")))
            if d >= "2025-01-01":
                lst.append([int(x["id"]), (x.get("tipo") or "?")[0], x.get("numero"), d, x.get("horario"), x.get("descricao") or ""])
        if not (j.get("Paginacao") or {}).get("proxima"):
            break
    arq = {}
    r = S.get(f"{BASE}/sessoes.aspx", timeout=120)
    for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
        m = re.search(r"/SES/(\d+/[^?]+)", a["href"])
        if m:
            t = a.get_text(" ").strip()
            arq.setdefault(m.group(1).split("/")[0], []).append(["A" if re.search(r"\bAta\b", t, re.I) else "P" if re.search(r"Pauta", t, re.I) else "O", m.group(1)])
    log(f"sessões: {len(lst)} desde 2025; arquivos das {len(arq)} mais recentes")
    return {"s": lst, "a": arq}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--anterior", default="estado_bom")
    ap.add_argument("--saida", default="estado_novo")
    a = ap.parse_args()
    try:
        n = normas(ler(a.anterior, "normas.json", []))
        with open(os.path.join(a.saida, "normas.json"), "w", encoding="utf-8") as f:
            json.dump(n, f, ensure_ascii=False, separators=(",", ":"))
    except Exception as e:
        log("ERRO nas normas:", e, "(fica a lista anterior)")
        if os.path.exists(os.path.join(a.anterior, "normas.json")):
            shutil.copy(os.path.join(a.anterior, "normas.json"), a.saida)
    try:
        g = gabinetes(ler(a.anterior, "gabinetes.json", {}))
        with open(os.path.join(a.saida, "gabinetes.json"), "w", encoding="utf-8") as f:
            json.dump(g, f, ensure_ascii=False, separators=(",", ":"))
    except Exception as e:
        log("ERRO nos gabinetes:", e, "(fica o anterior)")
        if os.path.exists(os.path.join(a.anterior, "gabinetes.json")):
            shutil.copy(os.path.join(a.anterior, "gabinetes.json"), a.saida)
    try:
        with open(os.path.join(a.saida, "sessoes.json"), "w", encoding="utf-8") as f:
            json.dump(sessoes(), f, ensure_ascii=False, separators=(",", ":"))
    except Exception as e:
        log("ERRO na agenda:", e, "(fica a anterior)")
        if os.path.exists(os.path.join(a.anterior, "sessoes.json")):
            shutil.copy(os.path.join(a.anterior, "sessoes.json"), a.saida)
    try:
        P = ler(a.saida, "propostas.json", {})
        e = emendas(P, ler(a.anterior, "emendas.json", {}))
        with open(os.path.join(a.saida, "emendas.json"), "w", encoding="utf-8") as f:
            json.dump(e, f, ensure_ascii=False, separators=(",", ":"))
    except Exception as ex:
        log("ERRO nas emendas:", ex, "(fica o que havia antes)")
        if os.path.exists(os.path.join(a.anterior, "emendas.json")):
            shutil.copy(os.path.join(a.anterior, "emendas.json"), a.saida)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("ERRO nos documentos:", e, flush=True)
    sys.exit(0)
