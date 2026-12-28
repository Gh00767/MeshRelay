"""Ponte nova: comandos de agente, Studio->Blender com um Studio simulado, cancelamento, sincronização automática.
   blender -b --factory-startup --python tests/testar_ponte.py"""
import base64, contextlib, io, json, os, sys, threading, time, urllib.request, uuid, bpy
import tempfile, os as _o; _o.environ["MESHRELAY_MEMORIA"] = _o.path.join(tempfile.mkdtemp(), "memoria.json")
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(AQUI, "..", "blender-addon"), os.path.join(AQUI, "..", "automation")]
import meshrelay as bb
import importlib.util as _iu
_s = _iu.spec_from_file_location('cli', __file__.replace('\\', '/').rsplit('/', 2)[0] + '/automation/meshrelay.py'); cli = _iu.module_from_spec(_s); _s.loader.exec_module(cli)
from meshrelay import leitura as L, operacoes as OP, servidor as S, receber as R

falhas = []
def ok(nome, cond, extra=""):
    print(("PASSOU " if cond else "FALHOU ") + nome, "" if cond else extra)
    if not cond: falhas.append(nome)

for o in list(bpy.data.objects): bpy.data.objects.remove(o)
S.PORTA = 47898; cli.URL = "http://127.0.0.1:47898"; bb.register(); S.ligar()

def req(rota, corpo=None, cru=None):
    q = urllib.request.Request(cli.URL + rota, data=cru if cru is not None else (json.dumps(corpo).encode() if corpo is not None else None), headers={"X-Blender-Bridge": "2"})
    try:
        with urllib.request.urlopen(q, timeout=5) as z: return z.status, json.loads(z.read() or b"{}")
    except urllib.error.HTTPError as z: return z.code, {}

def rodar(*args, studio=None):
    """CLI em outra thread; a principal roda a fila (como o timer do Blender faz)."""
    saida = io.StringIO(); r = []
    def ir():
        with contextlib.redirect_stdout(saida): r.append(cli.main(list(args)))
    saida.reconfigure = lambda **k: None
    t = threading.Thread(target=ir); t.start()
    while t.is_alive():
        OP.passo()
        if studio: studio()
        time.sleep(.05)
    return r[0], json.loads(saida.getvalue())

c, j = rodar("status"); ok("status sem Studio", c == 0 and j["blender"] and j["studios"] == [], j)
c, j = rodar("receive"); ok("receive sem Studio explica o motivo", c == 1 and "Nenhum Roblox Studio" in j["msg"], j)
bpy.ops.mesh.primitive_cube_add(); cubo = bpy.context.object; cubo.name = "Caixa"
c, j = rodar("list"); ok("list", c == 0 and j["resultado"]["objetos"][0]["nome"] == "Caixa", j)
c, j = rodar("send", "--objects", "Nada"); ok("send de objeto inexistente dá erro", c == 1 and "não encontrados" in j["msg"], j)

# Studio simulado: confirma o lote que chegar
SES = "sessaodeteste1"
def estado(extra=""): return req(f"/estado?sessao={SES}&jogo=Teste&agentes=1&saldo=0{extra}")[1]
def importa():
    e = estado()
    if e["id"]:
        req("/reivindicar", {"id": e["id"], "sessao": SES})
        req("/resultado", {"id": e["id"], "sessao": SES, "fim": True, "sucesso": True, "msg": "1 novos"})
c, j = rodar("send", "--objects", "Caixa", studio=importa); ok("send confirmado pelo Studio", c == 0 and j["estado"] == "ok", j)
ok("fica vinculado", [d.name for _, d, _ in OP.vinculados()] == ["Caixa"])
c, j = rodar("update", studio=importa); ok("update", c == 0, j)
ok("origem de HTTP é sempre agente", req("/comando", {"cmd": "list", "origem": "usuario"})[1]["origem"] == "agente"); OP.passo()
c, j = rodar("send", "--objects", "Caixa", "--no-wait"); OP.passo(); e = estado()
req("/resultado", {"id": e["id"], "sessao": SES, "aguardando": True, "msg": "Esperando o clique"})
ok("esperando clique não trava ninguém", S.ocupado_por() == "" and req(f"/op?id={j['id']}")[1]["estado"] == "aguardando")
c, k = rodar("cancel", j["id"]); ok("cancelar lote em espera", req(f"/op?id={j['id']}")[1]["estado"] == "cancelado" and estado()["id"] == "", k)

