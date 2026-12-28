"""Gera o site estático a partir da coleta.

Uso: python robo/gerar.py estado_novo dist
"""
import json, os, re, shutil, sys, time
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from classificar import classificar, GRUPOS
from enderecos import analisar, tipo_pedido, base
from site_prefeitura import montar as montar_prefeitura
from orcamento import categoria_norma, TIPOS_LEI, NOMES_NAO_CONTA, ORCAMENTO, alvo_emenda, destino_emenda

RAIZ = os.path.dirname(os.path.abspath(__file__))
ESTADO, SAIDA = sys.argv[1], sys.argv[2]
BRUTO = os.path.join(ESTADO, "propostas.json")
META = json.load(open(os.path.join(ESTADO, "meta.json"), encoding="utf-8"))
CHUNK = 2000
ORDEM = ["bairro", "cobranca", "homenagem", "lei", "outros"]
SIT = {"Tramitando": 0, "Arquivado": 1}

d = json.load(open(BRUTO, encoding="utf-8"))
# A consulta oficial "desde 01/01/2025" também devolve propostas com data anterior (o filtro da API usa outra data).
# O site só conta as que têm data de 2025 em diante; as outras ficam registradas em ANTES.
ANTES = {}
for _a, _rows in d["by"].items():
    _ok = [r for r in _rows if (r[4] or "")[-4:] >= "2025"]
    if len(_ok) != len(_rows):
        ANTES[_a] = len(_rows) - len(_ok)
    d["by"][_a] = _ok
print("propostas com data anterior a 2025 (fora da conta):", sum(ANTES.values()))
motivos, mid = [], {}
def motivo_id(m):
    if m not in mid:
        mid[m] = len(motivos); motivos.append(m)
    return mid[m]

def ementa(s):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= 320 else s[:317].rsplit(" ", 1)[0] + "…"

def dkey(r):
    dd, mm, aa = (r[4] or "00/00/0000").split("/")
    return (aa, mm, dd, r[0])

os.makedirs(SAIDA, exist_ok=True)
out_dir = os.path.join(SAIDA, "data")
shutil.rmtree(out_dir, ignore_errors=True)
idx, geral, por_motivo = {}, Counter(), Counter()
tipos_vistos = Counter()
PED_CACHE = {}
def pedido(r):
    """Tipo de pedido de uma indicação (vazio para os outros tipos)."""
    if r[1] != 116: return ""
    if r[0] not in PED_CACHE: PED_CACHE[r[0]] = tipo_pedido(base(r[5]))
    return PED_CACHE[r[0]]
VIDX0 = {v["autor"]: i for i, v in enumerate(META["V"])}
cidade = defaultdict(list)   # grupo -> linhas da cidade inteira
ped_cidade = Counter()
MESES = defaultdict(lambda: {"t": 0, "g": Counter(), "p": Counter(), "pv": defaultdict(set)})
for v in META["V"]:
    a = v["autor"]
    rows = d["by"].get(a, [])
    # sem duplicatas (mesmo id)
    rows = list({r[0]: r for r in rows}.values())
    grupos = defaultdict(list)
    for r in rows:
        g, m = classificar(r[1], r[5])
        _ym = (r[4] or "")[6:10] + "-" + (r[4] or "")[3:5]
        MESES[_ym]["t"] += 1
        MESES[_ym]["g"][g] += 1
        if r[1] == 116:
            _p = pedido(r)
            MESES[_ym]["p"][_p] += 1
            MESES[_ym]["pv"][_p].add(VIDX0[a])
        tipos_vistos[r[1]] += 1
        por_motivo[(g, m)] += 1
        grupos[g].append(r)
        r.append(motivo_id(m))
    ped_v = Counter(pedido(r) for r in rows if r[1] == 116)
    ped_cidade.update(ped_v)
    info = {"total_api": d["tot"].get(a), "baixado": len(rows), "antes": ANTES.get(a, 0), "g": {}, "p": dict(ped_v)}
    for g in ORDEM:
        lst = sorted(grupos.get(g, []), key=dkey, reverse=True)
        geral[g] += len(lst)
        cidade[g].extend((VIDX0[a], r) for r in lst)
        n_chunks = (len(lst) + CHUNK - 1) // CHUNK
        info["g"][g] = [len(lst), n_chunks]
        for k in range(n_chunks):
            part = lst[k*CHUNK:(k+1)*CHUNK]
            comp = [[r[4], r[1], r[2], r[3], SIT.get(r[6], 2), ementa(r[5]), r[7], r[9], pedido(r)] for r in part]
            p = os.path.join(out_dir, a)
            os.makedirs(p, exist_ok=True)
            with open(os.path.join(p, f"{g}-{k}.json"), "w", encoding="utf-8") as f:
                json.dump(comp, f, ensure_ascii=False, separators=(",", ":"))
    idx[a] = info

