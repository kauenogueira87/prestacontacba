"""Coleta os dados oficiais da Câmara Municipal de Cuiabá.

Uso: python robo/coletar.py --anterior estado_bom --saida estado_novo [--completa]

- Vereadores: API pública + lista pública (grupos ATIVO/INATIVO/SUPLENTES) + página de cada um.
- Propostas desde 01/01/2025 de cada vereador, baixadas mês a mês. Com estado anterior, rebaixa só os
  meses dos últimos DIAS_RECENTES dias; se a conta não fechar com o total da API, confere mês a mês
  e rebaixa os meses que divergem.
- Leis por ano de autoria de cada vereador (consulta oficial), com limite de tempo;
  o que não der tempo fica com o valor da última coleta boa.
Grava saida/propostas.json, saida/meta.json e saida/coleta.json (registro do que aconteceu).
"""
import argparse, concurrent.futures as cf, datetime as dt, json, os, re, sys, threading, time
import requests
from bs4 import BeautifulSoup

BASE = os.environ.get("CAMARA_BASE", "https://legislativo.camaracuiaba.mt.gov.br")
INICIO = "2025-01-01"
DIAS_RECENTES = 45
PAGINA = 1000
TEMPO_LEIS = 40 * 60       # segundos no máximo para contar leis
UA = "prestacontacba/1.0 (+https://github.com/kauenogueira87/prestacontacba; robo de transparencia)"

S = requests.Session()
S.headers["User-Agent"] = UA
log_lock = threading.Lock()
REG = {"inicio": dt.datetime.now(dt.timezone.utc).isoformat(), "erros": [], "avisos": [], "chamadas": 0}

def log(*a):
    with log_lock:
        print(time.strftime("%H:%M:%S"), *a, flush=True)

def get(url, tentativas=4, timeout=420):
    for k in range(tentativas):
        try:
            REG["chamadas"] += 1
            r = S.get(url, timeout=timeout)
            if r.status_code == 200:
                if "charset" not in r.headers.get("Content-Type", "").lower():
                    r.encoding = "utf-8"
                return r
            raise RuntimeError(f"HTTP {r.status_code}")
        except Exception as e:
            if k == tentativas - 1:
                raise RuntimeError(f"{url}: {e}")
            time.sleep(10 * (k + 1))

def jget(url):
    return get(url).json()

def strip(x):
    arq = (x.get("arquivo") or "").replace(BASE + "/Arquivo/Documents/", "")
    return [x["id"], int(x.get("tipoId") or 0), x.get("numero"), x.get("ano"), (x.get("data") or "")[:10],
            x.get("assunto") or "", x.get("situacao") or "", arq, ((x.get("AutorRequerenteDados") or {}).get("nomeRazao") or "")]

