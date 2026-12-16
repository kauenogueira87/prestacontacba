"""Monta os dados da seção Prefeitura do site, a partir da coleta de robo/prefeitura.py.

gerar.py chama montar(ESTADO/prefeitura, SAIDA) e põe o resumo devolvido no índice da página (IX.pref).
Arquivos em SAIDA/pref/: orgao-ANO-COD.json, credores-ANO.json, busca-ANO.json, alertas.json.
"""
import datetime as dt, gzip, json, os, re
from collections import Counter, defaultdict

LIMITE_DISPENSA = 62725.59     # compras e serviços: limite de dispensa por valor da Lei 14.133/2021 em 2025
MES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def publico(nome, nat=""):
    return bool(re.search(r"FUNDO|PREFEITURA|MUNIC[IÍ]PIO|SECRETARIA|ESTADO DE|MINIST[EÉ]RIO|INSTITUTO NACIONAL|CAIXA ECON|BANCO DO BRASIL|"
                          r"RECEITA FEDERAL|TRIBUNAL|C[AÂ]MARA MUNICIPAL|CUIABA-PREV|PREVID|UNI[AÃ]O FEDERAL|TESOURO|INSS|CONSELHO|"
                          r"CONCESSION|ENERGISA|[AÁ]GUAS CUIAB", nome or "", re.I)
                or re.search(r"^(Órg|Org|Autarquia|Funda[cç][aã]o P[uú]blica|Munic|Fundo P|Empresa P[uú]blica|Estado|Sociedade de Economia Mista|Cons[oó]rcio P[uú]blico)", nat or "", re.I))


def sem_licitacao(modal, hist):
    """O portal marca quase tudo como "SEM LICITAÇÃO" (o campo vem preenchido por padrão), então esse rótulo sozinho não serve.
    Conta só quando a modalidade é dispensa, inexigibilidade ou compra direta, ou quando a descrição do empenho cita isso."""
    return bool(re.search(r"DISPENSA|INEXIG|COMPRA DIRETA|EMERG", modal or "", re.I)
                or re.search(r"DISPENSA|INEXIGIB|EMERG[EÊ]NCI|CONTRATA[CÇ][AÃ]O DIRETA|COMPRA DIRETA", hist or "", re.I))


def doc_mostra(d):
    d = re.sub(r"\D", "", d or "")
    if len(d) == 14:
        return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
    if len(d) == 11:
        return f"***.{d[3:6]}.{d[6:9]}-**"     # CPF mascarado, como no portal
    return ""


def brl(n):
    s = f"{n:,.2f}"
    return "R$ " + s.replace(",", "#").replace(".", ",").replace("#", ".")


def num(x):
    try:
        return float(x or 0)
    except Exception:
        return 0.0


def ler_empenhos(pasta, ano):
    a = os.path.join(pasta, f"empenhos_{ano}.json.gz")
    if not os.path.exists(a):
        return None
    d = json.load(gzip.open(a, "rt", encoding="utf-8"))
    c = d["campos"]
    return [dict(zip(c, l)) for l in d["linhas"]], d.get("baixado"), d.get("resumo")


def v(tab, conta, coluna):
    x = (tab or {}).get(conta) or {}
    return x.get(coluna)


