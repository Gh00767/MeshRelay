"""Rig e animação: ida e volta sem Studio (usa um rig exportado por um Studio real, em tests/dados).
   blender -b --factory-startup --python tests/testar_animacao.py"""
import json, os, sys, bpy
import tempfile, os as _o; _o.environ["MESHRELAY_MEMORIA"] = _o.path.join(tempfile.mkdtemp(), "memoria.json")
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(AQUI, "..", "blender-addon")]
from meshrelay import animacao as AN
falhas = 0
def ok(n, c, x=""):
    global falhas; falhas += not c; print(("PASSOU " if c else "FALHOU ") + n, "" if c else x)
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
for tipo in ("R6", "R15"):
    caminho = os.path.join(AQUI, "dados", f"rig_{tipo}.json")
    if not os.path.exists(caminho): continue
    d = json.load(open(caminho, encoding="utf-8"))
    for fps in (24, 30):
        bpy.context.scene.render.fps = fps
        r = AN.criar_rig(d, 1.0); arm = bpy.data.objects[r["rig"]]
        v = AN.amostrar(arm, d["animacoes"][0]["nome"])
        orig = d["animacoes"][0]["chaves"]
        ok(f"{tipo} {fps}fps duração", abs(v["chaves"][-1]["t"] - orig[-1]["t"]) < 1e-3, v["chaves"][-1]["t"])
        erro = max(abs(a - b) for k in (0, -1) for osso, c in orig[k]["poses"].items() for a, b in zip(c, v["chaves"][k]["poses"][osso]))
        ok(f"{tipo} {fps}fps poses iguais ({len(arm.data.bones)} ossos)", erro < 1e-3, erro)
    bpy.context.view_layer.update()
    j = d["juntas"][0]; m = arm.pose.bones[j["nome"]].bone.matrix_local
    ok(f"{tipo} osso no quadro da junta", max(abs(a - b) for a, b in zip(AN.para_roblox(m, 1.0), j["quadro"])) < 1e-3, AN.para_roblox(m, 1.0))
    bpy.context.scene.frame_set(1); bpy.context.view_layer.update()
    pior = 0
    for p in d["partes"]:
        o = next((x for x in arm.children if x.name.split(".")[0] == p["nome"] and tipo in str(x.users_collection[0].name)), None)
        if o: pior = max(pior, (o.matrix_world.translation - AN.para_blender(p["cf"], 1.0).translation).length)
    ok(f"{tipo} peças no lugar no descanso", pior < 1e-3, pior)
print("FALHAS:", falhas)
