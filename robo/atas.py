"""Baixa as atas das sessões ordinárias da Câmara de Cuiabá e separa a imagem das 2 primeiras páginas.

Uso: python robo/atas.py --anterior estado_bom --saida estado_novo

Roda no computador (a Câmara não aceita os servidores do GitHub). Não lê nada: só prepara as imagens.
A leitura (OCR) é feita no GitHub por robo/presenca.py.

- Lista as atas de sessões ordinárias (filtro "Ata da Sessão" da página de sessões) desde 01/01/2025.
- Pula as sessões que já estão em anterior/presenca.json.
- Para cada ata nova: baixa o PDF e guarda os 2/3 de cima da página 1 (onde fica a lista de presentes e
  ausentes), em tons de cinza e tamanho reduzido.
Grava saida/atas/lista.json (todas as atas encontradas) e saida/atas/<sessão>-1.jpg.
Nunca derruba a coleta: qualquer erro vira aviso em saida/atas/registro.json.
"""
import argparse, io, json, os, re, sys, time
import requests
from bs4 import BeautifulSoup

BASE = os.environ.get("CAMARA_BASE", "https://legislativo.camaracuiaba.mt.gov.br")
INICIO = "2025-01-01"
LIMITE_ATAS = int(os.environ.get("LIMITE_ATAS", "400"))   # por execução
TEMPO_MAX = 50 * 60
LARGURA = 1400                     # px da imagem enviada (suficiente para o OCR)
MAX_BYTES = 70 * 1024 * 1024       # o arquivo enviado ao GitHub precisa ficar abaixo de 100 MB
UA = "prestacontacba/1.0 (+https://github.com/kauenogueira87/prestacontacba; robo de transparencia)"


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def campos(soup):
    """Campos do formulário ASP.NET (para o postback)."""
    f = soup.find("form")
    d = {}
    for i in f.find_all("input"):
        n = i.get("name")
        if not n or i.get("type") in ("submit", "button", "image", "checkbox", "radio"):
            continue
        d[n] = i.get("value", "")
    for s in f.find_all("select"):
        n = s.get("name")
        if not n:
            continue
        op = s.find("option", selected=True) or s.find("option")
        d[n] = op.get("value", "") if op else ""
    return d


def linhas(soup):
    out = []
    for a in soup.find_all("a", href=True):
        if "Ata da Sess" not in a.get_text() or "/SES/" not in a["href"]:
            continue
        el, txt = a, ""
        for _ in range(8):
            el = el.parent
            if el is None:
                break
            t = " ".join(el.get_text(" ").split())
            if re.search(r"\d{2}/\d{2}/\d{4}", t) and len(t) < 1500:
                txt = t
                break
        m = re.search(r"N[°º]\s*(\d+).*?Data:\s*(\d{2})/(\d{2})/(\d{4})", txt)
        url = a["href"].split("?")[0]
        if url.startswith("/"):
            url = BASE + url
        sid = int(re.search(r"/SES/(\d+)/", url).group(1))
        out.append({"sid": sid, "num": int(m.group(1)) if m else None,
                    "data": f"{m.group(4)}-{m.group(3)}-{m.group(2)}" if m else None, "url": url})
    return out


def listar(S, tipo="2"):
    url = f"{BASE}/sessoes.aspx"
    r = S.get(url, timeout=120)
    soup = BeautifulSoup(r.text, "html.parser")
    d = campos(soup)
    d["ctl00$ContentPlaceHolder1$ddl_sessao_arquivo_tipo"] = "Ata da Sessão"
    d["ctl00$ContentPlaceHolder1$ddl_tipo_sessao"] = tipo   # "2" = Ordinária; "" = todas
    d["ctl00$ContentPlaceHolder1$btn_buscar"] = "   FILTRAR   "
    r = S.post(url, data=d, timeout=180)
    soup = BeautifulSoup(r.text, "html.parser")
    todas = linhas(soup)
    for _ in range(80):
        if not soup.find("a", href=re.compile("lvSessoes_lbNext")):
            break
        if todas and min(x["data"] or "9999" for x in todas) < INICIO:
            break   # já passou de 2025
        d = campos(soup)
        d["__EVENTTARGET"] = "ctl00$ContentPlaceHolder1$lvSessoes_lbNext"
        d["__EVENTARGUMENT"] = ""
        r = S.post(url, data=d, timeout=180)
        soup = BeautifulSoup(r.text, "html.parser")
        novas = linhas(soup)
        if not novas or novas[0]["sid"] in {x["sid"] for x in todas}:
            break
        todas += novas
    vistas, lst = set(), []
    for x in todas:
        if x["sid"] not in vistas and x["data"] and x["data"] >= INICIO:
            vistas.add(x["sid"])
            lst.append(x)
    return lst


def imagens(pdf_bytes):
    """Os 2/3 de cima da página 1, em cinza (PIL): é onde fica a lista de presentes e ausentes."""
    from pypdf import PdfReader
    from PIL import Image
    rd = PdfReader(io.BytesIO(pdf_bytes))
    out = []
    for k, frac in ((0, 0.65),):
        if k >= len(rd.pages):
            break
        ims = list(rd.pages[k].images)
        if not ims:
            continue
        im = max((i.image for i in ims), key=lambda i: i.size[0] * i.size[1])
        im = im.convert("L")
        w, h = im.size
        if w > LARGURA:
            im = im.resize((LARGURA, round(h * LARGURA / w)), Image.LANCZOS)
            w, h = im.size
        out.append(im.crop((0, 0, w, round(h * frac))))
    return out


