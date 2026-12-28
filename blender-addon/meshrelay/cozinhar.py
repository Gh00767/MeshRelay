"""Converte material procedural em imagens (cor, normal, rugosidade, metal). O material original fica guardado no arquivo."""
import bpy

PASSOS = (("cor", "Base Color", "sRGB"), ("rug", "Roughness", "Non-Color"), ("metal", "Metallic", "Non-Color"), ("normal", "Normal", "Non-Color"))


def converter(ob, slot, lado=1024):
    """Troca o material do slot por uma versão em texturas. Devolve o material novo."""
    from .imagens import principled, origem
    orig = ob.material_slots[slot].material
    p = principled(orig)
    if not p: raise ValueError(f"'{orig.name}' não usa o Principled BSDF")
    if ob.type != "MESH": raise ValueError("só funciona em malhas")
    c = bpy.context; cena = c.scene; vl = c.view_layer
    antes = {"motor": cena.render.engine, "ativo": vl.objects.active, "sel": list(c.selected_objects), "amostras": None,
             "slots": [s.material for s in ob.material_slots], "indice": ob.active_material_index}
    trabalho = []                                         # tudo que é temporário
    criadas = {}
    try:
        cena.render.engine = "CYCLES"
        antes["amostras"] = cena.cycles.samples; antes["disp"] = cena.cycles.device
        cena.cycles.samples = 4; cena.cycles.device = "CPU"
        for o in list(c.selected_objects): o.select_set(False)
        ob.select_set(True); vl.objects.active = ob
        me = ob.data
        uv = me.uv_layers.get("BlenderBridge")
        if not uv:
            if not me.uv_layers or any(origem(n.inputs["Vector"]) for n in orig.node_tree.nodes if "Vector" in n.inputs) or _repete(me):
                ativa = me.uv_layers.active_index
                uv = me.uv_layers.new(name="BlenderBridge", do_init=False)
                me.uv_layers.active = uv
                bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
                bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=.01)
                bpy.ops.object.mode_set(mode="OBJECT")
                uv = me.uv_layers["BlenderBridge"]
                if ativa >= 0: me.uv_layers.active_index = ativa
            else: uv = me.uv_layers.active
        nome_uv = uv.name; guarda_uv = me.uv_layers.active.name
        me.uv_layers.active = me.uv_layers[nome_uv]
        for chave, entrada, espaco in PASSOS:
            s = p.inputs[entrada]
            if not s.is_linked and chave != "cor": continue
            img = bpy.data.images.new(f"{orig.name}_{chave}", lado, lado, alpha=False); img.colorspace_settings.name = espaco
            criadas[chave] = img
            for i, sl in enumerate(ob.material_slots):    # cada slot precisa de um destino; os outros vão para uma imagem descartável
                m = (antes["slots"][i] or orig).copy(); trabalho.append(m); sl.material = m
                t = m.node_tree; alvo = t.nodes.new("ShaderNodeTexImage")
                if i == slot: alvo.image = img
                else:
                    if "lixo" not in criadas: criadas["lixo"] = bpy.data.images.new("bb_lixo", 8, 8)
                    alvo.image = criadas["lixo"]
                for n in t.nodes: n.select = False
                alvo.select = True; t.nodes.active = alvo
                if i == slot and chave != "normal":       # mede o valor da entrada direto, sem luz: liga na emissão
                    q = principled(m); e = t.nodes.new("ShaderNodeEmission"); de = origem(q.inputs[entrada])
                    if de: t.links.new(de[1], e.inputs["Color"])
                    else:
                        v = q.inputs[entrada].default_value; e.inputs["Color"].default_value = list(v) if hasattr(v, "__len__") else (v, v, v, 1)
                    saida = next(n for n in t.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output)
                    t.links.new(e.outputs[0], saida.inputs["Surface"])
            bpy.ops.object.bake(type="NORMAL" if chave == "normal" else "EMIT", margin=8, use_clear=True, normal_space="TANGENT")
            img.pack()
        novo = orig.copy(); novo.name = orig.name + " (textura)"
        t = novo.node_tree; t.nodes.clear()
        saida = t.nodes.new("ShaderNodeOutputMaterial"); saida.location = (400, 0)
        b = t.nodes.new("ShaderNodeBsdfPrincipled"); t.links.new(b.outputs[0], saida.inputs["Surface"])
        for i in p.inputs:
            if not i.is_linked and i.name in b.inputs and hasattr(i, "default_value"):
                try: b.inputs[i.name].default_value = i.default_value
                except (TypeError, ValueError, AttributeError): pass
        u = t.nodes.new("ShaderNodeUVMap"); u.uv_map = nome_uv; u.location = (-900, 0)
        for k, (chave, entrada, _) in enumerate(PASSOS):
            if chave not in criadas: continue
            n = t.nodes.new("ShaderNodeTexImage"); n.image = criadas[chave]; n.location = (-650, 300 - 280 * k)
            t.links.new(u.outputs[0], n.inputs["Vector"]); sai = n.outputs["Color"]
            if chave == "normal":
                nm = t.nodes.new("ShaderNodeNormalMap"); nm.uv_map = nome_uv; nm.location = (-300, -500)
                t.links.new(sai, nm.inputs["Color"]); sai = nm.outputs[0]
            t.links.new(sai, b.inputs[entrada])
        novo["bb_original"] = orig.name; orig.use_fake_user = True
        me.uv_layers.active = me.uv_layers[guarda_uv]
        antes["slots"][slot] = novo
        return novo
    except Exception:
        for k, i in criadas.items():
            if k != "lixo": bpy.data.images.remove(i)
        raise
    finally:
        if ob.mode != "OBJECT": bpy.ops.object.mode_set(mode="OBJECT")
        for s, m in zip(ob.material_slots, antes["slots"]): s.material = m
        for m in trabalho: bpy.data.materials.remove(m)
        if "lixo" in criadas: bpy.data.images.remove(criadas["lixo"])
        if antes["amostras"] is not None: cena.cycles.samples = antes["amostras"]; cena.cycles.device = antes["disp"]
        cena.render.engine = antes["motor"]; ob.active_material_index = antes["indice"]
        for o in list(c.selected_objects): o.select_set(False)
        for o in antes["sel"]: o.select_set(True)
        vl.objects.active = antes["ativo"]


def _repete(me):
    """UV fora de 0..1 (textura repetida) não serve de destino."""
    import numpy as np
    u = np.empty(len(me.loops) * 2, np.float32); me.uv_layers.active.uv.foreach_get("vector", u)
    return bool(len(u)) and (u.min() < -1e-4 or u.max() > 1.0001)
