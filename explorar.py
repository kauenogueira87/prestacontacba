import requests, re, json
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (PrestaContaCBA)"
B="https://transparencia.cuiaba.mt.gov.br"
out={}
h=S.get(B+"/gestao/",timeout=60).text
assets=re.findall(r'(?:src|href)="([^"]+\.js)"',h)
print("assets",assets[:10])
rotas=set()
for a in assets[:6]:
    u=a if a.startswith("http") else B+(a if a.startswith("/") else "/gestao/"+a)
    js=S.get(u,timeout=90).text
    rotas|=set(re.findall(r'["`/](api/[a-zA-Z0-9_\-/]+)',js))
    for m in re.findall(r'import\("([^"]+\.js)"\)|from"([^"]+\.js)"',js)[:0]: pass
    chunks=set(re.findall(r'["\'](\./[A-Za-z0-9_\-\.]+\.js|assets/[A-Za-z0-9_\-\.]+\.js)["\']',js))
    for c in list(chunks)[:400]:
        cu=B+"/gestao/"+c.replace("./","assets/") if c.startswith("./") else B+"/gestao/"+c
        try:
            t=S.get(cu,timeout=30).text
            rotas|=set(re.findall(r'["`/](api/[a-zA-Z0-9_\-/]+)',t))
        except Exception as e: pass
r=sorted(rotas); print("ROTAS",len(r)); print("\n".join(r))
print("== emendas/convenios")
for p in [x for x in r if re.search(r"emend|conven|repass|transfer",x,re.I)]:
    for q in ["?per_page=2","?per_page=2&exercicio=2026","?per_page=2&exercicio=2026&codigo_entidade=1113125"]:
        try:
            x=S.get(B+"/"+p+q,timeout=60)
            print(p+q,x.status_code,x.text[:700].replace("\n"," "))
            if x.status_code==200: break
        except Exception as e: print(p,e)
# empenhos com emenda_id
n=0;ex=[]
for pg in range(1,40):
    j=S.get(B+f"/api/empenhos?codigo_entidade=1113125&exercicio=2026&per_page=100&page={pg}",timeout=60).json()
    for d in j["data"]:
        if d.get("emenda_id"): n+=1; ex.append({k:d.get(k) for k in ["numero","emenda_id","credor_nome","valor","valor_pago","fonte_detalh_nome","historico"]})
print("empenhos com emenda_id em 3900:",n); print(json.dumps(ex[:4],ensure_ascii=False)[:2500])
