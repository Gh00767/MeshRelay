"""blender --background --factory-startup --python testar_blender.py  -> confere leitura, IDs, servidor e grava saida/lote_*.json"""
import bpy, sys, os, json, urllib.request, urllib.error, math, traceback, tempfile
os.environ["MESHRELAY_MEMORIA"] = os.path.join(tempfile.mkdtemp(), "memoria.json")     # nunca tocar na memória real
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [AQUI, os.path.join(AQUI, "..", "blender-addon")]
falhas = 0
def ok(n, c, x=""):
    global falhas; falhas += not c; print(("PASSOU " if c else "FALHOU "), n, x)
def main():
    import cena, meshrelay as bb
    from meshrelay import leitura as L, servidor as S
    bb.register(); raiz = cena.criar(); os.makedirs(os.path.join(AQUI, "saida"), exist_ok=True)
    def salvar(n, lote):
        json.dump({"corpo": lote["corpo"], "dados": {k: v for k, v in lote["dados"].items() if k != "lote"}}, open(os.path.join(AQUI, "saida", n + ".json"), "w"))
    def nos(ns):
        for n in ns: yield n; yield from nos(n["filhos"])
    a, av = L.montar(colecao=raiz); print(a["resumo"], *av, sep="\n  ")
    salvar("lote_1", a)
    b, _ = L.montar(colecao=raiz); ok("dois envios iguais têm os mesmos hashes", a["corpo"] == b["corpo"])
    N = {n["nome"]: n for n in nos(a["corpo"]["nos"])}
    ok("coleção, subcoleções e pai/filho", [n["nome"] for n in a["corpo"]["nos"][0]["filhos"]][:3] == ["1 Lapide", "2 Arvore", "3 Poste"] and N["Lapide"]["filhos"][0]["nome"] == "Lapide base" and N["Poste"]["filhos"][1]["filhos"][0]["nome"] == "Lampada" and N["5 Casa"]["filhos"][0]["nome"] == "Paredes")
    ok("cópias dividem a malha", N["Barril"]["pecas"][0]["malha"] == N["Barril copia"]["pecas"][0]["malha"] and N["Barril"]["uid"] != N["Barril copia"]["uid"])
    ok("paredes (cubos) = 1 malha", len({n["pecas"][0]["malha"] for k, n in N.items() if k.startswith("Parede ")}) == 1)
    ok("tamanho e pivô da lápide", N["Lapide"]["pecas"][0]["tam"] == [2.2, 3.2, .5] and abs(N["Lapide"]["pecas"][0]["centro"][1] - 1.6) < 1e-4, N["Lapide"]["pecas"][0])
    me = a["corpo"]["materiais"]; m = lambda n, i=0: me[N[n]["pecas"][i]["mat"]]
    ok("PBR tem 4 mapas", set(m("Esfera PBR")["mapas"]) == {"cor", "normal", "rug", "metal"}); ok("vidro/neon/metal", (m("Lanterna")["material"], m("Lampada")["material"], m("Braco")["material"]) == ("Glass", "Neon", "Metal"))
    ok("cor multiplicada", "tinta" in m("Porta"))
    o = bpy.data.objects
    # mudar só cor, mover, renomear, redimensionar: nenhuma malha nova
    antes = set(a["corpo"]["malhas"]) | set(a["corpo"]["imagens"])
    o["Barril copia"].location.x += 2; o["Parede Fundo"].scale.x *= 1.3; o["Porta"].name = "Porta nova"
    bpy.data.materials["Reboco"].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.7, .2, .2, 1)
    bpy.context.view_layer.update(); c, _ = L.montar(colecao=raiz); ok("mover/redimensionar/renomear/cor lisa = 0 assets novos", (set(c["corpo"]["malhas"]) | set(c["corpo"]["imagens"])) <= antes)
    salvar("lote_2_ajustes", c)
    # geometria muda, filho novo, um apagado, um oculto, um duplicado
    for v in o["Copa 3"].data.vertices: v.co.z = v.co.z * 1.8 + .5 * v.co.x ** 2
    x = o["Copa 1"].copy(); x.name = "Copa nova"; x.data = x.data; bpy.data.collections["2 Arvore"].objects.link(x); x.matrix_world.translation.z += 5
    bpy.data.objects.remove(o["Parede Verga"]); o["Lapide base"].hide_set(True)
    bpy.context.view_layer.update(); uid = o["Copa 1"]["bb_id"]; d, _ = L.montar(colecao=raiz)
    ok("duplicata ganha outro ID e o original mantém", o["Copa 1"]["bb_id"] == uid != o["Copa nova"]["bb_id"])
    ok("oculto fica na lista de presentes", o["Lapide base"]["bb_id"] in d["corpo"]["presentes"]); salvar("lote_3_mudancas", d)
    # só textura
    i = bpy.data.images["letra_f"]; import numpy as np; p = np.empty(256*256*4, np.float32); i.pixels.foreach_get(p); p = p.reshape(256, 256, 4); p[:40, :, :3] = 0; i.pixels.foreach_set(p.ravel()); i.update()
    e, _ = L.montar(colecao=raiz); nv = (set(e["corpo"]["malhas"]) | set(e["corpo"]["imagens"])) - set(d["corpo"]["malhas"]) - set(d["corpo"]["imagens"]); ok("mudar uma textura = 1 imagem nova", len(nv) == 1 and next(iter(nv))[0] == "i"); salvar("lote_4_textura", e)
    # ID apagado (como num Ctrl+Z) volta
    uid = o["Terreno"]["bb_id"]; del o["Terreno"]["bb_id"], o["Terreno"]["bb_nome"]; L.identificar(); ok("ID sobrevive ao Ctrl+Z", o["Terreno"]["bb_id"] == uid)
    # instância de coleção, sem espessura, material procedural
    ei = bpy.data.objects.new("Arvore instanciada", None); ei.instance_type = "COLLECTION"; ei.instance_collection = bpy.data.collections["2 Arvore"]; ei.location = (3, 9, 0); bpy.context.scene.collection.objects.link(ei)
    pr = bpy.data.materials.new("Procedural"); pr.use_nodes = True; t = pr.node_tree; tx = t.nodes.new("ShaderNodeTexNoise"); t.links.new(tx.outputs["Color"], t.nodes["Principled BSDF"].inputs["Base Color"])
    bpy.ops.mesh.primitive_plane_add(size=4, location=(0, 12, 1)); pl = bpy.context.object; pl.name = "Placa"; pl.data.materials.append(pr); bpy.context.view_layer.update()
    f, av = L.montar([ei, pl]); ok("instância de coleção expandida e plano sem espessura", len(f["corpo"]["nos"]) == 2 and f["corpo"]["nos"][0]["filhos"] and f["corpo"]["nos"][1]["pecas"][0]["tam"][1] == 0, f["resumo"])
    ok("instância não cria malha nova", {h for n in nos(f["corpo"]["nos"][:1]) for h in [q["malha"] for q in n["pecas"]]} <= set(d["corpo"]["malhas"])); ok("procedural avisado", any("Procedural" in q for q in av), av)
    bpy.ops.object.select_all(action="DESELECT"); pl.select_set(True); bpy.context.view_layer.objects.active = pl; motor = bpy.context.scene.render.engine
    r = bpy.ops.meshrelay.converter(lado="256"); g, av = L.montar([pl]); mm = list(g["corpo"]["materiais"].values())[0]
    ok("bake do procedural", r == {"FINISHED"} and "cor" in mm["mapas"] and not av and bpy.context.scene.render.engine == motor and "Procedural" in bpy.data.materials, av)
    import base64; px = np.frombuffer(base64.b64decode(g["dados"][mm["mapas"]["cor"]]), np.uint8); ok("bake tem imagem de verdade", px.reshape(-1, 4)[:, :3].std() > 5, px.reshape(-1, 4)[:, :3].std()); salvar("lote_5_placa", g)
    h, _ = L.montar([o["Barril"], o["Barril copia"]], agrupar="Barris", escala=2); ok("agrupar e escala", len(h["corpo"]["nos"]) == 1 and h["corpo"]["nos"][0]["filhos"][0]["pecas"][0]["tam"][1] == 4.4)
    # servidor de verdade
    S.PORTA = 47899; bb.enviar([o["Barril"]]); U = "http://127.0.0.1:47899"
    def req(rota, corpo=None, **hd):
        q = urllib.request.Request(U + rota, data=json.dumps(corpo).encode() if corpo is not None else None, headers={"X-Blender-Bridge": "2", **hd})
        try:
            with urllib.request.urlopen(q, timeout=5) as z: return z.status, z.read().decode()
        except urllib.error.HTTPError as z: return z.code, ""
    st = json.loads(req("/estado")[1]); pega = lambda h, n: "".join(req(f"/bloco?id={st['id']}&h={h}&i={k+1}")[1] for k in range(n))
    lo = json.loads(pega("lote", st["blocos"])); im = max(lo["imagens"].items(), key=lambda q: q[1]["blocos"])
    ok("blocos remontam a imagem", pega(im[0], im[1]["blocos"]) == S.lote["dados"][im[0]], im[1])
    ok("recusas", [req("/estado", Origin="http://x")[0], req("/estado", Host="evil.com")[0], req("/estado", **{"X-Blender-Bridge": "1"})[0], req("/bloco?id=zz&h=lote&i=1")[0], req(f"/bloco?id={st['id']}&h=lote&i=99")[0], req("/outra", {})[0], req("/resultado", {"x": 1})[0]] == [403, 403, 403, 404, 404, 404, 400])
    rv = lambda s: json.loads(req("/reivindicar", {"id": st["id"], "sessao": s})[1])["ok"]
    ok("só um Studio importa", rv("A") and not rv("B") and rv("A"))
    try: bb.enviar([o["Barril"]]); ok("não troca o lote no meio", False)
    except RuntimeError: ok("não troca o lote no meio", True)
    req("/resultado", {"id": st["id"], "sessao": "A", "msg": "pronto", "feito": 1, "total": 1, "fim": True}); bb.enviar([o["Barril"]]); ok("libera depois do fim", S.lote["id"] != st["id"])
    from meshrelay import operacoes as O
    def fim(): i = S.lote["id"]; req("/reivindicar", {"id": i, "sessao": "A"}); req("/resultado", {"id": i, "sessao": "A", "msg": "pronto", "feito": 1, "total": 1, "fim": True})
    fim(); g1, g2 = o["Barril"], o["Barril copia"]; bb.enviar([g1, g2], agrupar="Grupo T")
    ok("envio agrupado fica vinculado", all(json.loads(q.get("bb_envio", "{}")).get("grupo") == "Grupo T" for q in (g1, g2)))
    fim()
    try:
        O.atualizar("usuario", so={g1["bb_id"]}); lo = json.loads(S.lote["dados"]["lote"])
        ok("atualizar 1 membro manda o grupo inteiro num só Model", len(lo["nos"]) == 1 and lo["nos"][0]["tipo"] == "grupo" and len(lo["nos"][0]["filhos"]) == 2)
    except ValueError as e: ok("atualizar acha o que foi enviado agrupado", False, e)
    fim(); bb.enviar([g1]); ok("reenvio solto tira o grupo", "grupo" not in json.loads(g1["bb_envio"])); fim()
    from meshrelay import receber as R
    g1 = o["Barril"]; cf = [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]
    volta = {"geos": {}, "raizes": [{"uid": "a" * 32, "nome": "Grupo T", "cf": cf, "pecas": [], "filhos": [{"uid": g1["bb_id"], "nome": g1.name, "cf": cf, "pecas": [], "filhos": []}]}]}
    n0 = len(bpy.data.objects); raizes, novos, _, _ = R.criar(volta, lambda h: "{}")
    ok("receber um grupo enviado daqui não cria Empty solto", len(bpy.data.objects) == n0 and not novos and raizes == [g1], [q.name for q in novos])
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(AQUI, "saida", "teste.blend")); ids = {q.name: q["bb_id"] for q in o}; bpy.ops.wm.open_mainfile(filepath=os.path.join(AQUI, "saida", "teste.blend"))
    L._sessao.clear(); L.identificar(); ok("IDs iguais depois de salvar e reabrir", ids == {q.name: q["bb_id"] for q in bpy.data.objects})
    # Live cria sozinho o que é novo e compatível
    import time
    bpy.ops.wm.read_factory_settings(use_empty=True); S.limpar(); [d.clear() for d in (O._sujos, O._assinatura, O._enviadas, O._pendentes, O._vazios)]
    cena = bpy.context.scene
    def novo_obj(n, data):
        x = bpy.data.objects.new(n, data); cena.collection.objects.link(x); return x
    def cubo(n):
        me = bpy.data.meshes.new(n); me.from_pydata([(0,0,0),(1,0,0),(1,1,0),(0,0,1)], [], [(0,1,2),(0,1,3),(1,2,3),(0,2,3)]); return novo_obj(n, me)
    def volta():
        bpy.context.view_layer.update(); O.estado["olhar"] = 1.0
        for uid in list(O._sujos): O._sujos[uid] = 0
        O.passo()
    def lote_atual(): return json.loads(S.lote["dados"]["lote"])
    O.definir_modo("live")
    a1 = cubo("novo1"); novo_obj("cam", bpy.data.cameras.new("c")); novo_obj("luz", bpy.data.lights.new("l", "POINT"))
    aj = cubo("ajuda"); aj.display_type = "WIRE"; cu = novo_obj("curva", bpy.data.curves.new("cu", "CURVE")); cu.data.splines.new("POLY").points.add(1)
    volta(); lo = lote_atual()
    ok("objeto novo sai sozinho e só o compatível", [n["nome"] for n in lo["nos"]] == ["novo1"] and lo["op"]["novos"] == [a1["bb_id"]] and lo["op"]["por"] == "usuario", ([n["nome"] for n in lo["nos"]], lo["op"]))
    op1 = S.lote["op"]; volta(); ok("sem mudança não reenvia", S.lote["op"] == op1)
    S.mudar(op1, estado="cancelado", msg="ninguém confirmou em 10 minutos", conexao=True); volta(); volta()
    ok("lote perdido por falha de conexão volta", S.lote["op"] != op1 and lote_atual()["op"]["novos"] == [a1["bb_id"]])
    S.mudar(S.lote["op"], estado="ok"); volta(); ok("confirmado deixa de ser novo e pendente", "novo" not in a1["bb_envio"] and not O._pendentes, (a1["bb_envio"], O._pendentes))
    op2 = S.lote["op"]; a2 = a1.copy(); a2.name = "copia"; a2.data = a1.data.copy(); cena.collection.objects.link(a2); del a2["bb_envio"]; volta()
    ok("duplicata ganha ID próprio e só ela entra como nova", a2["bb_id"] != a1["bb_id"] and lote_atual()["op"]["novos"] == [a2["bb_id"]])
    S.mudar(S.lote["op"], estado="ok"); volta()
    del a1["bb_envio"]; volta(); ok("marca desfeita não recria o que já existe no Studio", "novo" not in a1["bb_envio"])
    volta(); S.mudar(S.lote["op"], estado="ok"); volta()
    cena.blender_bridge.escopo = "selecao"; s1 = cubo("fora"); volta(); ok("escopo seleção ignora o não selecionado", "bb_envio" not in s1)
    s1.select_set(True); volta(); ok("escopo seleção envia o selecionado", "bb_envio" in s1)
    O.definir_modo("manual"); m1 = cubo("manual"); volta(); ok("fora do Live nada é criado", "bb_envio" not in m1)
    from meshrelay import memoria as Me
    ok("memória não aceita permissão nem texto solto", Me.aceitar_do_studio({"agentes": True, "saldo": 9, "BB2_x_h": "http://a", "BB2_x_ok": "rbxassetid://5", "MR_lugar_1": True}) == 2 and "agentes" not in Me.ler()["studio"])
    bb.unregister()
try: main()
except Exception: traceback.print_exc(); falhas += 1
print("FALHAS:", falhas); sys.stdout.flush(); os._exit(min(falhas, 1))
