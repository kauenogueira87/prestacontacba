"""Decide se a coleta nova pode ir para o ar.

Uso: python robo/validar.py estado_novo estado_bom  (sai com código 1 se reprovar)
Escreve o relatório em estado_novo/validacao.md e no resumo da execução do GitHub.
Regras (todas precisam passar):
 1. A coleta não registrou erros.
 2. Entre 20 e 45 vereadores, e entre 20 e 35 no grupo ATIVO.
 3. Cada vereador: propostas baixadas = total informado pela API (folga de 3, pelo que entra durante a coleta).
 4. Total de propostas não caiu mais de 2% em relação à última versão boa.
 5. Nenhum vereador com 100 ou mais propostas perdeu mais de 5%.
 6. Pelo menos 95% das propostas têm data e texto.
 7. A fatia de cada grupo (bairros, cobranças, homenagens, leis, outros) não mudou mais de 10 pontos.
"""
import json, os, sys
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from classificar import classificar

novo_dir, bom_dir = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""
ler = lambda d, n: json.load(open(os.path.join(d, n), encoding="utf-8")) if d and os.path.exists(os.path.join(d, n)) else None
P, M, R = ler(novo_dir, "propostas.json"), ler(novo_dir, "meta.json"), ler(novo_dir, "coleta.json") or {}
P0, M0 = ler(bom_dir, "propostas.json"), ler(bom_dir, "meta.json")
falhas, ok, info = [], [], []

def checa(cond, txt_ok, txt_falha):
    (ok if cond else falhas).append(txt_ok if cond else txt_falha)

if not P or not M:
    falhas.append("Arquivos da coleta não existem.")
else:
    checa(not R.get("erros"), "Coleta sem erros.", f"Coleta teve {len(R.get('erros', []))} erro(s): " + "; ".join(R.get("erros", [])[:5]))
    nv, na = len(M["V"]), sum(1 for v in M["V"] if v["g"] == "ATIVO")
    minimo = int(os.environ.get("MIN_VEREADORES", "20"))   # só para testes
    checa(minimo <= nv <= 45 and minimo <= na <= 35, f"{nv} vereadores, {na} em exercício.", f"Número de vereadores fora do normal: {nv} no total, {na} em exercício.")
    incomp = []
    for v in M["V"]:
        a = v["autor"]
        n, t = len(P["by"].get(a, [])), P["tot"].get(a)
        if t is None or abs(n - t) > 3:
            incomp.append(f"{v['nome']} ({n} de {t})")
    checa(not incomp, "Cada vereador tem todas as propostas que a API informa.", "Coleta incompleta: " + ", ".join(incomp[:10]))
    total = sum(len(r) for r in P["by"].values())
    info.append(f"Total de propostas: {total:,}".replace(",", "."))
    if P0:
        total0 = sum(len(r) for r in P0["by"].values())
        checa(total >= total0 * 0.98, f"Total não caiu (antes {total0:,}).".replace(",", "."), f"Total caiu de {total0:,} para {total:,}.".replace(",", "."))
        quedas = []
        for a, rows0 in P0["by"].items():
            n0, n = len(rows0), len(P["by"].get(a, []))
            if n0 >= 100 and n < n0 * 0.95:
                quedas.append(f"autor {a}: {n0} → {n}")
        checa(not quedas, "Nenhum vereador perdeu propostas de forma estranha.", "Queda estranha: " + ", ".join(quedas[:10]))
    rows = [r for rs in P["by"].values() for r in rs]
    boas = sum(1 for r in rows if r[4] and len(r[4]) == 10 and r[5].strip())
    checa(rows and boas >= 0.95 * len(rows), f"{boas/len(rows):.1%} das propostas com data e texto." if rows else "", "Muitas propostas sem data ou texto.")
    def fatias(PP):
        c = Counter(classificar(r[1], r[5])[0] for rs in PP["by"].values() for r in rs)
        s = sum(c.values()) or 1
        return {g: c[g] / s for g in ("bairro", "cobranca", "homenagem", "lei", "outros")}
    f = fatias(P)
    info.append("Grupos: " + ", ".join(f"{g} {x:.1%}" for g, x in f.items()))
    if P0:
        f0 = fatias(P0)
        mud = [f"{g} {f0[g]:.1%}→{f[g]:.1%}" for g in f if abs(f[g] - f0[g]) > 0.10]
        checa(not mud, "Divisão em grupos estável.", "Divisão em grupos mudou demais: " + ", ".join(mud))
for a in R.get("avisos", []):
    info.append("Aviso: " + a)

aprovado = not falhas
md = [f"## {'✅ Coleta aprovada' if aprovado else '❌ Coleta reprovada: o site continua na última versão boa'}", ""]
md += [f"- ✅ {x}" for x in ok] + [f"- ❌ {x}" for x in falhas] + [""] + [f"- {x}" for x in info]
txt = "\n".join(md)
print(txt)
if novo_dir and os.path.isdir(novo_dir):
    open(os.path.join(novo_dir, "validacao.md"), "w", encoding="utf-8").write(txt)
if os.environ.get("GITHUB_STEP_SUMMARY"):
    open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8").write(txt + "\n")
sys.exit(0 if aprovado else 1)
