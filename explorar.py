import requests, re, json
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (PrestaContaCBA)"
B="https://transparencia.cuiaba.mt.gov.br"
for u in ["/api/emenda-parlamentar?per_page=3","/api/emenda-parlamentar/estatisticas","/api/emenda-parlamentar/por-tipo","/api/emenda-parlamentar/por-esfera"]:
    r=S.get(B+u,timeout=60); print("==",u,r.status_code); print(r.text[:2500])
# portal antigo
h=S.get(B+"/portaltransparencia/transparencia/",timeout=60).text
js=re.findall(r'src="([^"]+\.js)"',h); print("JS",js)
for j in js:
    if "main" not in j: continue
    t=S.get(B+"/portaltransparencia/transparencia/"+j,timeout=90).text
    print("main",len(t))
    urls=sorted(set(re.findall(r'["\'](https?://[^"\']+|/[a-zA-Z0-9_\-]+/[a-zA-Z0-9_\-/]+)["\']',t)))
    print("\n".join(u for u in urls if re.search(r"api|ws|rest|servic|conven|repass",u,re.I))[:5000])
    for m in re.finditer(r"convenio-repasses|ConvenioRepasse|convenioRepasse",t):
        print("--",t[max(0,m.start()-300):m.start()+300].replace("\n"," "))