def fiscal(sic):
    """Impostômetro, placar fiscal e empréstimos, pelos relatórios do Tesouro (Siconfi)."""
    out = {}
    anos = sorted({int(k.split("_")[1]) for k in sic if re.match(r"(rreo|rgf)_\d{4}$", k)}, reverse=True)
    if not anos:
        return None
    r = sic.get(f"rreo_{anos[0]}") or sic.get(f"rreo_{anos[-1]}")
    ano_r = anos[0] if f"rreo_{anos[0]}" in sic else anos[-1]
    a3, a1, per = r["anexo03"], r["anexo01"], r["periodo"]
    mes_fim = per * 2   # último mês do bimestre
    meses = []
    for k in range(11, -1, -1):
        m = (mes_fim - 1 - k) % 12
        a = ano_r if mes_fim - k > 0 else ano_r - 1
        meses.append(f"{MES[m]}/{str(a)[2:]}")
    cols = [f"<MR-{k}>" if k else "<MR>" for k in range(11, -1, -1)]
    trib = {"IPTU": "IPTULiquidoExcetoTransferenciasEFUNDEB", "ISS": "ISSLiquidoExcetoTransferenciasEFUNDEB",
            "ITBI": "ITBILiquidoExcetoTransferenciasEFUNDEB", "Outros impostos e taxas": "OutrasReceitasTributarias"}
    mensal = [sum(num(v(a3, c, col)) for c in trib.values()) for col in cols]
    no_ano = sum(x for x, mm in zip(mensal, meses) if mm.endswith(str(ano_r)[2:]))
    out["imp"] = {"ano": ano_r, "bimestre": per, "ate": meses[-1], "meses": meses, "mensal": [round(x, 2) for x in mensal],
                  "no_ano": round(no_ano, 2), "por_dia": round(sum(mensal) / 365, 2),
                  "doze": {k: num(v(a3, c, "TOTAL (ÚLTIMOS 12 MESES)")) for k, c in trib.items()},
                  "transf": {"FPM (União)": num(v(a3, "RREO3CotaParteDoFPM", "TOTAL (ÚLTIMOS 12 MESES)")),
                             "ICMS (Estado)": num(v(a3, "RREO3CotaParteDoICMS", "TOTAL (ÚLTIMOS 12 MESES)")),
                             "IPVA (Estado)": num(v(a3, "RREO3CotaParteDoIPVA", "TOTAL (ÚLTIMOS 12 MESES)"))},
                  "correntes12": num(v(a3, "ReceitasCorrentesLiquidasExcetoTransferenciasEFUNDEB", "TOTAL (ÚLTIMOS 12 MESES)")),
                  "rcl": num(v(a3, "RREO3ReceitaCorrenteLiquida", "TOTAL (ÚLTIMOS 12 MESES)")), "pop": r.get("populacao")}
    rec_prev = num(v(a1, "TotalReceitas", "PREVISÃO ATUALIZADA (a)")) or num(v(a1, "ReceitasExcetoIntraOrcamentarias", "PREVISÃO ATUALIZADA (a)"))
    rec_ate = num(v(a1, "TotalReceitas", "Até o Bimestre (c)")) or num(v(a1, "ReceitasExcetoIntraOrcamentarias", "Até o Bimestre (c)"))
    rc = num(v(a1, "ReceitasCorrentes", "Até o Bimestre (c)")) + num(v(a1, "ReceitasCorrentesIntra", "Até o Bimestre (c)"))
    dc = num(v(a1, "DespesasCorrentes", "DESPESAS LIQUIDADAS ATÉ O BIMESTRE (h)")) + num(v(a1, "DespesasCorrentesIntra", "DESPESAS LIQUIDADAS ATÉ O BIMESTRE (h)"))
    out["placar"] = {"ano": ano_r, "bimestre": per, "rec_prev": rec_prev, "rec_ate": rec_ate, "rc": rc, "dc": dc,
                     "op_credito_ate": num(v(a1, "ReceitasDeOperacoesDeCredito", "Até o Bimestre (c)")),
                     "op_credito_prev": num(v(a1, "ReceitasDeOperacoesDeCredito", "PREVISÃO ATUALIZADA (a)"))}
    g = sic.get(f"rgf_{anos[0]}") or sic.get(f"rgf_{anos[-1]}")
    if g:
        g1, g2, g4, q = g["anexo01"], g["anexo02"], g["anexo04"], g["periodo"]
        col2 = f"Até o {q}º Quadrimestre"
        out["placar"].update({
            "rgf_q": q, "rgf_ano": anos[0] if f"rgf_{anos[0]}" in sic else anos[-1],
            "pessoal_pct": num(v(g1, "DespesaComPessoalTotal", "% sobre a RCL Ajustada")),
            "pessoal": num(v(g1, "DespesaComPessoalTotal", "Valor")),
            "rcl_ajust": num(v(g1, "ReceitaCorrenteLiquidaAjustada", "Valor")),
            "lim_max": num(v(g1, "LimiteMaximoDespesaComPessoalTotal", "% sobre a RCL Ajustada")) or 54,
            "lim_prud": num(v(g1, "LimitePrudencialDespesaComPessoalTotal", "% sobre a RCL Ajustada")) or 51.3,
            "lim_alerta": num(v(g1, "LimiteDeAlertaDespesaComPessoalTotal", "% sobre a RCL Ajustada")) or 48.6,
            "dc": num(v(g2, "DividaConsolidada", col2)), "dcl": num(v(g2, "DividaConsolidadaLiquida", col2)),
            "dcl_pct": num(v(g2, "PercentualDaDCLSobreARCL", col2)), "precatorios": num(v(g2, "PrecatoriosPosterioresA05052000VencidosENaoPagos", col2)),
            "emprestimos": num(v(g2, "RGF2Emprestimos", col2)), "financiamentos": num(v(g2, "RGF2Financiamentos", col2)),
            "parcelamentos": num(v(g2, "RGF2ParcelamentoERenegociacaoDeDividas", col2)),
            "opc_ano": num(v(g4, "RGF4OperacoesDeCreditoTotal", "Até o Quadrimestre de Referência (a)")),
            "opc_pct": num(v(g4, "TotalConsideradoParaFinsDaApuracaoDoCumprimentoDoLimiteOperacoesDeCredito", "% SOBRE A RCL AJUSTADA")),
            "opc_lim": num(v(g4, "LimiteGeralDefinidoPorResolucaoDoSenadoFederalParaAsOperacoesDeCreditoInternasEExternas", "% SOBRE A RCL AJUSTADA")) or 16})
    out["baixado"] = sic.get("baixado")
    return out