def paginas(pdf_bytes):
    """Todas as páginas da ata, em cinza e tamanho reduzido, para ler as falas dos vereadores."""
    from pypdf import PdfReader
    from PIL import Image
    rd = PdfReader(io.BytesIO(pdf_bytes))
    out = []
    for pg in rd.pages:
        ims = list(pg.images)
        if not ims:
            continue
        im = max((i.image for i in ims), key=lambda i: i.size[0] * i.size[1]).convert("L")
        w, h = im.size
        if w > 1300:
            im = im.resize((1300, round(h * 1300 / w)), Image.LANCZOS)
        out.append(im)
    return out


def atas_inteiras(S, anterior, saida, t0):
    """Atas de todas as sessões (ordinárias, extraordinárias, audiências, solenes) desde 2025, página por página.
    Manda no máximo ~55 MB por dia; o resto vai nos dias seguintes. O GitHub lê (OCR) e guarda só o texto."""
    pasta = os.path.join(saida, "atas_inteiras")
    os.makedirs(pasta, exist_ok=True)
    feitas = set()
    try:
        with open(os.path.join(anterior, "atas_texto", "indice.json"), encoding="utf-8") as f:
            feitas = {int(k) for k in json.load(f)}
    except Exception:
        pass
    tipos = {}
    try:
        for pag in (1, 2, 3):
            j = S.get(f"{BASE}/api/publico/spl/sessoes?pag={pag}&qtd=100", timeout=120).json()
            for x in j.get("Data") or []:
                tipos[int(x["id"])] = [x.get("tipo"), x.get("numero"), "-".join(reversed((x.get("data") or "").split("/"))), x.get("descricao") or ""]
    except Exception as e:
        log("tipos das sessões:", e)
    lst = listar(S, tipo="")
    faltam = [x for x in sorted(lst, key=lambda x: x["data"], reverse=True) if x["sid"] not in feitas]
    log(f"atas inteiras: {len(lst)} desde 2025, {len(faltam)} ainda não lidas")
    meta, usado = {}, 0
    for x in faltam:
        if usado > 55 * 1024 * 1024 or time.time() - t0 > TEMPO_MAX:
            log("atas inteiras: limite do dia, o resto vai amanhã")
            break
        try:
            r = S.get(x["url"], timeout=300)
            r.raise_for_status()
            for k, im in enumerate(paginas(r.content), 1):
                arq = os.path.join(pasta, f"{x['sid']}-{k:02d}.jpg")
                im.save(arq, quality=55)
                usado += os.path.getsize(arq)
            t = tipos.get(x["sid"], [None, None, x["data"], ""])
            meta[x["sid"]] = {"url": x["url"], "data": x["data"] or t[2], "tipo": t[0], "num": t[1], "desc": t[3]}
            log(f"ata inteira {x['sid']} ({x['data']}, {t[0]}) ok")
        except Exception as e:
            log(f"ata inteira {x['sid']}: ERRO {e}")
    with open(os.path.join(pasta, "meta.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "total": len(lst), "faltam": len(faltam) - len(meta)}, f, ensure_ascii=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--anterior", default="estado_bom")
    ap.add_argument("--saida", default="estado_novo")
    a = ap.parse_args()
    pasta = os.path.join(a.saida, "atas")
    os.makedirs(pasta, exist_ok=True)
    reg = {"inicio": time.strftime("%Y-%m-%d %H:%M:%S"), "avisos": [], "baixadas": 0}
    t0 = time.time()
    feitas = set()
    try:
        with open(os.path.join(a.anterior, "presenca.json"), encoding="utf-8") as f:
            feitas = {int(k) for k in json.load(f).get("sessoes", {})}
    except Exception:
        pass
    S = requests.Session()
    S.headers["User-Agent"] = UA
    try:
        lst = listar(S)
    except Exception as e:
        reg["avisos"].append(f"não consegui listar as atas: {e}")
        lst = []
    log(f"atas de sessões ordinárias desde 2025: {len(lst)} (já lidas antes: {len(feitas & {x['sid'] for x in lst})})")
    with open(os.path.join(pasta, "lista.json"), "w", encoding="utf-8") as f:
        json.dump(lst, f, ensure_ascii=False)
    for x in sorted(lst, key=lambda x: x["data"]):
        if x["sid"] in feitas:
            continue
        usado = sum(os.path.getsize(os.path.join(pasta, f)) for f in os.listdir(pasta))
        if reg["baixadas"] >= LIMITE_ATAS or time.time() - t0 > TEMPO_MAX or usado > MAX_BYTES:
            reg["avisos"].append("limite de tempo/quantidade: o resto fica para a próxima vez")
            break
        try:
            r = S.get(x["url"], timeout=300)
            r.raise_for_status()
            for k, im in enumerate(imagens(r.content), 1):
                im.save(os.path.join(pasta, f"{x['sid']}-{k}.jpg"), quality=62)
            reg["baixadas"] += 1
            log(f"ata {x['sid']} ({x['data']}) ok")
        except Exception as e:
            reg["avisos"].append(f"ata {x['sid']} ({x['data']}): {e}")
            log(f"ata {x['sid']} ({x['data']}) ERRO {e}")
    try:
        atas_inteiras(S, a.anterior, a.saida, t0)
    except Exception as e:
        reg["avisos"].append(f"atas inteiras: {e}")
    reg["fim"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(os.path.join(pasta, "registro.json"), "w", encoding="utf-8") as f:
        json.dump(reg, f, ensure_ascii=False, indent=1)
    log(f"fim das atas: {reg['baixadas']} novas, {len(reg['avisos'])} avisos")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:   # nunca derruba a coleta
        print("ERRO nas atas:", e, flush=True)
    sys.exit(0)