# Studio -> Blender
def cubo_geo(s):
    v = [(x * s, y * s, z * s) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    ns = [(-1, 0, 0), (1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1)]
    f, fn = [], []
    for i, q in enumerate(faces): f += [q[0], q[1], q[2], q[0], q[2], q[3]]; fn += [i] * 6
    return {"v": [x for p in v for x in p], "f": f, "n": [x for p in ns for x in p], "fn": fn}
CF = lambda x=0, y=0, z=0: [x, y, z, 1, 0, 0, 0, 1, 0, 0, 0, 1]
UID_M, UID_P = uuid.uuid4().hex, uuid.uuid4().hex
png = base64.b64encode(bytes([200, 30, 30, 255] * 16)).decode()
pacote = {"formato": 1, "escala": 1, "geos": ["g1"], "imagens": {"i1": {"w": 4, "h": 4}}, "avisos": [], "raizes": [
    {"uid": UID_M, "nome": "Poste", "cf": CF(10, 0, 5), "pecas": [], "filhos": [
        {"uid": UID_P, "nome": "Haste", "cf": CF(0, 4, 0), "filhos": [], "pecas": [
            {"geo": "g1", "cor": [255, 0, 0], "material": "Wood", "transp": 0, "refl": 0, "mapas": {"cor": "i1"}}]}]}]}
def studio_exporta(parcial=False):
    def f():
        e = estado()
        p = e.get("pedido")
        if not p: return
        base = f"/receber?op={p['op']}&sessao={SES}"
        for h, t in (("g1", json.dumps(cubo_geo(1))), ("i1", png), ("lote", json.dumps(pacote))):
            req(f"{base}&h={h}&i=1", cru=t.encode())
            if parcial: req("/pedido", {"op": p["op"], "sessao": SES, "fim": True, "sucesso": False, "msg": "interrompido"}); return
        req(f"{base}&h=fim&i=1", cru=b"1")
    return f
antes = len(bpy.data.objects)
c, j = rodar("receive", studio=studio_exporta(parcial=True)); ok("transferência interrompida não cria nada", c == 1 and len(bpy.data.objects) == antes, j)
c, j = rodar("receive", studio=studio_exporta()); ok("receive cria os objetos", c == 0 and "Poste" in bpy.data.objects and "Haste" in bpy.data.objects, j)
h = bpy.data.objects["Haste"]; po = bpy.data.objects["Poste"]
ok("hierarquia e posição", h.parent == po and tuple(round(q, 3) for q in h.matrix_world.translation) == (-10, 5, 4), tuple(h.matrix_world.translation))
ok("material e textura", h.data.materials[0]["roblox_material"] == "Wood" and any(n.type == "TEX_IMAGE" for n in h.data.materials[0].node_tree.nodes))
r = req(f"/op?id={j['id']}")[1]["resultado"]["marcas"]; peca = list(r[UID_P]["pecas"].values())[0]
ok("marcas voltam para o Studio", set(r) == {UID_M, UID_P} and [round(q) for q in peca["tam"]] == [2, 2, 2], r)
g, _ = OP.montar([po])
n = g["corpo"]["nos"][0]["filhos"][0]
ok("reenvio sem mudança usa a mesma malha e material", n["uid"] == UID_P and n["pecas"][0]["malha"] == peca["malha"] and n["pecas"][0]["mat"] == peca["mat"], (n["pecas"][0], peca))
antes = len(bpy.data.objects)
c, j = rodar("receive", studio=studio_exporta()); ok("receber de novo não duplica", c == 0 and len(bpy.data.objects) == antes, j)

# nada some por estar oculto
h.hide_set(True); g, _ = OP.montar([po]); ok("filho oculto fica em presentes", UID_P in g["corpo"]["presentes"] and UID_M not in [x["uid"] for x in g["corpo"]["nos"]], g["corpo"]["presentes"])
h.hide_set(False)
bpy.data.objects.remove(h); g, _ = OP.montar([po]) if po.children else (None, None)
ok("apagado de verdade é informado", UID_P in OP.apagados())

# sincronização automática
S.lote = S.VAZIO; c, j = rodar("sync", "on"); ok("sync on", c == 0 and j["resultado"]["sessao"], j)
OP.assinar()
def esperar(s=2.0):
    fim = time.time() + s
    while time.time() < fim: bpy.context.view_layer.update(); OP.passo(); time.sleep(.1)
n0 = len(S.ops); esperar(); ok("parado não envia nada", len(S.ops) == n0, len(S.ops) - n0)
cubo.location.x += 3; bpy.context.view_layer.update(); esperar()
ok("mudança envia um lote só", len(S.ops) == n0 + 1 and S.lote["corpo"]["op"]["origem"] == "auto" and S.lote["corpo"]["op"]["modo"] == "atualizar", (len(S.ops) - n0))
n1 = len(S.ops); esperar(); ok("sem eco", len(S.ops) == n1)

# assinatura confirmada, modos e pausa
def importar_tudo(s=1.6):
    fim = time.time() + s
    while time.time() < fim: bpy.context.view_layer.update(); OP.passo(); importa(); time.sleep(.1)
importar_tudo()
bpy.ops.mesh.primitive_cube_add(location=(10, 0, 0)); b = bpy.context.object; b.name = "Outro"
c, j = rodar("send", "--objects", "Outro", "--scale", "3.57", studio=importa); importar_tudo()
def nomes(): return sorted(n["nome"] for n in S.lote["corpo"]["nos"])
cubo.location.y += 1; bpy.context.view_layer.update(); esperar()            # A fica sem confirmação
b.location.y += 1; bpy.context.view_layer.update(); esperar()
ok("pendente não se perde quando outro muda", nomes() == ["Caixa", "Outro"], nomes())
esc = {n["nome"]: round(abs(n["cf"][0]), 2) for n in S.lote["corpo"]["nos"]}
ok("cada um na sua escala", esc["Outro"] == 35.7, esc)
importar_tudo(); ok("confirmado deixa de estar pendente", OP.pendentes() == [], OP.pendentes())
OP.pausar(); n2 = len(S.ops); cubo.location.z += 1; bpy.context.view_layer.update(); esperar(1.2); ok("pausado não envia", len(S.ops) == n2)
OP.pausar(False); esperar(1.2); ok("retomar envia um lote", len(S.ops) == n2 + 1, len(S.ops) - n2); importar_tudo()
OP.definir_modo("salvar"); n3 = len(S.ops); cubo.location.z += 1; bpy.context.view_layer.update(); esperar(1.2); ok("ao salvar: editar não envia", len(S.ops) == n3)
OP.ao_salvar(); esperar(1.2); ok("ao salvar: gravar envia", len(S.ops) == n3 + 1, len(S.ops) - n3); importar_tudo()
n4 = len(S.ops); OP.ao_salvar(); esperar(1.2); ok("salvar sem mudança não envia", len(S.ops) == n4)

# limites
ok("receber sem operação é recusado", req("/receber?op=x&sessao=y&h=a&i=1", cru=b"1")[0] == 403)
ok("comando desconhecido", req("/comando", {"cmd": "exec", "args": {}})[0] == 400)
q = urllib.request.Request(cli.URL + "/comando", data=b"{}", headers={"X-Blender-Bridge": "2", "Origin": "http://mal"})
try: urllib.request.urlopen(q, timeout=5); cod = 200
except urllib.error.HTTPError as z: cod = z.code
ok("página da web não comanda", cod == 403)
ok("recusa aparece no /status com o motivo", any("http://mal" in r["motivo"] for r in req("/status")[1]["recusas"]))
# destino: com dois Studios, só o escolhido recebe
S.limpar(); S.studios.clear()
def outro(ses, jogo): return req(f"/estado?sessao={ses}&jogo={jogo}&agentes=1&saldo=0&versao={S.VERSAO}")[1]
outro("aaaa", "Baseplate"); outro("bbbb", "Jogo")
try: S.escolher_destino(); ambiguo = False
except ValueError: ambiguo = True
ok("dois Studios sem destino: pede escolha", ambiguo)
S.escolher_destino("Baseplate")
i = OP.enviar([cubo])[2]; a, b_ = outro("aaaa", "Baseplate"), outro("bbbb", "Jogo")
ok("só o destino recebe o lote", a["id"] and a["dirigido"] and b_["id"] == "", (a["id"], b_["id"]))
S.studios["aaaa"]["visto"] -= 60
ok("destino sumido não desvia", outro("bbbb", "Jogo")["id"] == "")
S.studios.pop("aaaa"); n = outro("cccc", "Baseplate")
ok("Studio reaberto no mesmo lugar reassocia", n["id"] and n["dirigido"], n)
ok("versão informada", n["versao"] == S.VERSAO)
bb.unregister()
print("FALHAS:", len(falhas))
