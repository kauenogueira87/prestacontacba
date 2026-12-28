import requests, json, os
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (PrestaContaCBA)"
B="https://transparencia.cuiaba.mt.gov.br"
todos=[];pg=1
while True:
    j=S.get(B+f"/api/emenda-parlamentar?per_page=100&page={pg}",timeout=60).json()
    todos+=j["data"]
    if pg>=j.get("last_page",1): break
    pg+=1
os.makedirs("saida_explorar",exist_ok=True)
json.dump(todos,open("saida_explorar/emendas.json","w",encoding="utf-8"),ensure_ascii=False)
print("total",len(todos))
for u in ["/emenda-parlamentar","/emendas-parlamentares","/gestao/emenda-parlamentar","/portal/emenda-parlamentar","/"]:
    r=S.get(B+u,timeout=60,allow_redirects=False); print(u,r.status_code,r.headers.get("location"),len(r.text),r.text[:200].replace("\n"," "))