# ---------------- vereadores ----------------
def vereadores(anterior_meta):
    api = jget(f"{BASE}/api/publico/parlamentar/?pag=1&qtd=100&detalhes=false")
    lst = api.get("parlamentares") or []
    if not lst:
        raise RuntimeError("API de parlamentares voltou vazia")
    html = get(f"{BASE}/spl/parlamentares.aspx").text
    soup = BeautifulSoup(html, "html.parser")
    grupo_de, nome_de, grupo = {}, {}, "ATIVO"
    for el in (soup.find(id="conteudo") or soup).descendants:
        if isinstance(el, str):
            t = el.strip()
            if t in ("ATIVO", "INATIVO", "SUPLENTES"):
                grupo = t
        elif el.name == "a" and el.get("href") and "parlamentar.aspx?id=" in el["href"]:
            pid = int(re.search(r"id=(\d+)", el["href"]).group(1))
            grupo_de.setdefault(pid, grupo)
            txt = el.get_text(" ", strip=True)
            if txt and not txt.startswith("Perfil") and len(txt) > 3:
                nome_de.setdefault(pid, txt)
    try:
        mesa = {int(i["vereadorId"]): i["cargo"] for i in jget(f"{BASE}/api/publico/spl/mesa")["Data"][0]["integrantes"]}
    except Exception as e:
        REG["avisos"].append(f"Mesa Diretora não carregou: {e}")
        mesa = (anterior_meta or {}).get("mesa", {})
    V = []
    def perfil(p):
        pid = p["parlamentarID"]
        h = get(f"{BASE}/spl/parlamentar.aspx?id={pid}").text
        autor = re.search(r"consulta-producao-mapa\.aspx\?autor=(\d+)", h)
        legs = sorted({int(x) for x in re.findall(r"(\d+)ª Legislatura", h)}, reverse=True)
        leis = sorted({int(x) for x in re.findall(r"consulta-legislacao\.aspx\?tipo=(\d+)&(?:amp;)?autor=", h)})
        g = grupo_de.get(pid) or ("CADASTRO" if (p.get("parlamentarSituacao") or "").upper() == "ATIVO" else "INATIVO")
        return {"id": pid, "g": g, "nome": nome_de.get(pid) or p["parlamentarNome"], "partido": p.get("partidoSigla") or "",
                "autor": autor.group(1) if autor else None, "legs": legs or [21], "leisTipos": leis}
    with cf.ThreadPoolExecutor(3) as ex:
        for v in ex.map(perfil, lst):
            V.append(v)
    sem_autor = [v["nome"] for v in V if not v["autor"]]
    if sem_autor:
        REG["avisos"].append("Sem código de autor: " + ", ".join(sem_autor))
    return [v for v in V if v["autor"]], {str(k): c for k, c in mesa.items()}

# ---------------- propostas ----------------
# Baixa por mês (janelas de data): propostas que entram durante a coleta só mexem no mês atual,
# em vez de empurrar todas as páginas. Se a conta não fechar, confere mês a mês e rebaixa só o que diverge.
def meses(desde):
    d = dt.date.fromisoformat(desde).replace(day=1)
    hoje = dt.date.today()
    while d <= hoje:
        prox = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        yield d.isoformat(), (prox - dt.timedelta(days=1)).isoformat()
        d = prox

def total_api(autor, ini=INICIO, fim=None):
    u = f"{BASE}/api/publico/proposicao/?pag=1&qtd=1&autorID={autor}&dataInicio={ini}"
    return jget(u + (f"&dataFinal={fim}" if fim else ""))["total"]

def baixar_mes(autor, ini, fim):
    rows, pag = {}, 1
    while True:
        j = jget(f"{BASE}/api/publico/proposicao/?pag={pag}&qtd={PAGINA}&autorID={autor}&dataInicio={ini}&dataFinal={fim}")
        dados = j.get("Data") or []
        for x in dados:
            rows[x["id"]] = strip(x)
        if len(dados) < PAGINA or pag * PAGINA >= (j.get("total") or 0):
            return rows
        pag += 1

def mes_de(r):
    p = (r[4] or "").split("/")
    return f"{p[2]}-{p[1]}" if len(p) == 3 else ""

def propostas(V, anterior, completa):
    by, tot, modo = {}, {}, {}
    recente = (dt.date.today() - dt.timedelta(days=DIAS_RECENTES)).isoformat()
    def um(v):
        a = v["autor"]
        rows = {r[0]: r for r in (anterior or {}).get("by", {}).get(a, [])}
        m = "incremental" if rows and not completa else "completa"
        janelas = list(meses(recente if m == "incremental" else INICIO))
        if m == "completa":
            rows = {}
        for ini, fim in janelas:
            mes = ini[:7]
            novos = baixar_mes(a, ini, fim)
            rows = {k: r for k, r in rows.items() if mes_de(r) != mes}   # troca o mês inteiro (cobre retiradas)
            rows.update(novos)
        t = total_api(a)
        if len(rows) != t:
            log(f"autor {a}: {len(rows)} baixadas e a API diz {t}; conferindo mês a mês")
            m += "+conferida"
            for ini, fim in meses(INICIO):
                mes = ini[:7]
                tm = total_api(a, ini, fim)
                hm = sum(1 for r in rows.values() if mes_de(r) == mes)
                if hm != tm:
                    novos = baixar_mes(a, ini, fim)
                    rows = {k: r for k, r in rows.items() if mes_de(r) != mes}
                    rows.update(novos)
            t = total_api(a)
        return a, list(rows.values()), t, m
    with cf.ThreadPoolExecutor(3) as ex:
        futs = {ex.submit(um, v): v for v in V}
        for f in cf.as_completed(futs):
            v = futs[f]
            try:
                a, rows, t, m = f.result()
                by[a], tot[a], modo[a] = rows, t, m
                log(f"{v['nome'][:30]:30s} {len(rows):6d} de {t:6d} ({m})")
            except Exception as e:
                REG["erros"].append(f"propostas de {v['nome']}: {e}")
                log("ERRO", v["nome"], e)
    REG["modo"] = modo
    return {"coletado": dt.datetime.now(dt.timezone.utc).isoformat(), "tot": tot, "by": by}

