"""Lê (OCR) as páginas das atas que o computador mandou e guarda só o texto.

Uso: python robo/ler_atas.py estado_bom estado_novo

- Junta o texto já lido antes (estado_bom/atas_texto) com o das atas novas (estado_novo/atas_inteiras).
- Grava estado_novo/atas_texto/<sessão>.txt.gz e estado_novo/atas_texto/indice.json.
- Apaga as imagens (estado_novo/atas_inteiras) no fim.
"""
import gzip, json, os, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

bom, novo = sys.argv[1], sys.argv[2]
dest = os.path.join(novo, "atas_texto")
if not os.path.isdir(dest) and os.path.isdir(os.path.join(bom, "atas_texto")):
    shutil.copytree(os.path.join(bom, "atas_texto"), dest)
os.makedirs(dest, exist_ok=True)
ind_arq = os.path.join(dest, "indice.json")
indice = json.load(open(ind_arq, encoding="utf-8")) if os.path.exists(ind_arq) else {}
pasta = os.path.join(novo, "atas_inteiras")
meta, mj = {}, {}
if os.path.exists(os.path.join(pasta, "meta.json")):
    mj = json.load(open(os.path.join(pasta, "meta.json"), encoding="utf-8"))
    meta, faltam = mj.get("meta", {}), mj.get("faltam")
    print(f"atas inteiras: {len(meta)} novas nesta coleta; ainda faltam {faltam} no computador")


def ocr(arq):
    r = subprocess.run(["tesseract", arq, "stdout", "-l", "por", "--psm", "4"], capture_output=True, text=True, timeout=300)
    return r.stdout


t0 = time.time()
LIMITE = 25 * 60     # o resto fica para a próxima coleta: o computador manda de novo o que não entrou no índice
for sid, m in meta.items():
    if time.time() - t0 > LIMITE:
        print("tempo esgotado: as atas que faltaram voltam na próxima coleta")
        break
    pags = sorted(f for f in os.listdir(pasta) if f.startswith(f"{sid}-") and f.endswith(".jpg"))
    if not pags:
        continue
    with ThreadPoolExecutor(2) as ex:
        textos = list(ex.map(ocr, [os.path.join(pasta, p) for p in pags]))
    txt = "\n\n".join(f"[[página {i}]]\n{t}" for i, t in enumerate(textos, 1))
    with gzip.open(os.path.join(dest, f"{sid}.txt.gz"), "wt", encoding="utf-8") as f:
        f.write(txt)
    indice[str(sid)] = {**m, "paginas": len(pags), "lida": time.strftime("%Y-%m-%d")}
    print(f"ata {sid} ({m.get('data')}, {m.get('tipo')}): {len(pags)} páginas, {len(txt)} letras")
with open(ind_arq, "w", encoding="utf-8") as f:
    json.dump(indice, f, ensure_ascii=False)
if meta or os.path.exists(os.path.join(pasta, "meta.json")):
    with open(os.path.join(dest, "situacao.json"), "w", encoding="utf-8") as f:
        json.dump({"total": mj.get("total"), "faltam": mj.get("faltam"), "em": time.strftime("%Y-%m-%d")}, f)
shutil.rmtree(pasta, ignore_errors=True)
print(f"atas com texto: {len(indice)} ({round(time.time()-t0)} s)")
