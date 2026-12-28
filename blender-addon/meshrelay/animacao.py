"""Rigs com Motor6D (R6, R15 e personalizados) e animações, nos dois sentidos.

Cada junta vira um osso cujo descanso é o quadro da junta (Part0.CFrame * C0). Assim o Transform do Roblox
é exatamente a pose local do osso: não há correção de eixo por osso. As peças chegam como caixas de referência."""
import math
import bpy
from mathutils import Matrix, Vector

A = Matrix(((-1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))    # Roblox -> Blender


def para_blender(c, escala):
    """[x,y,z, R00..R22] do CFrame -> Matrix do Blender."""
    x, y, z, a, b, cc, d, e, f, g, h, i = c
    m = Matrix(((a, b, cc, x / escala), (d, e, f, y / escala), (g, h, i, z / escala), (0, 0, 0, 1)))
    return A @ m @ A.inverted()


def para_roblox(m, escala):
    q = A.inverted() @ m @ A
    q.normalize()
    r = q.to_3x3()
    return [round(v, 5) for v in (q.translation.x * escala, q.translation.y * escala, q.translation.z * escala,
                                  r[0][0], r[0][1], r[0][2], r[1][0], r[1][1], r[1][2], r[2][0], r[2][1], r[2][2])]


def _caixa(nome, tam, escala):
    s = Vector((tam[0], tam[2], tam[1])) / escala / 2
    v = [(x * s.x, y * s.y, z * s.z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    me = bpy.data.meshes.new(nome)
    me.from_pydata(v, [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    return me


def criar_rig(dados, escala=1.0):
    """Cria (ou reaproveita) o rig vindo do Studio e as animações dele."""
    nome = str(dados["nome"])[:50]
    juntas = dados["juntas"]
    if not juntas: raise ValueError("o modelo não tem Motor6D: não é um rig animável")
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE" and o.get("mr_rig") == nome), None)
    if not arm:
        col = bpy.data.collections.new(f"Rig {nome}"); bpy.context.scene.collection.children.link(col)
        arm = bpy.data.objects.new(f"Rig {nome}", bpy.data.armatures.new(nome)); col.objects.link(arm)
        arm["mr_rig"], arm["mr_escala"] = nome, float(escala)
        arm.show_in_front = True
        if bpy.context.object and bpy.context.object.mode != "OBJECT": bpy.ops.object.mode_set(mode="OBJECT")
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="EDIT")
        ossos = {}
        for j in juntas:
            b = arm.data.edit_bones.new(j["nome"][:60]); b.head, b.tail = (0, 0, 0), (0, 0.6 / escala, 0)
            b.matrix = para_blender(j["quadro"], escala); ossos[j["nome"]] = b
        for j in juntas:
            if j.get("pai") in ossos: ossos[j["nome"]].parent = ossos[j["pai"]]
        bpy.ops.object.mode_set(mode="OBJECT")
        for p in dados["partes"]:
            o = bpy.data.objects.new(p["nome"][:60], _caixa(p["nome"], p["tam"], escala)); col.objects.link(o)
            o["mr_referencia"] = True
            m = para_blender(p["cf"], escala)
            osso = arm.data.bones.get(p["nome"][:60])
            o.parent = arm
            if osso:
                o.parent_type, o.parent_bone = "BONE", osso.name
                o.matrix_parent_inverse = (osso.matrix_local @ Matrix.Translation((0, osso.length, 0))).inverted()
                o.matrix_basis = m
            else: o.matrix_basis = m
    feitas = []
    for an in dados.get("animacoes") or []:
        feitas.append(criar_acao(arm, an, escala).name)
    return {"rig": arm.name, "ossos": len(arm.data.bones), "animacoes": feitas}


def criar_acao(arm, an, escala):
    nome = str(an["nome"])[:60]
    fps = bpy.context.scene.render.fps / bpy.context.scene.render.fps_base
    act = bpy.data.actions.get(nome) or bpy.data.actions.new(nome)
    act.use_fake_user = True
    arm.animation_data_create(); arm.animation_data.action = act
    for k in an["chaves"]:
        quadro = 1 + k["t"] * fps
        for osso, c in (k.get("poses") or {}).items():
            pb = arm.pose.bones.get(osso)
            if not pb: continue
            pb.rotation_mode = "QUATERNION"
            pb.matrix_basis = para_blender(c, escala)
            pb.keyframe_insert("location", frame=quadro); pb.keyframe_insert("rotation_quaternion", frame=quadro)
    act.use_cyclic = bool(an.get("loop"))
    return act


def rig_alvo(nome=""):
    arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE" and o.get("mr_rig")]
    if nome: arms = [o for o in arms if nome in (o.name, o["mr_rig"])]
    elif bpy.context.object in arms: arms = [bpy.context.object]
    if len(arms) != 1: raise ValueError("escolha um rig vindo do Studio (selecione a armadura ou informe o nome)")
    return arms[0]


def amostrar(arm, nome_acao=""):
    """Lê a pose avaliada quadro a quadro (inclui IK e restrições) e devolve no formato do Studio."""
    cena = bpy.context.scene
    arm.animation_data_create()
    antes_acao, antes = arm.animation_data.action, cena.frame_current
    act = bpy.data.actions.get(nome_acao) if nome_acao else antes_acao
    if not act: raise ValueError("o rig não tem animação ativa: crie uma Action ou informe o nome")
    arm.animation_data.action = act
    ini, fim = (int(math.floor(act.frame_range[0])), int(math.ceil(act.frame_range[1])))
    if fim - ini > 3000: raise ValueError("animação longa demais (mais de 3000 quadros)")
    fps = cena.render.fps / cena.render.fps_base
    escala = float(arm.get("mr_escala", 1.0))
    chaves = []
    try:
        for q in range(ini, fim + 1):
            cena.frame_set(q)
            poses = {}
            for pb in arm.pose.bones:
                pai = pb.parent
                if pai: base = pb.matrix_basis if not pb.constraints else (pai.bone.matrix_local.inverted() @ pb.bone.matrix_local).inverted() @ pai.matrix.inverted() @ pb.matrix
                else: base = pb.bone.matrix_local.inverted() @ pb.matrix
                poses[pb.name] = para_roblox(base, escala)
            chaves.append({"t": round((q - ini) / fps, 5), "poses": poses})
    finally:
        arm.animation_data.action = antes_acao
        cena.frame_set(antes)
    # quadro igual aos vizinhos não acrescenta nada com interpolação linear
    enxutas = [c for i, c in enumerate(chaves) if i in (0, len(chaves) - 1) or not (c["poses"] == chaves[i - 1]["poses"] == chaves[i + 1]["poses"])]
    return {"rig": arm["mr_rig"], "nome": act.name, "loop": bool(act.use_cyclic), "chaves": enxutas}