# cidade inteira, por grupo (para o "Ver todas" da página inicial)
cid_info = {}
for g in ORDEM:
    lst = sorted(cidade[g], key=lambda x: dkey(x[1]), reverse=True)
    n_chunks = (len(lst) + CHUNK - 1) // CHUNK
    cid_info[g] = [len(lst), n_chunks, dict(Counter(pedido(r) for _, r in lst if r[1] == 116))]
    p = os.path.join(out_dir, "_cidade"); os.makedirs(p, exist_ok=True)
    for k in range(n_chunks):
        comp = [[vi, r[4], r[1], r[2], r[3], SIT.get(r[6], 2), ementa(r[5]), r[7], pedido(r)] for vi, r in lst[k*CHUNK:(k+1)*CHUNK]]
        with open(os.path.join(p, f"{g}-{k}.json"), "w", encoding="utf-8") as f:
            json.dump(comp, f, ensure_ascii=False, separators=(",", ":"))
    if g == "bairro":   # também separado por tipo de pedido, para os filtros
        por_p = defaultdict(list)
        for vi, r in lst: por_p[pedido(r)].append((vi, r))
        cid_info[g].append({})
        for pk, pl in por_p.items():
            nk = (len(pl) + CHUNK - 1) // CHUNK
            cid_info[g][3][pk] = nk
            for k in range(nk):
                comp = [[vi, r[4], r[1], r[2], r[3], SIT.get(r[6], 2), ementa(r[5]), r[7], pk] for vi, r in pl[k*CHUNK:(k+1)*CHUNK]]
                with open(os.path.join(p, f"{g}-{pk}-{k}.json"), "w", encoding="utf-8") as f:
                    json.dump(comp, f, ensure_ascii=False, separators=(",", ":"))
todas = sorted(((vi, r) for g in ORDEM for vi, r in cidade[g]), key=lambda x: dkey(x[1]), reverse=True)
RECENTES = [[vi, r[4], r[1], r[2], r[3], SIT.get(r[6], 2), ementa(r[5]), r[7], pedido(r)] for vi, r in todas[:40]]

# relatório
nfiles = sum(len(fs) for _, _, fs in os.walk(out_dir))
size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(out_dir) for f in fs)
print("arquivos de dados:", nfiles, "tamanho MB:", round(size/1e6, 1))
print("geral:", dict(geral), "total:", sum(geral.values()))
for (g, m), n in sorted(por_motivo.items(), key=lambda x: -x[1]):
    print(f"  {g:10s} {n:7d}  {m}")
falt = {a: (i["total_api"], i["baixado"]) for a, i in idx.items() if (i["total_api"] or 0) - i["antes"] != i["baixado"]}
print("diferenças total API x baixado:", falt)
print("tipos:", dict(tipos_vistos))

# ======================= busca por lugar e pedidos repetidos =======================
from enderecos import generica, NOMES_PEDIDO, sem_acento
VIDX = {v["autor"]: i for i, v in enumerate(META["V"])}
acento = defaultdict(Counter)
todos = []   # (autor, row, rua, bairro, pedido)
for v in META["V"]:
    a = v["autor"]
    for r in list({r[0]: r for r in d["by"].get(a, [])}.values()):
        for w in re.findall(r"[a-zà-öø-ÿ0-9]+", (r[5] or "").lower()):
            acento[sem_acento(w)][w] += 1
        ru, ba, p = analisar(r[5])
        if ru and not ba and generica(ru):
            ru = None
        if ru or ba:
            todos.append((a, r, ru, ba, p if r[1] == 116 else ""))

def bonito(norm):
    peq = {"de", "da", "do", "das", "dos", "e"}
    out = []
    for w in norm.split():
        if w in peq: out.append(w); continue
        if re.fullmatch(r"[ivx]+|cpa|[a-z]", w): out.append(w.upper()); continue
        best = acento[w].most_common(1)[0][0] if acento.get(w) else w
        out.append(best[:1].upper() + best[1:])
    return " ".join(out)

