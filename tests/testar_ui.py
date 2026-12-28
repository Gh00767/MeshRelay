"""Desenha todos os painéis com um layout de mentira e roda materials/bake/pending.
   blender -b --factory-startup --python tests/testar_ui.py"""
import os, sys, bpy
import tempfile; os_ = __import__("os"); os_.environ["MESHRELAY_MEMORIA"] = os_.path.join(tempfile.mkdtemp(), "memoria.json")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blender-addon"))
import meshrelay as M
from meshrelay import operacoes, servidor
falhas = 0
def ok(n, c, x=""):
    global falhas; falhas += not c; print(("PASSOU " if c else "FALHOU ") + n, "" if c else x)
ops = set(); usados = []
class Falso:
    enabled = True; scale_y = 1
    def __getattr__(self, n):
        def f(*a, **k):
            if n == "operator": usados.append(a[0])
            if n == "operator_menu_enum": usados.append(a[0])
            if n == "prop": getattr(a[0], a[1])
            return Falso()
        return f
M.register()
try:
    M.texto(Falso(), "um texto")
    bpy.context.view_layer.objects.active = bpy.data.objects["Cube"]; bpy.data.objects["Cube"].select_set(True)
    for k in M.classes:
        if issubclass(k, bpy.types.Panel):
            class P: layout = Falso()
            P.largura = staticmethod(lambda c: 36)
            try: k.draw(P(), bpy.context); ok("desenha " + k.bl_label, True)
            except Exception as e: ok("desenha " + k.bl_label, False, repr(e))
    for nome in set(usados):
        mod, f = nome.split("."); ok("operador existe " + nome, getattr(getattr(bpy.ops, mod), f).get_rna_type() is not None)
    def rodar(cmd, **a):
        o = servidor.nova(cmd, a)
        try: operacoes.executar(o)
        except ValueError as e: return str(e)
        return o["resultado"]
    r = rodar("materials"); ok("materials", r and r[0]["nome"] == "Material" and r[0]["mapas"] == [], r)
    r = rodar("bake", objects=["Cube"], size=256); ok("bake", isinstance(r, dict) and r["criados"], r)
    ok("bake recusa tamanho", "256" in str(rodar("bake", objects=["Cube"], size=9000)))
    ok("bake recusa objeto", "objetos" in str(rodar("bake", objects=["x"])))
    r = rodar("pending"); ok("pending", r["modo"] == "manual" and r["pendentes"] == [], r)
finally: M.unregister()
print("FALHAS:", falhas)
