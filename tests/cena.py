"""Cena de teste independente de qualquer jogo. Cria os 7 modelos; uso: import cena; cena.criar()"""
import bpy, math, os, random
import numpy as np
from mathutils import Vector
AQUI = os.path.dirname(os.path.abspath(__file__))

def ruido(l, seed, oit=5):
    r = np.random.default_rng(seed); out = np.zeros((l, l)); amp = 1; tot = 0
    for o in range(oit):
        n = 4 * 2**o; g = r.random((n, n)); g = np.pad(g, (0, 1), mode="wrap")
        x = np.arange(l) * n / l; i = x.astype(int); f = x - i; f = f * f * (3 - 2 * f)
        a = g[i][:, i] * (1 - f) + g[i][:, i + 1] * f; b = g[i + 1][:, i] * (1 - f) + g[i + 1][:, i + 1] * f
        out += amp * (a * (1 - f)[:, None] + b * f[:, None]); tot += amp; amp *= .5
    return out / tot

def imagem(nome, rgb, dado=False, externa=False):
    h, w = rgb.shape[:2]; i = bpy.data.images.new(nome, w, h, alpha=rgb.shape[2] == 4)
    a = np.ones((h, w, 4), np.float32); a[..., :rgb.shape[2]] = np.clip(rgb, 0, 1)
    i.pixels.foreach_set(a.ravel()); i.update()
    if dado: i.colorspace_settings.name = "Non-Color"
    if externa:
        os.makedirs(os.path.join(AQUI, "saida", "tex"), exist_ok=True)
        i.filepath_raw = os.path.join(AQUI, "saida", "tex", nome + ".png"); i.file_format = "PNG"; i.save(); i.source = "FILE"; i.reload()
    else: i.pack()
    return i

def mistura(a, b, t): return np.array(a) * (1 - t[..., None]) + np.array(b) * t[..., None]

def mat(nome, cor=None, img=None, rug=.8, metal=0, normal=None, rimg=None, mimg=None, escala=None, emis=None, alfa=1, vidro=0, tinta=None):
    m = bpy.data.materials.new(nome); m.use_nodes = True; t = m.node_tree
    p = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
    p.inputs["Roughness"].default_value, p.inputs["Metallic"].default_value, p.inputs["Alpha"].default_value = rug, metal, alfa
    p.inputs["Transmission Weight"].default_value = vidro
    if cor: p.inputs["Base Color"].default_value = (*cor, 1); m.diffuse_color = (*cor, 1)
    vet = None
    if escala:
        tc = t.nodes.new("ShaderNodeTexCoord"); mp = t.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (*escala, 1)
        t.links.new(tc.outputs["UV"], mp.inputs["Vector"]); vet = mp.outputs[0]
    def no(i):
        n = t.nodes.new("ShaderNodeTexImage"); n.image = i
        if vet: t.links.new(vet, n.inputs["Vector"])
        return n
    if img:
        sai = no(img).outputs["Color"]
        if tinta:
            mx = t.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = 1
            ent = [s for s in mx.inputs if s.type == "RGBA"]; t.links.new(sai, ent[0]); ent[1].default_value = (*tinta, 1)
            sai = next(s for s in mx.outputs if s.type == "RGBA")
        t.links.new(sai, p.inputs["Base Color"])
    if rimg: t.links.new(no(rimg).outputs["Color"], p.inputs["Roughness"])
    if mimg: t.links.new(no(mimg).outputs["Color"], p.inputs["Metallic"])
    if normal:
        nm = t.nodes.new("ShaderNodeNormalMap"); t.links.new(no(normal).outputs["Color"], nm.inputs["Color"]); t.links.new(nm.outputs[0], p.inputs["Normal"])
    if emis: p.inputs["Emission Color"].default_value = (*emis[0], 1); p.inputs["Emission Strength"].default_value = emis[1]
    return m

def obj(nome, op, col, mats, pai=None, liso=False, **k):
    op(**k); o = bpy.context.object; o.name = nome; o.data.name = nome
    for c in list(o.users_collection): c.objects.unlink(o)
    col.objects.link(o)
    for m in mats: o.data.materials.append(m)
    if liso: o.data.shade_smooth()
    if pai: bpy.context.view_layer.update(); o.parent = pai; o.matrix_parent_inverse = pai.matrix_world.inverted()
    return o