def montar(pasta, saida):
    if not os.path.isdir(pasta):
        print("prefeitura: sem coleta ainda")
        return None
    os.makedirs(os.path.join(saida, "pref"), exist_ok=True)
    hoje = dt.date.today()
    cad = {}
    if os.path.exists(os.path.join(pasta, "cnpj.json")):
        cad = json.load(open(os.path.join(pasta, "cnpj.json"), encoding="utf-8"))
    pun = {}
    if os.path.exists(os.path.join(pasta, "ceis.json")):
        pun = json.load(open(os.path.join(pasta, "ceis.json"), encoding="utf-8")).get("empresas", {})
    resumo = {"anos": [], "tot": {}, "orgaos": {}, "top": {}, "mensal": {}}
    sinais = []
    for ano in (hoje.year, hoje.year - 1):
        r = ler_empenhos(pasta, ano)
        if not r:
            continue
        E, baixado, res_portal = r
        resumo["anos"].append(ano)
        resumo.setdefault("baixado", {})[ano] = baixado
        tot = [0.0, 0.0, 0.0]
        org = defaultdict(lambda: {"nome": "", "e": 0.0, "l": 0.0, "p": 0.0, "n": 0, "cred": defaultdict(lambda: [0.0, 0.0, 0]), "elem": defaultdict(float), "mes": [0.0] * 12})
        cred = defaultdict(lambda: {"nome": "", "e": 0.0, "l": 0.0, "p": 0.0, "n": 0, "org": Counter(), "sl": 0.0, "ind": 0.0, "emerg": set(), "meses": set(), "prim": "9999"})
        mensal = [0.0] * 12
        nomes, cidx, busca = [], {}, []
        for x in E:
            e, l, p = num(x["valor"]), num(x["valor_liquidado"]), num(x["valor_pago"])
            tot[0] += e; tot[1] += l; tot[2] += p
            oc = x["orgao_codigo"] or "?"
            o = org[oc]; o["nome"] = (x["orgao_nome"] or "").strip(); o["e"] += e; o["l"] += l; o["p"] += p; o["n"] += 1
            doc = re.sub(r"\D", "", x["credor_cpf_cnpj"] or "") or (x["credor_nome"] or "?")
            o["cred"][doc][0] += e; o["cred"][doc][1] += p; o["cred"][doc][2] += 1
            o["elem"][(x["conta_despesa_nome"] or "").strip().capitalize()] += e
            data = (x["data"] or "")[:10]
            m = int(data[5:7]) - 1 if len(data) >= 7 else 0
            o["mes"][m] += p; mensal[m] += p
            c = cred[doc]; c["nome"] = (x["credor_nome"] or "").strip(); c["e"] += e; c["l"] += l; c["p"] += p; c["n"] += 1; c["org"][oc] += e
            c["prim"] = min(c["prim"], data or "9999"); c["meses"].add(m)
            hist = x["historico"] or ""
            if sem_licitacao(x["processo_compra_modal"], hist):
                c["sl"] += e
            if re.search(r"INDENIZAT", hist, re.I):
                c["ind"] += e
            if re.search(r"EMERG[EÊ]NC", hist, re.I) or re.search(r"EMERG", x["processo_compra_modal"] or "", re.I):
                c["emerg"].add(m)
            if doc not in cidx:
                cidx[doc] = len(nomes); nomes.append(doc)
            busca.append([cidx[doc], oc, data[5:7] + data[8:10], round(e, 2), round(p, 2), re.sub(r"\s+", " ", hist)[:170], x["numero"],
                          1 if sem_licitacao(x["processo_compra_modal"], hist) else 0])
        resumo["tot"][ano] = [round(t, 2) for t in tot] + [len(E), len(cred)]
        resumo["mensal"][ano] = [round(x, 2) for x in mensal]
        resumo["orgaos"][ano] = sorted([[k, o["nome"], round(o["e"], 2), round(o["l"], 2), round(o["p"], 2), o["n"]] for k, o in org.items()], key=lambda r: -r[4])
        for k, o in org.items():
            top = sorted(o["cred"].items(), key=lambda kv: -kv[1][0])[:40]
            json.dump({"nome": o["nome"], "e": o["e"], "l": o["l"], "p": o["p"], "n": o["n"], "mes": o["mes"],
                       "cred": [[cred[d]["nome"], doc_mostra(d), round(a[0], 2), round(a[1], 2), a[2]] for d, a in top],
                       "elem": sorted([[n, round(val, 2)] for n, val in o["elem"].items()], key=lambda r: -r[1])[:15]},
                      open(os.path.join(saida, "pref", f"orgao-{ano}-{k}.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        lista = sorted(cred.items(), key=lambda kv: -kv[1]["e"])
        resumo["top"][ano] = [[c["nome"], doc_mostra(d), round(c["e"], 2), round(c["p"], 2), c["n"], c["org"].most_common(1)[0][0] if c["org"] else ""] for d, c in lista[:15]]
        json.dump([[c["nome"], doc_mostra(d), round(c["e"], 2), round(c["p"], 2), c["n"], c["org"].most_common(1)[0][0] if c["org"] else ""] for d, c in lista],
                  open(os.path.join(saida, "pref", f"credores-{ano}.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        json.dump({"cred": [[cred[d]["nome"], doc_mostra(d)] for d in nomes], "orgaos": {k: o["nome"] for k, o in org.items()}, "e": busca},
                  open(os.path.join(saida, "pref", f"busca-{ano}.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

        # ---------- sinais de alerta (só no ano atual e no anterior; nunca acusação) ----------
        def sinal(tipo, grupo, d, valor, txt, orgao=""):
            c = cred[d]
            sinais.append({"t": tipo, "g": grupo, "ano": ano, "nome": c["nome"], "doc": doc_mostra(d), "v": round(valor, 2), "txt": txt,
                           "org": org[orgao]["nome"] if orgao in org else (org[c["org"].most_common(1)[0][0]]["nome"] if c["org"] else "")})
        # fracionamento: muitas compras pequenas sem licitação, mesmo órgão, mesma empresa, mesmo tipo de despesa
        grupos = defaultdict(list)
        for x in E:
            doc = re.sub(r"\D", "", x["credor_cpf_cnpj"] or "")
            e = num(x["valor"])
            if len(doc) == 14 and 0 < e < LIMITE_DISPENSA and sem_licitacao(x["processo_compra_modal"], x["historico"]) and not publico(x["credor_nome"]) \
                    and not re.search(r"INDENIZAT|DI[AÁ]RIA|ADIANTAMENTO|ALUGUEL|LOCA[CÇ][AÃ]O DE IM", x["historico"] or "", re.I):
                grupos[(x["orgao_codigo"], doc, x["conta_despesa_codigo"])].append(e)
        for (oc, d, _), vals in grupos.items():
            if len(vals) >= 4 and sum(vals) > 2 * LIMITE_DISPENSA:
                sinal("frac", "compra", d, sum(vals), f"{len(vals)} compras diretas abaixo de R$ 62,7 mil, do mesmo tipo de despesa, que somam {brl(sum(vals))}", oc)
        for d, c in cred.items():
            if len(d) != 14:
                continue
            k = cad.get(d) or {}
            if publico(c["nome"], k.get("natureza")):
                continue
            if c["sl"] >= 3_000_000:
                sinal("semlic", "compra", d, c["sl"], "empenhos no ano que citam dispensa, inexigibilidade, emergência ou compra direta")
            if c["ind"] >= 1_000_000:
                sinal("indeniz", "compra", d, c["ind"], "empenhos de processo indenizatório: serviço prestado e pago depois, sem contrato em vigor no período")
            if len(c["emerg"]) >= 3:
                sinal("emerg", "compra", d, c["e"], f"empenhos que citam emergência em {len(c['emerg'])} meses diferentes do ano")
            if k and not k.get("nao_encontrado"):
                cap = num(k.get("capital"))
                if c["e"] >= 1_000_000 and 0 < cap <= 100_000 and cap < 0.01 * c["e"]:
                    sinal("capital", "empresa", d, c["e"], f"capital social declarado na Receita de {brl(cap)} para {brl(c['e'])} empenhados no ano")
                if k.get("situacao") and k["situacao"].upper() != "ATIVA" and c["e"] > 0:
                    sinal("irregular", "empresa", d, c["e"], f"situação na Receita: {k['situacao']}")
                ab = k.get("abertura") or ""
                if ab and c["prim"] != "9999":
                    try:
                        dias = (dt.date.fromisoformat(c["prim"]) - dt.date.fromisoformat(ab[:10])).days
                        if 0 <= dias < 365 and c["e"] >= 200_000:
                            sinal("nova", "empresa", d, c["e"], f"aberta em {ab[8:10]}/{ab[5:7]}/{ab[:4]}, {dias} dias antes do primeiro empenho do ano")
                    except Exception:
                        pass
            for s in pun.get(d, []):
                # inidoneidade vale para todo o poder público; proibição judicial (improbidade) também; suspensão e
                # impedimento dados por outro órgão valem só para quem puniu (ou para o ente dele), por isso contam como histórico
                tp, og = s.get("tipo") or "", s.get("orgao") or ""
                proib = re.search(r"INIDONE|IMPROBIDADE|PROIBI[CÇ][AÃ]O DE CONTRATAR COM O PODER P", tp, re.I) or re.search(r"CUIAB", og, re.I)
                vig = not s.get("fim") or s["fim"][-4:] >= str(hoje.year)
                sinal("proibida" if proib and vig else "punida", "punicao", d, c["e"],
                      f"{s.get('cad')}: {s.get('tipo')}, por {s.get('orgao')}{' (' + s['uf'] + ')' if s.get('uf') else ''}, de {s.get('ini') or '?'} a {s.get('fim') or 'sem data final'}")
        # fornecedor que concentra os pagamentos de um órgão
        for oc, o in org.items():
            if o["p"] < 10_000_000:
                continue
            for d, a in o["cred"].items():
                k = cad.get(d) or {}
                if len(d) == 14 and a[1] >= 0.4 * o["p"] and not publico(cred[d]["nome"], k.get("natureza")):
                    sinal("concentra", "empresa", d, a[1], f"recebeu {100 * a[1] / o['p']:.0f}% de tudo o que o órgão pagou no ano", oc)
        # sócio em comum e mesmo endereço (mesmo ramo, as duas receberam bastante)
        soc, end = defaultdict(set), defaultdict(set)
        for d, c in cred.items():
            k = cad.get(d) or {}
            if c["e"] < 500_000 or not k or k.get("nao_encontrado") or publico(c["nome"], k.get("natureza")):
                continue
            ramo = str(k.get("cnae") or "")[:2]
            for s in k.get("socios") or []:
                soc[(s, ramo)].add(d)
            if k.get("end"):
                end[(k["end"].upper(), ramo)].add(d)
        for (s, ramo), ds in soc.items():
            if len(ds) >= 2:
                outros = lambda d: ", ".join(cred[x]["nome"] for x in ds if x != d)
                for d in ds:
                    sinal("socio", "empresa", d, cred[d]["e"], f"tem sócio em comum ({s.title()}) com outro fornecedor do mesmo ramo: {outros(d)}")
        for (e_, ramo), ds in end.items():
            if len(ds) >= 2:
                for d in ds:
                    sinal("endereco", "empresa", d, cred[d]["e"], "mesmo endereço na Receita que outro fornecedor do mesmo ramo: " + ", ".join(cred[x]["nome"] for x in ds if x != d))
    if not resumo["anos"]:
        return None
    junto = {}
    for x in sinais:   # um sinal por empresa, tipo e ano; os motivos se juntam
        k = (x["t"], x["ano"], x["doc"], x["org"] if x["t"] in ("frac", "concentra") else "")
        if k in junto:
            if x["txt"] not in junto[k]["txt"] and junto[k]["txt"].count(";") < 2:
                junto[k]["txt"] += "; " + x["txt"]
        else:
            junto[k] = x
    sinais = list(junto.values())
    json.dump(sorted(sinais, key=lambda s: -s["v"]), open(os.path.join(saida, "pref", "alertas.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    resumo["sinais"] = dict(Counter(s["t"] for s in sinais))
    resumo["nsinais"] = len(sinais)
    resumo["cnpj"] = len(cad)
    resumo["ceis"] = bool(pun)
    if os.path.exists(os.path.join(pasta, "siconfi.json")):
        try:
            resumo["fiscal"] = fiscal(json.load(open(os.path.join(pasta, "siconfi.json"), encoding="utf-8")))
        except Exception as e:
            print("prefeitura: erro no Siconfi", e)
    print(f"prefeitura: anos {resumo['anos']}, {resumo['nsinais']} sinais, {len(cad)} empresas no cadastro")
    return resumo