# ---------------- leis por ano ----------------
def contar(url):
    t = BeautifulSoup(get(url, tentativas=2, timeout=180).text, "html.parser").get_text(" ")
    m = re.search(r"Localizada\(s\)\s*([\d.]+)", t)
    if m:
        return int(m.group(1).replace(".", ""))
    if re.search(r"nenhum", t, re.I):
        return 0
    return None

def leis(V, anterior_meta):
    antes = (anterior_meta or {}).get("leisAno", {})
    res, jobs = dict(antes), []
    for v in V:
        for t in v["leisTipos"]:
            for ano in range(2025, dt.date.today().year + 1):
                jobs.append((v["autor"], t, ano))
    fim = time.time() + TEMPO_LEIS
    feitos = 0
    def um(j):
        if time.time() > fim:
            return j, None
        a, t, ano = j
        try:
            return j, contar(f"{BASE}/legislacao/consulta-legislacao.aspx?tipo={t}&autor={a}&ano={ano}")
        except Exception:
            return j, None
    with cf.ThreadPoolExecutor(2) as ex:
        for (a, t, ano), n in ex.map(um, jobs):
            if n is not None:
                res[f"{a}|{t}|{ano}"] = n
                feitos += 1
    REG["leis"] = {"consultas": len(jobs), "atualizadas": feitos}
    if feitos < len(jobs):
        REG["avisos"].append(f"Leis por ano: {feitos} de {len(jobs)} contagens atualizadas; o resto ficou com o valor anterior.")
    return res

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--anterior", default="estado_bom")
    ap.add_argument("--saida", default="estado_novo")
    ap.add_argument("--completa", action="store_true")
    ap.add_argument("--sem-leis", action="store_true")
    o = ap.parse_args()
    ler = lambda n: json.load(open(os.path.join(o.anterior, n), encoding="utf-8")) if os.path.exists(os.path.join(o.anterior, n)) else None
    ant_p, ant_m = ler("propostas.json"), ler("meta.json")
    log("estado anterior:", "sim" if ant_p else "não", "| coleta completa:", o.completa or not ant_p)
    os.makedirs(o.saida, exist_ok=True)
    V, mesa = vereadores(ant_m)
    log(f"{len(V)} vereadores com código de autor")
    P = propostas(V, ant_p, o.completa)
    L = {} if o.sem_leis else leis(V, ant_m)
    meta = {"L": {"1": "Emenda à Lei Orgânica", "2": "Resolução", "3": "Lei Complementar", "4": "Decreto Legislativo", "5": "Lei Ordinária"},
            "V": V, "mesa": mesa, "leisAno": L}
    json.dump(P, open(os.path.join(o.saida, "propostas.json"), "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(meta, open(os.path.join(o.saida, "meta.json"), "w", encoding="utf-8"), ensure_ascii=False)
    REG["fim"] = dt.datetime.now(dt.timezone.utc).isoformat()
    json.dump(REG, open(os.path.join(o.saida, "coleta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log("fim; erros:", len(REG["erros"]), "avisos:", len(REG["avisos"]))

if __name__ == "__main__":
    main()
