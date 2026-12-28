"""Gera dist/: MeshRelay.rbxmx (Studio) e meshrelay.zip (Blender)."""
import os, re, zipfile
from xml.sax.saxutils import escape
A = os.path.dirname(os.path.abspath(__file__)); S = os.path.join(A, "dist")
VERSAO = re.search(r'VERSAO = "([^"]+)"', open(os.path.join(A, "blender-addon", "meshrelay", "servidor.py"), encoding="utf-8").read()).group(1)   # fonte única
def ler(n): return escape(re.sub(r'VERSAO = "[^"]+"', f'VERSAO = "{VERSAO}"', open(os.path.join(A, "roblox-plugin", "src", n), encoding="utf-8").read()))
def s(cl, nome, arq, ref): return f'<Item class="{cl}" referent="{ref}"><Properties><string name="Name">{nome}</string><ProtectedString name="Source">{ler(arq)}</ProtectedString></Properties></Item>'
def rbxmx(): return '<roblox version="4"><Item class="Folder" referent="0"><Properties><string name="Name">MeshRelay</string></Properties>' + s("Script", "Main", "Main.server.luau", 1) + s("ModuleScript", "Nucleo", "Nucleo.luau", 2) + s("ModuleScript", "Exportar", "Exportar.luau", 3) + s("ModuleScript", "Interface", "Interface.luau", 4) + s("ModuleScript", "Animacoes", "Animacoes.luau", 5) + "</Item></roblox>"
if __name__ == "__main__":
    os.makedirs(S, exist_ok=True)
    open(os.path.join(S, "MeshRelay.rbxmx"), "w", encoding="utf-8", newline="\n").write(rbxmx())
    with zipfile.ZipFile(os.path.join(S, "meshrelay.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        p = os.path.join(A, "blender-addon", "meshrelay")
        for n in sorted(os.listdir(p)):
            if n.endswith(".py"): z.write(os.path.join(p, n), "meshrelay/" + n)
        z.write(os.path.join(A, "LICENSE"), "meshrelay/LICENSE")
    open(os.path.join(S, "VERSION"), "w").write(VERSAO)
    print(VERSAO, os.listdir(S))
