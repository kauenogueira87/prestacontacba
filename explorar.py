import requests, re, json
from urllib.parse import urljoin
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (PrestaContaCBA)"
B="https://transparencia.cuiaba.mt.gov.br"
fila=[B+"/gestao/.quasar/dev-spa/client-entry.js"]; vistos=set(); rotas=set(); arqs=[]
while fila and len(vistos)<700:
    u=fila.pop(0)
    if u in vistos: continue
    vistos.add(u)
    try: t=S.get(u,timeout=30).text
    except Exception: continue
    for m in re.findall(r'''(?:import|from)\s*\(?\s*["']([^"']+)["']''',t):
        if m.startswith("http") and "transparencia.cuiaba" not in m: continue
        if "node_modules" in m: continue
        v=urljoin(u,m)
        if v not in vistos: fila.append(v)
    for r in re.findall(r'''["'`]/?(api/[A-Za-z0-9_\-/${}.]+)''',t): rotas.add(r)
    for r in re.findall(r'''["'`](/[a-z0-9\-]+(?:/[a-z0-9\-:]+)*)["'`]''',t):
        if re.search(r"emend|conven|repass",r): rotas.add("ROTA "+r)
    if re.search(r"emend",t,re.I): arqs.append(u)
print("modulos",len(vistos))
print("\n".join(sorted(rotas)))
print("ARQS com emenda:"); print("\n".join(arqs[:40]))
for u in arqs[:6]:
    t=S.get(u,timeout=30).text
    for m in re.finditer(r"emend",t,re.I):
        print("--",u.split('/')[-1],t[max(0,m.start()-200):m.start()+200].replace("\n"," ")[:400])
        break
