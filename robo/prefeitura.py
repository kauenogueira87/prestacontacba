"""Coleta da Prefeitura de Cuiabá (roda no GitHub, os servidores da Prefeitura e do Tesouro aceitam).

Uso: python robo/prefeitura.py PASTA

Grava em PASTA (que vira a release "prefeitura"):
- empenhos_AAAA.json.gz: todos os empenhos do ano, do Portal da Transparência de Cuiabá (API aberta).
  O ano atual é baixado de novo a cada execução; o ano anterior, se o arquivo tiver mais de 7 dias.
- siconfi.json: relatórios fiscais que a Prefeitura entrega ao Tesouro Nacional (RREO e RGF), os mais recentes.
- cnpj.json: cadastro na Receita (dados públicos, via minhareceita.org) das empresas que mais receberam. Cresce aos poucos.
- ceis.json: empresas nos cadastros de punidos da CGU (CEIS e CNEP), se o download funcionar.
- emendas_parl.json: emendas parlamentares cadastradas no Portal da Transparência (autor, objeto, valor indicado, empenhado, pago).
Se algo falhar, mantém o arquivo que já estava na pasta.
"""
import csv, datetime as dt, gzip, io, json, os, re, sys, time, zipfile
import requests

PASTA = sys.argv[1] if len(sys.argv) > 1 else "prefeitura"
os.makedirs(PASTA, exist_ok=True)
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (PrestaContaCBA; robo de transparencia; github.com/kauenogueira87/prestacontacba)"
API = "https://transparencia.cuiaba.mt.gov.br/api/"
ENT = "1113125"           # Prefeitura Municipal de Cuiabá no portal
IBGE = "5103403"
SICONFI = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/"
CAMPOS = ["numero", "data", "orgao_codigo", "orgao_nome", "unidade_codigo", "unidade_nome", "funcao_nome", "subfuncao_nome",
          "programa_nome", "acao_nome", "conta_despesa_codigo", "conta_despesa_nome", "fonte_detalh_nome", "credor_cpf_cnpj", "credor_nome",
          "historico", "processo_compra_num", "processo_compra_ano", "processo_compra_modal", "licitacao_num", "licitacao_ano",
          "contrato_numero", "contrato_ano", "valor", "valor_liquidado", "valor_pago", "tipo", "mes"]
HOJE = dt.date.today()


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def jget(url, tent=4, **kw):
    for i in range(tent):
        try:
            r = S.get(url, timeout=90, **kw)
            if r.status_code == 200 and r.text[:1] in "{[":
                return r.json()
            log("resposta estranha", r.status_code, url[:120])
        except Exception as e:
            log("erro", e, url[:120])
        time.sleep(3 * (i + 1))
    raise RuntimeError("falhou: " + url)


def idade_dias(caminho):
    return (time.time() - os.path.getmtime(caminho)) / 86400 if os.path.exists(caminho) else 999


