import requests, json, collections
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (PrestaContaCBA)"
B="https://apidatalake.tesouro.gov.br/ords/siconfi/tt/"
def get(u):
    r=S.get(B+u,timeout=60); return r.json().get("items",[])
out={}
for nome,u in [("rreo3_2026_5","rreo?an_exercicio=2026&nr_periodo=5&co_tipo_demonstrativo=RREO&no_anexo=RREO-Anexo%2003&co_esfera=M&id_ente=5103403"),
               ("rreo1_2026_5","rreo?an_exercicio=2026&nr_periodo=5&co_tipo_demonstrativo=RREO&no_anexo=RREO-Anexo%2001&co_esfera=M&id_ente=5103403"),
               ("rgf1_2026_2","rgf?an_exercicio=2026&in_periodicidade=Q&nr_periodo=2&co_tipo_demonstrativo=RGF&no_anexo=RGF-Anexo%2001&co_esfera=M&co_poder=E&id_ente=5103403"),
               ("rgf2_2026_2","rgf?an_exercicio=2026&in_periodicidade=Q&nr_periodo=2&co_tipo_demonstrativo=RGF&no_anexo=RGF-Anexo%2002&co_esfera=M&co_poder=E&id_ente=5103403"),
               ("rgf4_2026_2","rgf?an_exercicio=2026&in_periodicidade=Q&nr_periodo=2&co_tipo_demonstrativo=RGF&no_anexo=RGF-Anexo%2004&co_esfera=M&co_poder=E&id_ente=5103403"),
               ("rreo3_2026_6","rreo?an_exercicio=2026&nr_periodo=6&co_tipo_demonstrativo=RREO&no_anexo=RREO-Anexo%2003&co_esfera=M&id_ente=5103403")]:
    try:
        it=get(u); print(nome,len(it))
        # conta x coluna -> valor (resumo legível)
        cols=collections.OrderedDict()
        for x in it: cols.setdefault(x["coluna"],0); cols[x["coluna"]]+=1
        contas=collections.OrderedDict()
        for x in it: contas.setdefault((x.get("cod_conta"),x.get("conta")),{})[x["coluna"]]=x.get("valor")
        out[nome]={"colunas":list(cols),"contas":[[c[0],c[1],v] for c,v in contas.items()]}
    except Exception as e: print(nome,"ERRO",e)
json.dump(out,open("saida_explorar/siconfi.json","w"),ensure_ascii=False,indent=0)
# Prefeitura: credores e parâmetros
P="https://transparencia.cuiaba.mt.gov.br/api/"
for u in ["credores?per_page=3&exercicio=2025","credores?per_page=3&ordem=valor_pago&direcao=desc","despesa-funcional-hierarquia?exercicio=2026&codigo_entidade=1113125"]:
    r=S.get(P+u,timeout=60); print("==",u,r.status_code); print(r.text[:1500])
import time
t=time.time(); n=0
for p in range(1,6):
    r=S.get(P+f"empenhos?codigo_entidade=1113125&exercicio=2026&per_page=100&page={p}",timeout=90); n+=len(r.content)
print("5 páginas de empenhos em",round(time.time()-t,1),"s",n,"bytes")
