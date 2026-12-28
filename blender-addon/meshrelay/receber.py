"""Studio -> Blender: cria os objetos a partir do que o Studio enviou e devolve os valores que ligam os dois lados."""
import base64, json, math
import bpy
import numpy as np
from mathutils import Matrix, Vector
from . import leitura, servidor

EI = leitura.EIXOS.transposed()          # Roblox -> Blender


def matriz(cf, escala):
    p = EI @ Vector(cf[:3])
    r = EI @ Matrix((cf[3:6], cf[6:9], cf[9:12])) @ leitura.EIXOS
    return Matrix.LocRotScale(p / escala, r.to_quaternion(), None)


def imagem(chave, i, textos, dado):
    nome = f"studio_{chave}"
    im = bpy.data.images.get(nome)
    if im: return im
    w, h = int(i["w"]), int(i["h"])
    b = np.frombuffer(base64.b64decode(textos), np.uint8)
    if b.size != w * h * 4 or not (0 < w <= 1024 and 0 < h <= 1024): raise ValueError("imagem com tamanho errado")
    im = bpy.data.images.new(nome, w, h, alpha=True)
    if dado: im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set((b.reshape(h, w, 4)[::-1].astype(np.float32) / 255).ravel())
    im.pack()
    return im


def material(p, imgs, texto):
    nome = f"{p.get('material', 'SmoothPlastic')} {bytes(p['cor']).hex()}" + "".join(f" {k}:{v}" for k, v in sorted((p.get("mapas") or {}).items()))
    nome = (nome + f" {p.get('transp', 0)} {p.get('refl', 0)}")[:60]
    m = bpy.data.materials.get(nome)
    if m: return m
    m = bpy.data.materials.new(nome); m.use_nodes = True
    t = m.node_tree; bsdf = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")   # o nome do nó vem traduzido
    lin = lambda c: tuple(((q / 255 + .055) / 1.055) ** 2.4 if q / 255 > .04045 else q / 255 / 12.92 for q in c)
    bsdf.inputs["Base Color"].default_value = (*lin(p["cor"]), 1)
    bsdf.inputs["Roughness"].default_value = .8
    m.diffuse_color = (*lin(p["cor"]), 1)
    m["roblox_material"] = p.get("material", "SmoothPlastic"); m["roblox_reflexo"] = p.get("refl", 0); m["roblox_transparencia"] = p.get("transp", 0)
    if p.get("transp"): bsdf.inputs["Alpha"].default_value = max(0, 1 - p["transp"])
    entradas = {"cor": "Base Color", "rug": "Roughness", "metal": "Metallic"}
    for k, chave in (p.get("mapas") or {}).items():
        if chave not in imgs: continue
        n = t.nodes.new("ShaderNodeTexImage"); n.image = imagem(chave, imgs[chave], texto(chave), k != "cor")
        if k == "normal":
            nm = t.nodes.new("ShaderNodeNormalMap"); t.links.new(n.outputs["Color"], nm.inputs["Color"]); t.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
        elif k in entradas: t.links.new(n.outputs["Color"], bsdf.inputs[entradas[k]])
    return m


def malha(nome, pecas, geos, imgs, texto, escala):
    """Uma malha do Blender com um material por peça."""
    me = bpy.data.meshes.new(nome)
    verts, faces, normais, uvs, mats = [], [], [], [], []
    for slot, p in enumerate(pecas):
        g = geos[p["geo"]]
        v = np.array(g["v"], np.float64).reshape(-1, 3) @ np.array(EI).T / escala
        f = np.array(g["f"], np.int64).reshape(-1, 3)
        if f.size and (f.min() < 0 or f.max() >= len(v)): raise ValueError("malha inválida")
        base = len(verts); verts.extend(v.tolist()); faces.extend((f + base).tolist()); mats.extend([slot] * len(f))
        n = np.array(g["n"], np.float64).reshape(-1, 3) @ np.array(EI).T
        normais.extend(n[np.array(g["fn"], np.int64)].tolist())
        if g.get("u"):
            u = np.array(g["u"], np.float64).reshape(-1, 2)[np.array(g["fu"], np.int64)]; u[:, 1] = 1 - u[:, 1]
            uvs.extend(u.tolist())
        else: uvs.extend([[0, 0]] * (len(f) * 3))
        me.materials.append(material(p, imgs, texto))
    me.from_pydata(verts, [], faces)
    if len(me.polygons) != len(faces): raise ValueError("malha com faces repetidas")
    me.polygons.foreach_set("material_index", np.array(mats, np.int32))
    me.uv_layers.new(name="UVMap").uv.foreach_set("vector", np.array(uvs, np.float32).ravel())
    me.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    try: me.normals_split_custom_set(normais)
    except RuntimeError: pass
    me.update()
    return me