def empenhos(ano):
    arq = os.path.join(PASTA, f"empenhos_{ano}.json.gz")
    if ano < HOJE.year and idade_dias(arq) < 7:
        log(f"empenhos {ano}: arquivo recente, mantém")
        return
    linhas, pag, ult = [], 1, 1
    while pag <= ult:
        j = jget(f"{API}empenhos?codigo_entidade={ENT}&exercicio={ano}&per_page=100&page={pag}")
        ult = j.get("last_page") or 1
        for x in j.get("data") or []:
            linhas.append([x.get(c) for c in CAMPOS])
        if pag == 1:
            resumo = j.get("resumo")
        pag += 1
    if not linhas:
        raise RuntimeError(f"empenhos {ano}: vazio")
    vistos = {}
    for l in linhas:
        vistos[l[0]] = l      # sem repetidos (o mesmo empenho pode aparecer em duas páginas se a lista mudar no meio)
    with gzip.open(arq + ".tmp", "wt", encoding="utf-8") as f:
        json.dump({"campos": CAMPOS, "linhas": list(vistos.values()), "resumo": resumo, "baixado": time.strftime("%Y-%m-%dT%H:%M:%S")}, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(arq + ".tmp", arq)
    log(f"empenhos {ano}: {len(vistos)} (portal informa {resumo and j.get('total')})")


def siconfi():
    def itens(rel, **q):
        u = SICONFI + rel + "?" + "&".join(f"{k}={v}" for k, v in q.items()) + f"&co_esfera=M&id_ente={IBGE}"
        return jget(u).get("items", [])
    def tabela(it):
        t = {}
        for x in it:
            t.setdefault(x.get("cod_conta") or x.get("conta"), {"conta": x.get("conta")})[x["coluna"]] = x.get("valor")
        return t
    out = {"baixado": time.strftime("%Y-%m-%dT%H:%M:%S")}
    for ano in (HOJE.year, HOJE.year - 1):
        for per in range(6, 0, -1):
            a1 = itens("rreo", an_exercicio=ano, nr_periodo=per, co_tipo_demonstrativo="RREO", no_anexo="RREO-Anexo%2001")
            if a1:
                a3 = itens("rreo", an_exercicio=ano, nr_periodo=per, co_tipo_demonstrativo="RREO", no_anexo="RREO-Anexo%2003")
                out[f"rreo_{ano}"] = {"periodo": per, "anexo01": tabela(a1), "anexo03": tabela(a3), "populacao": a1[0].get("populacao")}
                log(f"siconfi RREO {ano}: bimestre {per}")
                break
        for per in range(3, 0, -1):
            r1 = itens("rgf", an_exercicio=ano, in_periodicidade="Q", nr_periodo=per, co_tipo_demonstrativo="RGF", no_anexo="RGF-Anexo%2001", co_poder="E")
            if r1:
                r2 = itens("rgf", an_exercicio=ano, in_periodicidade="Q", nr_periodo=per, co_tipo_demonstrativo="RGF", no_anexo="RGF-Anexo%2002", co_poder="E")
                r4 = itens("rgf", an_exercicio=ano, in_periodicidade="Q", nr_periodo=per, co_tipo_demonstrativo="RGF", no_anexo="RGF-Anexo%2004", co_poder="E")
                out[f"rgf_{ano}"] = {"periodo": per, "anexo01": tabela(r1), "anexo02": tabela(r2), "anexo04": tabela(r4)}
                log(f"siconfi RGF {ano}: quadrimestre {per}")
                break
    if not any(k.startswith("rreo_") for k in out):
        raise RuntimeError("siconfi vazio")
    with open(os.path.join(PASTA, "siconfi.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))


EM_CAMPOS = ["id", "exercicio", "numero", "tipo", "classificacao", "autor", "esfera", "area_governo_nome", "objeto", "justificativa",
             "valor", "valor_empenhado", "valor_liquidado", "valor_pago", "valor_resto_pago", "situacao", "local_beneficiado", "sincronizado_em"]
CNPJ_RE = re.compile(r"\b(\d{1,2})\.?(\d{3})\.?(\d{3})\s*/\s*(\d{4})\s*-?\s*(\d{2})\b")


def cnpjs_do_texto(t):
    return ["".join(m.groups()).zfill(14) for m in CNPJ_RE.finditer(t or "")]


def emendas_parl():
    """Emendas parlamentares do portal novo (/api/emenda-parlamentar), todas as páginas."""
    linhas, pag, ult = [], 1, 1
    while pag <= ult:
        j = jget(f"{API}emenda-parlamentar?per_page=100&page={pag}")
        ult = j.get("last_page") or 1
        linhas += [{k: x.get(k) for k in EM_CAMPOS} for x in j.get("data", [])]
        pag += 1
    if not linhas:
        raise RuntimeError("emendas: lista vazia")
    with open(os.path.join(PASTA, "emendas_parl.json"), "w", encoding="utf-8") as f:
        json.dump(linhas, f, ensure_ascii=False, separators=(",", ":"))
    log(f"emendas parlamentares: {len(linhas)}")


def publico(nome):
    return re.search(r"FUNDO|PREFEITURA|MUNIC[IÍ]PIO|SECRETARIA|ESTADO DE|MINIST[EÉ]RIO|INSTITUTO NACIONAL|CAIXA ECON|BANCO DO BRASIL|RECEITA FEDERAL|"
                     r"TRIBUNAL|C[AÂ]MARA MUNICIPAL|CUIABA-PREV|PREVID|UNI[AÃ]O FEDERAL|TESOURO|INSS|CONSELHO", nome or "", re.I)


def cnpjs(limite=450):
    """Cadastro na Receita das empresas que mais receberam (dados públicos). Guarda o que já tem e busca as que faltam."""
    arq = os.path.join(PASTA, "cnpj.json")
    cad = json.load(open(arq, encoding="utf-8")) if os.path.exists(arq) else {}
    soma = {}
    for ano in (HOJE.year, HOJE.year - 1):
        a = os.path.join(PASTA, f"empenhos_{ano}.json.gz")
        if not os.path.exists(a):
            continue
        d = json.load(gzip.open(a, "rt", encoding="utf-8"))
        i = {c: k for k, c in enumerate(d["campos"])}
        for l in d["linhas"]:
            doc = re.sub(r"\D", "", l[i["credor_cpf_cnpj"]] or "")
            if len(doc) == 14 and not publico(l[i["credor_nome"]]):
                soma[doc] = soma.get(doc, 0) + float(l[i["valor"]] or 0)
    # entidades que recebem emenda parlamentar (CNPJ escrito no objeto) vêm primeiro
    ae = os.path.join(PASTA, "emendas_parl.json")
    emd = []
    if os.path.exists(ae):
        for e in json.load(open(ae, encoding="utf-8")):
            emd += [c for c in cnpjs_do_texto((e.get("objeto") or "") + " " + (e.get("justificativa") or "")) if c not in emd]
    ordem = emd + [c for c, _ in sorted(soma.items(), key=lambda kv: -kv[1]) if c not in emd]
    falta = [c for c in ordem if c not in cad or (time.time() - cad[c].get("_t", 0)) > 120 * 86400][:limite]
    log(f"cnpj: {len(cad)} no arquivo, buscando {len(falta)} de {len(ordem)} (com {len(emd)} de emendas)")
    for c in falta:
        try:
            r = S.get("https://minhareceita.org/" + c, timeout=40)
            if r.status_code == 200:
                x = r.json()
                cad[c] = {"_t": int(time.time()), "razao": x.get("razao_social"), "abertura": x.get("data_inicio_atividade"),
                          "situacao": x.get("descricao_situacao_cadastral"), "capital": x.get("capital_social"), "porte": x.get("porte"),
                          "cnae": x.get("cnae_fiscal"), "cnae_desc": x.get("cnae_fiscal_descricao"), "natureza": x.get("natureza_juridica"),
                          "end": " ".join(str(x.get(k) or "") for k in ("logradouro", "numero", "bairro", "municipio", "uf")).strip(),
                          "socios": [s.get("nome_socio") for s in (x.get("qsa") or []) if s.get("nome_socio")]}
            elif r.status_code == 404:
                cad[c] = {"_t": int(time.time()), "nao_encontrado": True}
            elif r.status_code == 429:
                log("cnpj: limite de consultas, para por hoje"); break
        except Exception as e:
            log("cnpj erro", c, e)
        time.sleep(0.4)
    with open(arq, "w", encoding="utf-8") as f:
        json.dump(cad, f, ensure_ascii=False, separators=(",", ":"))


def ceis():
    """Cadastros de empresas punidas da CGU (CEIS e CNEP): arquivos diários do Portal da Transparência."""
    out = {}
    for base in ("ceis", "cnep"):
        ok = False
        for d in range(0, 8):
            dia = (HOJE - dt.timedelta(days=d)).strftime("%Y%m%d")
            try:
                r = S.get(f"https://portaldatransparencia.gov.br/download-de-dados/{base}/{dia}", timeout=120)
                if r.status_code == 200 and r.content[:2] == b"PK":
                    z = zipfile.ZipFile(io.BytesIO(r.content))
                    nome = z.namelist()[0]
                    txt = z.read(nome).decode("latin-1")
                    for row in csv.DictReader(io.StringIO(txt), delimiter=";"):
                        doc = re.sub(r"\D", "", row.get("CPF OU CNPJ DO SANCIONADO") or "")
                        if len(doc) != 14:
                            continue
                        out.setdefault(doc, []).append({"cad": base.upper(), "tipo": row.get("CATEGORIA DA SANÇÃO"), "orgao": row.get("ÓRGÃO SANCIONADOR"),
                                                        "uf": row.get("UF ÓRGÃO SANCIONADOR"), "ini": row.get("DATA INÍCIO SANÇÃO"), "fim": row.get("DATA FINAL SANÇÃO"),
                                                        "nome": row.get("NOME DO SANCIONADO")})
                    log(f"{base}: arquivo de {dia}, {len(out)} empresas até aqui"); ok = True
                    break
            except Exception as e:
                log(base, dia, e)
        if not ok:
            raise RuntimeError(base + ": não baixou")
    with open(os.path.join(PASTA, "ceis.json"), "w", encoding="utf-8") as f:
        json.dump({"baixado": HOJE.isoformat(), "empresas": out}, f, ensure_ascii=False, separators=(",", ":"))


def votos2024():
    """Votos de cada candidato a vereador de Cuiabá em 2024 (TSE, resultado por zona). Baixa uma vez só."""
    arq = os.path.join(PASTA, "votos2024.json")
    if os.path.exists(arq):
        return
    base = "https://cdn.tse.jus.br/estatistica/sead/odsele/votacao_candidato_munzona/"
    for nome in ("votacao_candidato_munzona_2024_MT.zip", "votacao_candidato_munzona_2024.zip"):
        tmp = os.path.join(PASTA, "_tse.zip")
        r = S.get(base + nome, timeout=900, stream=True)
        if r.status_code != 200:
            log("tse", nome, r.status_code); continue
        with open(tmp, "wb") as f:
            for b in r.iter_content(1 << 20):
                f.write(b)
        z = zipfile.ZipFile(tmp)
        membro = next((m for m in z.namelist() if m.endswith("_MT.csv")), None)
        if not membro:
            os.remove(tmp); continue
        votos = {}
        with z.open(membro) as fh:
            for row in csv.DictReader(io.TextIOWrapper(fh, encoding="latin-1"), delimiter=";"):
                if row.get("CD_MUNICIPIO") == "90670" and row.get("DS_CARGO", "").upper() == "VEREADOR" and row.get("NR_TURNO") == "1":
                    k = row["SQ_CANDIDATO"]
                    votos.setdefault(k, [row.get("NM_URNA_CANDIDATO"), 0])
                    votos[k][1] += int(row.get("QT_VOTOS_NOMINAIS") or row.get("QT_VOTOS_NOMINAIS_VALIDOS") or 0)
        os.remove(tmp)
        if votos:
            json.dump(votos, open(arq, "w", encoding="utf-8"), ensure_ascii=False)
            log(f"tse: votos de {len(votos)} candidatos a vereador em Cuiabá")
            return
    raise RuntimeError("tse: não achei o arquivo de votos")


if __name__ == "__main__":
    erros = 0
    for nome, f in [("empenhos atual", lambda: empenhos(HOJE.year)), ("empenhos anterior", lambda: empenhos(HOJE.year - 1)),
                    ("emendas parlamentares", emendas_parl), ("siconfi", siconfi), ("cnpj", cnpjs), ("ceis", ceis), ("votos 2024", votos2024)]:
        try:
            f()
        except Exception as e:
            erros += 1
            log("ERRO em", nome, "-", e, "(fica o arquivo anterior)")
    log("fim; erros:", erros)
