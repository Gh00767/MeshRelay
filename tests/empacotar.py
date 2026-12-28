"""Gera content/<pasta>/: fontes do plugin + lotes de teste (saida/*.json) como StringValues. Uso: python empacotar.py <pasta content do Studio>/bb_teste"""
import json, os, sys, glob
from xml.sax.saxutils import escape
A = os.path.dirname(os.path.abspath(__file__)); D = sys.argv[1]; sys.path.insert(0, os.path.join(A, "..")); import gerar
os.makedirs(D, exist_ok=True); BL = 900_000
def sv(n, v): return f'<Item class="StringValue"><Properties><string name="Name">{n}</string><string name="Value">{escape(v)}</string></Properties></Item>'
def pasta(n, d): return f'<Item class="Folder"><Properties><string name="Name">{n}</string></Properties>{d}</Item>'
O = sys.argv[2] if len(sys.argv) > 2 else os.path.join(A, "saida")
open(os.path.join(D, "plugin.rbxmx"), "w", encoding="utf-8", newline="\n").write(gerar.rbxmx())
vistos, x = set(), ""
for f in sorted(glob.glob(os.path.join(O, "*.json"))):
    j = json.load(open(f)); x += sv(os.path.basename(f)[:-5], json.dumps(j["corpo"]))
    for h, t in j["dados"].items():
        if h in vistos: continue
        vistos.add(h)
        x += pasta(h, "".join(sv(str(i // BL + 1), t[i:i + BL]) for i in range(0, len(t), BL)))
open(os.path.join(D, "dados.rbxmx"), "w", encoding="utf-8", newline="\n").write('<roblox version="4">' + pasta("Dados", x) + "</roblox>")
print(len(vistos), "blocos")