def colecao(nome, pai=None):
    c = bpy.data.collections.new(nome); (pai or bpy.context.scene.collection).children.link(c); return c

def normal_de(h, f):
    dy, dx = np.gradient(h); n = np.dstack([-dx * f, -dy * f, np.ones_like(h)]); n /= np.linalg.norm(n, axis=2, keepdims=True)
    return n * .5 + .5

def criar():
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    for c in list(bpy.data.collections): bpy.data.collections.remove(c)
    M = bpy.ops.mesh; raiz = colecao("Teste Bridge")
    a, b = ruido(512, 1), ruido(512, 2)
    pedra = imagem("pedra_musgo", mistura(mistura((.32, .33, .34), (.62, .61, .58), a), (.16, .30, .08), np.clip((b - .52) * 9, 0, 1)))
    ripas = (np.abs(((np.arange(512) / 64) % 1) - .5) * 2)[None, :] ** 6
    casca = imagem("madeira", mistura((.16, .09, .045), (.48, .31, .17), np.clip(ruido(512, 3)[:, ::1] * .8 + .2 - ripas * .6, 0, 1)), externa=True)
    grama = imagem("grama_terra", mistura((.13, .27, .06), (.36, .24, .13), np.clip((ruido(512, 4) - .5) * 6 + .5, 0, 1)))
    # 1 lápide: malha única, dois materiais, pivô na base
    c = colecao("1 Lapide", raiz); mp = mat("Pedra com musgo", img=pedra, rug=.95)
    o = obj("Lapide", M.primitive_cube_add, c, [mp], size=1, location=(0, 0, 1.6)); o.scale = (2.2, .5, 3.2)
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.ops.object.transform_apply(location=True, scale=True)
    bv = o.modifiers.new("Bisel", "BEVEL"); bv.width = .18; bv.segments = 3
    o.location = (0, 0, 0); obj("Lapide base", M.primitive_cube_add, c, [mp], pai=o, size=1, scale=(3, 1.4, .4), location=(0, 0, .2))
    # 2 árvore: tronco com textura + copas de cor lisa, filhas
    c = colecao("2 Arvore", raiz); f1, f2 = mat("Folha escura", (.03, .12, .03)), mat("Folha clara", (.07, .2, .04))
    tr = obj("Arvore", M.primitive_cone_add, c, [mat("Tronco", img=casca, escala=(2, 3), rug=1)], vertices=14, radius1=.7, radius2=.3, depth=6, location=(7, 0, 3), liso=True)
    for i, (z, r) in enumerate(((5, 2.6), (6.8, 2), (8.4, 1.3))):
        obj(f"Copa {i+1}", M.primitive_ico_sphere_add, c, [f1 if i % 2 else f2], pai=tr, subdivisions=2, radius=r, location=(7, 0, z), scale=(1, 1, .75))
    # 3 poste: metal, vidro, lâmpada acesa, espelhado (escala negativa)
    c = colecao("3 Poste", raiz); fe = mat("Ferro", (.05, .05, .06), rug=.35, metal=1)
    p = obj("Poste", M.primitive_cylinder_add, c, [fe], vertices=16, radius=.18, depth=8, location=(14, 0, 4), liso=True)
    br = obj("Braco", M.primitive_cube_add, c, [fe], pai=p, size=1, scale=(-2, .15, .15), location=(15, 0, 7.8))
    lan = obj("Lanterna", M.primitive_cylinder_add, c, [mat("Vidro", (.8, .9, 1), rug=.05, vidro=1)], pai=p, vertices=8, radius=.5, depth=1.1, location=(16, 0, 7.1))
    obj("Lampada", M.primitive_uv_sphere_add, c, [mat("Luz", (1, .8, .4), emis=((1, .55, .15), 6))], pai=lan, segments=12, ring_count=8, radius=.28, location=(16, 0, 7.1), liso=True)
    # 4 terreno: ondulado, textura repetida
    c = colecao("4 Terreno", raiz)
    t = obj("Terreno", M.primitive_grid_add, c, [mat("Chao", img=grama, escala=(4, 4), rug=1)], x_subdivisions=48, y_subdivisions=48, size=60, location=(16, 0, -.05), liso=True)
    r = ruido(49, 9, 3)
    for v in t.data.vertices:
        d = max(0, abs(v.co.y) - 9) / 12; v.co.z = (r[int((v.co.y + 30) / 60 * 48), int((v.co.x + 30) / 60 * 48)]) * 6 * min(d, 1)
    # 5 construção: subcoleções, vários materiais
    c = colecao("5 Casa", raiz); par, tel = colecao("Paredes", c), colecao("Telhado", c)
    reboco, mad = mat("Reboco", (.55, .47, .36)), mat("Madeira casa", img=casca, escala=(1, 1), tinta=(1, .75, .55))
    for n, s, l in (("Fundo", (8, .3, 4), (24, 3, 2)), ("Lado E", (.3, 6, 4), (20, 0, 2)), ("Lado D", (.3, 6, 4), (28, 0, 2)), ("Frente E", (3, .3, 4), (21.5, -3, 2)), ("Frente D", (3, .3, 4), (26.5, -3, 2)), ("Verga", (2, .3, 1), (24, -3, 3.5))):
        obj("Parede " + n, M.primitive_cube_add, par, [reboco], size=1, scale=s, location=l)
    ga = math.radians(35)
    for s in (-1, 1): obj("Agua " + ("E" if s < 0 else "D"), M.primitive_cube_add, tel, [mad], size=1, scale=(5.6, 7, .2), location=(24 + s * 2.1, 0, 5.3), rotation=(0, s * ga, 0))
    obj("Porta", M.primitive_cube_add, c, [mad], size=1, scale=(1.9, .15, 3), location=(24.7, -3.7, 1.5), rotation=(0, 0, .9))
    # 6 PBR completo: cor, normal, rugosidade, metal em canais do mesmo arquivo
    c = colecao("6 PBR", raiz); l = 512; y, x = np.mgrid[0:l, 0:l] / l * 8
    bol = np.sqrt(np.clip(1 - ((x % 1 - .5) ** 2 + (y % 1 - .5) ** 2) * 6, 0, 1)); gasto = np.clip((ruido(l, 11) - .45) * 6, 0, 1)
    e = obj("Esfera PBR", M.primitive_uv_sphere_add, c, [mat("PBR", img=imagem("pbr_cor", mistura((.75, .55, .25), (.25, .08, .03), gasto)), normal=imagem("pbr_normal", normal_de(bol, 14), True),
            rimg=imagem("pbr_rug", np.repeat((.2 + gasto * .7)[..., None], 3, 2), True), mimg=imagem("pbr_metal", np.repeat((1 - gasto)[..., None], 3, 2), True))],
            segments=48, ring_count=24, radius=1.6, location=(34, 0, 1.6), liso=True)
    # cubo de conferência: letras e quadrantes assimétricos
    q = np.zeros((256, 256, 3)); q[128:, :128] = (.9, .1, .1); q[128:, 128:] = (.1, .7, .1); q[:128, :128] = (.1, .2, .9); q[:128, 128:] = (.9, .8, .1)
    q[40:216, 60:85] = 1; q[191:216, 60:170] = 1; q[120:145, 60:130] = 1   # letra F
    obj("Cubo F", M.primitive_cube_add, c, [mat("Letra F", img=imagem("letra_f", q))], size=2.4, location=(38, 0, 1.2))
    # 7 duas cópias do mesmo modelo
    c = colecao("7 Copias", raiz)
    k = obj("Barril", M.primitive_cylinder_add, c, [mad, fe], vertices=20, radius=.8, depth=2.2, location=(3, -5, 1.1), liso=False)
    for pl in k.data.polygons: pl.material_index = 1 if abs(pl.normal.z) > .5 else 0
    k2 = k.copy(); k2.name = "Barril copia"; c.objects.link(k2); k2.location = (6, -5.5, 1.1); k2.rotation_euler.z = 1
    bpy.context.view_layer.update()
    return raiz