# fragmentos por bairro (ou pela inicial da rua, quando não há bairro)
por_lugar = defaultdict(list)
for t in todos:
    chave = "b:" + t[3] if t[3] else "r:" + (t[2][len(t[2].split()[0])+1:][:1] or "_")
    por_lugar[chave].append(t)
ALVO = 900  # itens por arquivo, aproximado
shards, atual, tam = [], [], 0
for chave, lst in sorted(por_lugar.items(), key=lambda x: x[0]):
    if tam and tam + len(lst) > ALVO:
        shards.append(atual); atual, tam = [], 0
    atual.append(chave); tam += len(lst)
if atual: shards.append(atual)
shard_de = {c: i for i, cs in enumerate(shards) for c in cs}
ldir = os.path.join(SAIDA, "lugar")
shutil.rmtree(ldir, ignore_errors=True); os.makedirs(ldir)
for i, cs in enumerate(shards):
    items = []
    for c in cs:
        for a, r, ru, ba, p in por_lugar[c]:
            items.append([VIDX[a], r[4], r[1], r[2], r[3], SIT.get(r[6], 2), ementa(r[5]), r[7], p, ru or "", ba or ""])
    items.sort(key=lambda x: (x[1][6:10], x[1][3:5], x[1][0:2]), reverse=True)
    json.dump(items, open(os.path.join(ldir, f"{i}.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

# índice de lugares para a busca
bairros, ruas = Counter(), Counter()
for a, r, ru, ba, p in todos:
    if ba: bairros[ba] += 1
    if ru: ruas[(ru, ba or "")] += 1
nomes = {}
def nome(n):
    if n not in nomes: nomes[n] = bonito(n)
    return nomes[n]
def shard_of(ru, ba):
    return shard_de["b:" + ba] if ba else shard_de["r:" + (ru[len(ru.split()[0])+1:][:1] or "_")]
LUG = {"b": [[nome(b), b, n, shard_of(None, b)] for b, n in bairros.most_common()],
       "r": [[nome(ru), ru, ba, n, shard_of(ru, ba)] for (ru, ba), n in ruas.most_common()],
       "nb": {b: nome(b) for b in bairros}}
json.dump(LUG, open(os.path.join(SAIDA, "lugares.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

# pedidos repetidos: mesma rua (+ bairro) e mesmo tipo de pedido, só indicações
grp = defaultdict(list)
for a, r, ru, ba, p in todos:
    if r[1] != 116 or not p or p == "outro": continue
    if ru:
        grp[("r", ru, ba or "", p)].append((r[4], VIDX[a]))
    elif ba:
        grp[("b", "", ba, p)].append((r[4], VIDX[a]))
def dsort(x): return x[0][6:10] + x[0][3:5] + x[0][0:2]
REP = []
for (nivel, ru, ba, p), lst in grp.items():
    if len(lst) < 2: continue
    lst.sort(key=dsort)
    REP.append([nivel, nome(ru) if ru else "", ru, nome(ba) if ba else "", ba, p, len(lst),
                [x[0] for x in lst], sorted({x[1] for x in lst}), shard_of(ru or None, ba) if (ba or ru) else 0])
REP.sort(key=lambda x: (-x[6], x[1], x[3]))
json.dump({"P": NOMES_PEDIDO, "R": REP}, open(os.path.join(SAIDA, "repetidos.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

ind_total = sum(1 for v in META["V"] for r in d["by"].get(v["autor"], []) if r[1] == 116)
ind_com = sum(1 for t in todos if t[1][1] == 116)
print("busca: propostas com endereço", len(todos), "| indicações com endereço", ind_com, "de", ind_total,
      "| arquivos de lugar", len(shards), "| bairros", len(bairros), "| ruas", len(ruas))
print("repetidos: ruas", sum(1 for x in REP if x[0] == "r"), "bairro inteiro", sum(1 for x in REP if x[0] == "b"))
for f in ("lugares.json", "repetidos.json"):
    print(f, round(os.path.getsize(os.path.join(SAIDA, f))/1e6, 2), "MB")

# Prefeitura (robo/prefeitura.py, release "prefeitura")
try:
    PREF = montar_prefeitura(os.path.join(ESTADO, "prefeitura"), SAIDA)
except Exception as e:
    print("prefeitura: ERRO", e, "(a seção fica sem dados nesta versão)")
    PREF = None

# agenda das sessões (robo/documentos.py)
AGENDA = None
try:
    _sj = os.path.join(ESTADO, "sessoes.json")
    if not os.path.exists(_sj):
        _sj = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sessoes_semente.json")  # até o robô do PC baixar a agenda
    SJ = json.load(open(_sj, encoding="utf-8"))
    hoje = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 4 * 3600))
    lst = sorted(SJ.get("s", []), key=lambda x: (x[3], x[4] or ""))
    arq = SJ.get("a", {})
    com = lambda x: x + [arq.get(str(x[0]), [])]
    ords = [x for x in lst if x[1] == "O" and x[3] >= "2026-01-01"]
    dias = Counter(time.strftime("%w", time.strptime(x[3], "%Y-%m-%d")) for x in ords)
    horas = Counter(x[4] for x in ords)
    AGENDA = {"prox": [com(x) for x in lst if x[3] >= hoje][:10], "ult": [com(x) for x in lst if x[3] < hoje][-12:][::-1],
              "dias": [k for k, _ in dias.most_common(2)], "hora": horas.most_common(1)[0][0] if horas else None, "hoje": hoje}
    print(f"agenda: {len(AGENDA['prox'])} sessões marcadas a partir de hoje")
except FileNotFoundError:
    print("agenda: ainda sem a lista de sessões")
MESES_OUT = {ym: {"t": m["t"], "g": dict(m["g"]), "p": {k: [n, len(m["pv"][k])] for k, n in m["p"].items()}}
             for ym, m in sorted(MESES.items()) if ym >= "2025-01"}

# página inicial: resumo da cidade, eleição de 2024 e o índice geral
TSE = json.load(open(os.path.join(RAIZ, "tse2024.json"), encoding="utf-8"))
# comissões e contato do gabinete (robo/documentos.py), votos de 2024 (TSE, robo/prefeitura.py)
GAB, VOTOS = {}, {}
try:
    _g = os.path.join(ESTADO, "gabinetes.json")
    GJ = json.load(open(_g if os.path.exists(_g) else os.path.join(RAIZ, "gabinetes_semente.json"), encoding="utf-8"))
    for _cnome, membros in GJ.get("comissoes", []):
        for vid, cargo in membros:
            GAB.setdefault(str(vid), {"c": []})["c"].append([_cnome.title().replace(" E ", " e ").replace(" Da ", " da ").replace(" Do ", " do ").replace(" Dos ", " dos ").replace(" De ", " de "), cargo])
    for vid, ct in GJ.get("contato", {}).items():
        GAB.setdefault(str(vid), {"c": []}).update({"tel": ct[0], "em": ct[1]})
except FileNotFoundError:
    print("gabinetes: sem dados ainda")
try:
    VJ = json.load(open(os.path.join(ESTADO, "prefeitura", "votos2024.json"), encoding="utf-8"))
    for vid, t in TSE.items():
        if not vid.startswith("_") and str(t[0]) in VJ:
            VOTOS[vid] = VJ[str(t[0])][1]
    print(f"votos 2024: {len(VOTOS)} vereadores")
except (FileNotFoundError, ValueError):
    print("votos 2024: ainda sem o arquivo do TSE")

# falas nas atas inteiras (robo/ler_atas.py + robo/falas.py)
FALAS = None
try:
    import falas as _falas
    _pj = json.load(open(os.path.join(ESTADO, "presenca.json"), encoding="utf-8")).get("sessoes", {}) if os.path.exists(os.path.join(ESTADO, "presenca.json")) else {}
    FALAS = _falas.analisar(ESTADO, META, TSE, {v["id"]: i for i, v in enumerate(META["V"])}, _pj)
    if FALAS:
        print(f"falas: {FALAS['natas']} atas com texto de {FALAS['total']}; {len(FALAS['v'])} vereadores com fala")
except Exception as e:
    print("falas: ERRO", e)


# emendas impositivas no Portal da Transparência da Prefeitura (robo/prefeitura.py + robo/impositivas.py)
EMI = None
try:
    import impositivas as _imp
    EMI = _imp.montar(os.path.join(ESTADO, "prefeitura"), META, TSE, SAIDA)
except Exception as e:
    print("emendas impositivas: ERRO", e)


# leis aprovadas desde 2025 (robo/documentos.py): de autoria própria, sem nome de rua, título, utilidade pública e data comemorativa
NORMAS, NORMASINFO = {}, None
try:
    NJ = json.load(open(os.path.join(ESTADO, "normas.json"), encoding="utf-8"))
    ids_v = {v["id"] for v in META["V"]}
    lst = []
    for n in sorted(NJ, key=lambda n: (n.get("ano") or "", int(n.get("numero") or 0)), reverse=True):
        aut = [a for a in n.get("autores", []) if a in ids_v]
        if not aut:
            continue
        cat = categoria_norma(n["tipo"], n["ementa"])
        lst.append([n["id"], n["tipo"], n["numero"], n["ano"], n["data"], n["situacao"], n["ementa"], n["html"], aut, n.get("outros", []), cat])
    for v in META["V"]:
        mine = [x for x in lst if v["id"] in x[8]]
        lei = [x for x in mine if x[10] == "lei"]
        if mine:
            NORMAS[v["id"]] = [len(lei), sum(1 for x in lei if len(x[8]) == 1 and not x[9]), sum(1 for x in mine if x[10] in NOMES_NAO_CONTA),
                               sum(1 for x in lei if (x[5] or "").lower().startswith("em vigor"))]
    NORMASINFO = {"total": len(lst), "leis": sum(1 for x in lst if x[10] == "lei"), "sem_autor_vereador": len(NJ) - len(lst),
                  "tipos": {str(k): v for k, v in TIPOS_LEI.items()}, "nao": NOMES_NAO_CONTA}
    with open(os.path.join(SAIDA, "normas.json"), "w", encoding="utf-8") as f:
        json.dump(lst, f, ensure_ascii=False, separators=(",", ":"))
    print(f"leis: {len(lst)} normas com vereador autor; {NORMASINFO['leis']} contam como lei")
except FileNotFoundError:
    print("leis: ainda sem a lista de normas")

# emendas ao orçamento desde 2025 (texto extraído por robo/documentos.py)
EMENDAS, EMENDASINFO = {}, None
try:
    EJ = json.load(open(os.path.join(ESTADO, "emendas.json"), encoding="utf-8"))
except FileNotFoundError:
    EJ = {}
lst_e = []
for vi, v in enumerate(META["V"]):
    for r in d["by"].get(v["autor"], []):
        if r[1] == 108 and (r[4] or "")[-4:] >= "2025" and ORCAMENTO.search(r[5] or ""):
            txt = (EJ.get(str(r[0])) or {}).get("txt", "")
            dest, val = destino_emenda(txt)
            lst_e.append([vi, r[4], r[2], r[3], ementa(r[5]), r[7], alvo_emenda(r[5], txt), dest, val, 1 if txt else 0])
lst_e.sort(key=lambda x: dkey([0, 0, 0, 0, x[1]]), reverse=True)
for vi, v in enumerate(META["V"]):
    mine = [x for x in lst_e if x[0] == vi]
    if mine:
        EMENDAS[v["id"]] = [len(mine), round(sum(x[8] or 0 for x in mine), 2), sum(1 for x in mine if x[8])]
por_dest = Counter()
for x in lst_e:
    if x[7] and x[8]:
        por_dest[x[7].split(" · ")[0].split(";")[0].strip()] += x[8]
EMENDASINFO = {"total": len(lst_e), "lidas": sum(x[9] for x in lst_e), "com_destino": sum(1 for x in lst_e if x[7]),
               "alvos": dict(Counter(x[6] for x in lst_e)), "por_destino": [[k, round(v, 2)] for k, v in por_dest.most_common(12)]}
with open(os.path.join(SAIDA, "emendas.json"), "w", encoding="utf-8") as f:
    json.dump(lst_e, f, ensure_ascii=False, separators=(",", ":"))
print(f"emendas ao orçamento: {len(lst_e)}; com texto lido: {EMENDASINFO['lidas']}; com destino: {EMENDASINFO['com_destino']}")

# presença nas sessões ordinárias, pelas atas (robo/presenca.py)
PRES, PRESINFO = {}, None
try:
    PJ = json.load(open(os.path.join(ESTADO, "presenca.json"), encoding="utf-8"))
    ses = sorted(((sid, x) for sid, x in PJ.get("sessoes", {}).items() if x.get("ok") and x.get("data")), key=lambda kv: kv[1]["data"])
    lista_s = [[int(sid), x["data"], x.get("num"), x.get("url")] for sid, x in ses]
    por_v = {}
    for v in META["V"]:
        st = []
        for sid, x in ses:
            vid = v["id"]
            st.append("p" if vid in x["pres"] else (x["aus"].get(str(vid)) or "-"))
        cont = Counter(st)
        if cont["p"] + cont["j"] + cont["s"] + cont["l"]:
            PRES[v["id"]] = [cont["p"], cont["j"], cont["s"], cont["l"]]
            por_v[v["id"]] = "".join(st)
    nao = sorted(((sid, x) for sid, x in PJ.get("sessoes", {}).items() if not x.get("ok")), key=lambda kv: kv[1].get("data") or "")
    PRESINFO = {"lidas": len(ses), "total": len(PJ.get("sessoes", {})), "de": ses[0][1]["data"] if ses else None, "ate": ses[-1][1]["data"] if ses else None,
                "nao": [[int(sid), x.get("data"), x.get("num"), x.get("url"), x.get("motivo")] for sid, x in nao]}
    with open(os.path.join(SAIDA, "presenca.json"), "w", encoding="utf-8") as f:
        json.dump({"s": lista_s, "v": por_v}, f, ensure_ascii=False, separators=(",", ":"))
    # lista de atas (lidas e não lidas) para a página de atas
    ATAS = []
    for sid, x in sorted(PJ.get("sessoes", {}).items(), key=lambda kv: kv[1].get("data") or "", reverse=True):
        ATAS.append([int(sid), x.get("data"), x.get("num"), x.get("url"), 1 if x.get("ok") else 0,
                     x.get("pres") if x.get("ok") else [], x.get("aus") if x.get("ok") else {}, "" if x.get("ok") else x.get("motivo", "")])
    with open(os.path.join(SAIDA, "atas.json"), "w", encoding="utf-8") as f:
        json.dump(ATAS, f, ensure_ascii=False, separators=(",", ":"))
    print(f"presença: {len(ses)} atas lidas de {PRESINFO['total']}; {len(PRES)} vereadores com dados")
except FileNotFoundError:
    print("presença: ainda sem atas lidas")
# logomarca e ícone
for _f in ("logo.webp", "logo-p.webp", "icone.png"):
    if os.path.exists(os.path.join(RAIZ, _f)):
        shutil.copy(os.path.join(RAIZ, _f), SAIDA)
# fotos dos vereadores (robo/fotos/<id>.jpg), copiadas para o site
FDIR = os.path.join(RAIZ, "fotos")
shutil.rmtree(os.path.join(SAIDA, "fotos"), ignore_errors=True)
FOTOS = []
if os.path.isdir(FDIR):
    shutil.copytree(FDIR, os.path.join(SAIDA, "fotos"))
    FOTOS = sorted(int(f[:-4]) for f in os.listdir(FDIR) if f.endswith(".jpg"))
TOPB = [[nome(b), b, n, shard_of(None, b)] for b, n in bairros.most_common(12)]
REPTOP = [x for x in REP if x[0] == "r"][:60]
INDEX = {"coletado": d.get("coletado"), "M": motivos, "idx": idx, "geral": dict(geral),
         "cid": cid_info, "ped": dict(ped_cidade), "rec": RECENTES, "topb": TOPB, "rep": REPTOP, "nrep": sum(1 for x in REP if x[0] == "r" and x[6] >= 3), "P": NOMES_PEDIDO, "tse": {k: v for k, v in TSE.items() if not k.startswith("_")}, "fotos": FOTOS, "pres": PRES, "presinfo": PRESINFO, "normas": NORMAS, "normasinfo": NORMASINFO, "emendas": EMENDAS, "emendasinfo": EMENDASINFO, "agenda": AGENDA, "meses": MESES_OUT, "pref": PREF, "gab": GAB, "votos": VOTOS, "falas": FALAS, "emi": EMI,
         "motivos": [[g, m, n] for (g, m), n in sorted(por_motivo.items(), key=lambda x: (ORDEM.index(x[0][0]), -x[1]))]}
html = open(os.path.join(RAIZ, "template.html"), encoding="utf-8").read()
html = html.replace("__META__", json.dumps(META, ensure_ascii=False, separators=(",", ":")))
html = html.replace("__INDEX__", json.dumps(INDEX, ensure_ascii=False, separators=(",", ":")))
open(os.path.join(SAIDA, "index.html"), "w", encoding="utf-8").write(html)


# checagem final do site gerado
falta = [f for f in ("index.html", "lugares.json", "repetidos.json") if not os.path.exists(os.path.join(SAIDA, f))]
if falta or nfiles == 0:
    sys.exit("site incompleto: " + ", ".join(falta or ["sem arquivos de dados"]))
open(os.path.join(SAIDA, ".nojekyll"), "w").close()
