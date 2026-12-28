import requests, re
S=requests.Session(); S.headers["User-Agent"]="Mozilla/5.0 (PrestaContaCBA)"
B="https://transparencia.cuiaba.mt.gov.br"
for f in ["src/pages/convenios/ConveniosOutrosRepassesPage.vue","src/pages/convenios/CadastroEmendasParlamentaresPage.vue"]:
    t=S.get(B+"/gestao/"+f,timeout=30).text
    print("=====",f,len(t))
    for m in re.finditer(r"https?://[^\"'`\s]+|\.(get|post)\(|api\.|axios|fetch\(|baseURL|endpoint|url:|/emend[^\"'`]*",t):
        print("  ",t[max(0,m.start()-120):m.start()+220].replace("\n"," "))
# serviços importados
t=S.get(B+"/gestao/src/pages/convenios/CadastroEmendasParlamentaresPage.vue",timeout=30).text
for imp in re.findall(r'from\s+"(/gestao/src/[^"]+)"',t):
    s=S.get(B+imp,timeout=30).text
    print("=== IMPORT",imp,len(s)); print(s[:2500])
