"""Gera o site estático a partir da coleta.

Uso: python robo/gerar.py estado_novo dist
"""
import json, os, re, shutil, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from classificar import classificar, GRUPOS

RAIZ = os.path.dirname(os.path.abspath(__file__))
ESTADO, SAIDA = sys.argv[1], sys.argv[2]
BRUTO = os.path.join(ESTADO, "propostas.json")
META = json.load(open(os.path.join(ESTADO, "meta.json"), encoding="utf-8"))
CHUNK = 2000
ORDEM = ["bairro", "cobranca", "homenagem", "lei", "outros"]
SIT = {"Tramitando": 0, "Arquivado": 1}

d = json.load(open(BRUTO, encoding="utf-8"))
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
for v in META["V"]:
    a = v["autor"]
    rows = d["by"].get(a, [])
    # sem duplicatas (mesmo id)
    rows = list({r[0]: r for r in rows}.values())
    grupos = defaultdict(list)
    for r in rows:
        g, m = classificar(r[1], r[5])
        tipos_vistos[r[1]] += 1
        por_motivo[(g, m)] += 1
        grupos[g].append(r)
        r.append(motivo_id(m))
    info = {"total_api": d["tot"].get(a), "baixado": len(rows), "g": {}}
    for g in ORDEM:
        lst = sorted(grupos.get(g, []), key=dkey, reverse=True)
        geral[g] += len(lst)
        n_chunks = (len(lst) + CHUNK - 1) // CHUNK
        info["g"][g] = [len(lst), n_chunks]
        for k in range(n_chunks):
            part = lst[k*CHUNK:(k+1)*CHUNK]
            comp = [[r[4], r[1], r[2], r[3], SIT.get(r[6], 2), ementa(r[5]), r[7], r[9]] for r in part]
            p = os.path.join(out_dir, a)
            os.makedirs(p, exist_ok=True)
            with open(os.path.join(p, f"{g}-{k}.json"), "w", encoding="utf-8") as f:
                json.dump(comp, f, ensure_ascii=False, separators=(",", ":"))
    idx[a] = info

INDEX = {"coletado": d.get("coletado"), "M": motivos, "idx": idx, "geral": dict(geral),
         "motivos": [[g, m, n] for (g, m), n in sorted(por_motivo.items(), key=lambda x: (ORDEM.index(x[0][0]), -x[1]))]}
html = open(os.path.join(RAIZ, "template.html"), encoding="utf-8").read()
html = html.replace("__META__", json.dumps(META, ensure_ascii=False, separators=(",", ":")))
html = html.replace("__INDEX__", json.dumps(INDEX, ensure_ascii=False, separators=(",", ":")))
open(os.path.join(SAIDA, "index.html"), "w", encoding="utf-8").write(html)

# relatório
nfiles = sum(len(fs) for _, _, fs in os.walk(out_dir))
size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(out_dir) for f in fs)
print("arquivos de dados:", nfiles, "tamanho MB:", round(size/1e6, 1))
print("geral:", dict(geral), "total:", sum(geral.values()))
for (g, m), n in sorted(por_motivo.items(), key=lambda x: -x[1]):
    print(f"  {g:10s} {n:7d}  {m}")
falt = {a: (i["total_api"], i["baixado"]) for a, i in idx.items() if i["total_api"] != i["baixado"]}
print("diferenças total API x baixado:", falt)
print("tipos:", dict(tipos_vistos))

# ======================= busca por lugar e pedidos repetidos =======================
from enderecos import analisar, generica, NOMES_PEDIDO, sem_acento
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

# checagem final do site gerado
falta = [f for f in ("index.html", "lugares.json", "repetidos.json") if not os.path.exists(os.path.join(SAIDA, f))]
if falta or nfiles == 0:
    sys.exit("site incompleto: " + ", ".join(falta or ["sem arquivos de dados"]))
open(os.path.join(SAIDA, ".nojekyll"), "w").close()
