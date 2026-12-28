import requests, re, json
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (PrestaContaCBA)"
B="https://transparencia.cuiaba.mt.gov.br"
todos=[];pg=1
while True:
    j=S.get(B+f"/api/emenda-parlamentar?per_page=100&page={pg}",timeout=60).json()
    todos+=j["data"]
    if pg>=j.get("last_page",1): break
    pg+=1
print("total",len(todos), {k:v for k,v in j.items() if k!="data" and k!="links"})
mun=[x for x in todos if x.get("esfera")=="Municipal"]
print("municipais",len(mun))
import collections
print(collections.Counter((x["exercicio"],x["classificacao"],x["tipo"]) for x in todos))
print(collections.Counter(x["autor"] for x in mun).most_common(40))
for x in mun[:60]:
    print(x["id"],x["exercicio"],x["numero"],x["autor"][:40],"|",x["valor"],x["valor_empenhado"],x["valor_pago"],x["valor_resto_pago"],"|",x["situacao"],"|",(x["objeto"] or "")[:90].replace("\n"," "),"|",x.get("local_beneficiado"))
pago=[x for x in mun if float(x["valor_pago"] or 0)>0 or float(x["valor_resto_pago"] or 0)>0]
for x in pago[:2]:
    d=S.get(B+f"/api/emenda-parlamentar/{x['id']}",timeout=60)
    print("== DETALHE",x["id"],d.status_code); print(d.text[:4000])
d=S.get(B+f"/api/emenda-parlamentar/{mun[0]['id']}",timeout=60); print("== DETALHE0",d.text[:2500])
# portal antigo: emendas impositivas
for u in ["/portaltransparencia/api/apiemendaparlamentar","/portaltransparencia/apiemendaparlamentar"]:
    r=S.get(B+u,timeout=60); print("==",u,r.status_code,r.text[:600])