def criar(dados, texto):
    escala = float(dados.get("escala", 1)) or 1
    cena = bpy.context.scene
    col = bpy.data.collections.get("Recebidos do Studio")
    if not col: col = bpy.data.collections.new("Recebidos do Studio")
    if col.name not in cena.collection.children: cena.collection.children.link(col)
    leitura.identificar()
    existentes = {o.get("bb_id"): o for o in bpy.data.objects if o.get("bb_id")}
    geos = {k: json.loads(texto(k)) for k in dados["geos"]}
    criados, novos, avisos, malhas = [], [], [], {}

    def no(n, pai, raiz, base=None):
        uid = str(n["uid"])
        if len(uid) != 32 or not set(uid) <= set("0123456789abcdef"): raise ValueError("id inválido")
        M = (base if base is not None else pai.matrix_world if pai else Matrix.Identity(4)) @ matriz(n["cf"], escala)
        o = existentes.get(uid)
        filhos = n.get("filhos", [])
        if not o and not n.get("pecas") and filhos and all(str(f["uid"]) in existentes for f in filhos):
            for f in filhos: no(f, pai, raiz, M)   # grupo criado no envio: não vira um Empty solto aqui
            return
        if o:                                      # já está no arquivo: a geometria do Blender manda
            loc, rot, _ = M.decompose(); sc = o.matrix_world.to_scale()
            o.matrix_world = Matrix.LocRotScale(loc, rot, sc); o.name = n["nome"]
        else:
            data = None
            if n.get("pecas"):
                k = json.dumps([n["pecas"]], sort_keys=True)
                data = malhas.get(k)
                if not data: data = malhas[k] = malha(n["nome"], n["pecas"], geos, (dados.get("imagens") or {}), texto, escala)
            o = bpy.data.objects.new(n["nome"], data)
            col.objects.link(o)
            o["bb_id"], o["bb_nome"] = uid, o.name
            if any(p.get("fixa") for p in n.get("pecas", [])):
                o["bb_aprox"] = True; avisos.append(f"{o.name}: forma aproximada; a geometria original do Studio será mantida")
            if pai: o.parent = pai
            o.matrix_world = M
            existentes[uid] = o; novos.append(o)
        bpy.context.view_layer.update()
        if raiz: criados.append(o)
        for f in n.get("filhos", []): no(f, o, False)

    for n in dados["raizes"]: no(n, None, True)
    return criados, novos, avisos, escala


def marcas(raizes, escala):
    """Passa os objetos recebidos pela mesma leitura do envio: o que o Studio grava é o que um reenvio sem mudança geraria."""
    novo, avisos = leitura.montar(raizes, None, escala=escala, ocultos=True)
    mats = novo["corpo"]["materiais"]
    r = {}
    def ver(n):
        r[n["uid"]] = {"cf": n["cf"], "pecas": {p["chave"]: {"malha": p["malha"], "mat": p["mat"], "tam": p["tam"], "centro": p["centro"],
                        "cor": p.get("cor") or mats[p["mat"]]["cor"]} for p in n["pecas"]}}
        for f in n["filhos"]: ver(f)
    for n in novo["corpo"]["nos"]: ver(n)
    return r, avisos


def concluir(o):
    partes = servidor.recebidos.get(o["id"], {})
    def texto(h):
        p = partes.get(h)
        if not p or sorted(p) != list(range(1, len(p) + 1)): raise ValueError("transferência incompleta: peça o envio de novo")
        return "".join(p[i] for i in sorted(p))
    dados = json.loads(texto("lote"))
    if dados.get("formato") != 1: raise ValueError("versões diferentes entre o plugin e o complemento")
    bpy.ops.ed.undo_push(message="Antes de receber do Studio") if bpy.context.window else None
    raizes, novos, avisos, escala = criar(dados, texto)
    m, av = marcas(raizes, escala)
    vindos = set(bpy.context.scene.get("bb_recebidos", "").split()) | set(m)
    bpy.context.scene["bb_recebidos"] = " ".join(sorted(vindos))
    for d in raizes:
        try: antes = json.loads(d.get("bb_envio", "{}"))
        except ValueError: antes = {}
        e = {"uid": d["bb_id"], "escala": escala, "texturas": True}
        if antes.get("grupo"): e["grupo"] = antes["grupo"]
        d["bb_envio"] = json.dumps(e)
    for ob in bpy.context.view_layer.objects: ob.select_set(ob in raizes)
    if raizes: bpy.context.view_layer.objects.active = raizes[0]
    bpy.ops.ed.undo_push(message="Receber do Studio") if bpy.context.window else None
    avisos = (list(dados.get("avisos", [])) + avisos + av)[:40]
    servidor.mudar(o["id"], estado="ok", msg=f"{len(novos)} objetos criados, {max(0, len(m) - len(novos))} já existiam", avisos=avisos,
                   resultado={"objetos": [r.name for r in raizes], "marcas": m, "escala": escala})
