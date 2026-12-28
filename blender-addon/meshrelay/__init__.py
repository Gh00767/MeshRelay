# MeshRelay: envia modelos, coleções, materiais e texturas direto para o Roblox Studio, em qualquer jogo.
bl_info = {"name": "MeshRelay", "author": "MeshRelay contributors", "version": (4, 0, 1), "blender": (4, 2, 0),
           "location": "View3D > N > MeshRelay", "description": "Envia modelos direto para o Roblox Studio", "category": "Import-Export"}
import json, time
import bpy
from . import animacao, cozinhar, imagens, leitura, memoria, operacoes, receber, servidor

ultimo_aviso = []        # avisos do último envio, mostrados no painel
ultima_conta = {}


# ---------- API (usada pelo painel, por scripts e por agentes) ----------
def enviar(objetos=None, colecao=None, origem="agente", **op):
    """Oferece ao Studio os objetos (ou a coleção, objeto ou nome). Devolve (resumo, avisos)."""
    if isinstance(colecao, str): colecao = bpy.data.collections[colecao]
    resumo, avisos, _ = operacoes.enviar(objetos or (), colecao, origem=origem, **op)
    ultimo_aviso[:] = avisos
    if resumo["modelos"]: ultima_conta.clear(); ultima_conta.update(resumo)
    return resumo, avisos


def opcoes(c):
    p = c.scene.blender_bridge
    return {"escala": p.escala, "texturas": p.texturas, "agrupar": (p.nome.strip() or "Modelo") if p.agrupar else ""}

def escolhidos(c): return [o for o in c.selected_objects if o.type in leitura.VIRA_MALHA or o.type == "EMPTY"]


def _olhar(self, c): operacoes._vazios.clear(); operacoes.estado["olhar"] = 1.0

class BBOpcoes(bpy.types.PropertyGroup):
    escala: bpy.props.FloatProperty(name="Studs por unidade", default=1, min=.001, max=1000, description="1 = uma unidade do Blender vira 1 stud. Use 3.57 para trabalhar em metros")
    texturas: bpy.props.BoolProperty(name="Materiais e texturas", default=True, description="Desligado, envia só a cor lisa")
    agrupar: bpy.props.BoolProperty(name="Juntar num Model só", default=False, description="A seleção chega ao Studio dentro de um único Model")
    nome: bpy.props.StringProperty(name="Nome", default="Modelo", description="Nome do Model. O mesmo nome atualiza o mesmo Model")
    escopo: bpy.props.EnumProperty(name="Live cria no Studio", default="cena", update=_olhar, items=(
        ("cena", "Toda a cena", "Todo modelo compatível da cena aparece no Studio"),
        ("colecao", "Uma coleção", "Só os modelos da coleção escolhida"),
        ("selecao", "Só o selecionado", "Só o que estiver selecionado")))
    colecao: bpy.props.PointerProperty(name="Coleção", type=bpy.types.Collection, update=_olhar)


class _Enviar:
    bl_options = {"REGISTER", "UNDO"}
    def mandar(self, c, **k):
        c.window_manager.progress_begin(0, 1)
        try: r, avisos = enviar(origem="usuario", **k, **opcoes(c))
        except OSError: self.report({"ERROR"}, f"Porta {servidor.PORTA} ocupada: feche o outro Blender aberto"); return {"CANCELLED"}
        except RuntimeError as e: self.report({"ERROR"}, str(e)); return {"CANCELLED"}
        finally: c.window_manager.progress_end()
        for a in avisos: self.report({"WARNING"}, a)
        if not r["modelos"]: return {"CANCELLED"}
        self.report({"INFO"}, f"{r['objetos']} objetos prontos para o Studio")
        return {"FINISHED"}

class MR_OT_selecao(_Enviar, bpy.types.Operator):
    bl_idname = "meshrelay.enviar_selecao"; bl_label = "Enviar seleção"
    bl_description = "Oferece ao Studio os objetos selecionados e os filhos deles"
    @classmethod
    def poll(cls, c): return c.mode == "OBJECT" and bool(escolhidos(c))
    def execute(self, c): return self.mandar(c, objetos=escolhidos(c))

class MR_OT_colecao(_Enviar, bpy.types.Operator):
    bl_idname = "meshrelay.enviar_colecao"; bl_label = "Enviar coleção ativa"
    bl_description = "Oferece ao Studio a coleção ativa inteira, com subcoleções e hierarquia, num único Model"
    @classmethod
    def poll(cls, c): return c.mode == "OBJECT" and bool(c.collection and c.collection.all_objects)
    def execute(self, c): return self.mandar(c, colecao=c.collection)

class MR_OT_contar(bpy.types.Operator):
    bl_idname = "meshrelay.contar"; bl_label = "Conferir antes"
    bl_description = "Conta malhas e texturas da seleção (ou da coleção ativa) sem enviar nada"
    @classmethod
    def poll(cls, c): return c.mode == "OBJECT"
    def execute(self, c):
        o = escolhidos(c)
        n, avisos = leitura.montar(o, None if o else c.collection, **opcoes(c))
        ultima_conta.clear(); ultima_conta.update(n["resumo"]); ultimo_aviso[:] = avisos
        return {"FINISHED"}

class MR_OT_converter(bpy.types.Operator):
    bl_idname = "meshrelay.converter"; bl_label = "Converter em textura"; bl_options = {"REGISTER", "UNDO"}
    bl_description = "Transforma o material ativo (procedural) em imagens que o Roblox entende. O material original fica guardado"
    lado: bpy.props.EnumProperty(name="Tamanho", items=[(q, q, "") for q in ("256", "512", "1024")], default="512")
    @classmethod
    def poll(cls, c): return c.mode == "OBJECT" and c.object and c.object.type == "MESH" and c.object.active_material
    def execute(self, c):
        try: m = cozinhar.converter(c.object, c.object.active_material_index, int(self.lado))
        except (ValueError, RuntimeError) as e: self.report({"ERROR"}, str(e)); return {"CANCELLED"}
        self.report({"INFO"}, f"Criado: {m.name}"); return {"FINISHED"}


class MR_OT_comando(bpy.types.Operator):
    bl_idname = "meshrelay.comando"; bl_label = "MeshRelay"
    acao: bpy.props.StringProperty()
    alvo: bpy.props.StringProperty()
    @classmethod
    def description(cls, c, p):
        return {"ligar": "Liga a ponte para o Studio e os agentes encontrarem este Blender", "desligar": "Fecha a ponte: nada entra nem sai",
                "destino": "Os próximos envios vão para este Studio", "receive": "Cria aqui o que está selecionado no Studio",
                "update": "Reenvia os modelos já vinculados", "auto": "Envia sozinho as mudanças dos modelos vinculados",
                "modo": "Manual: só quando você pedir. Ao salvar: ao gravar o .blend. Live: enquanto você edita (a geometria sai ao deixar o Modo Edição)",
                "pausar": "Pausa ou retoma; o que mudar na pausa sai num lote só", "agora": "Envia já o que mudou",
                "cancel": "Cancela a operação", "select": "Seleciona o modelo vinculado", "rig": "Traz o rig (Motor6D) selecionado no Studio e as animações salvas nele",
                "anim": "Envia a Action ativa do rig selecionado para o Studio, em AnimSaves"}.get(p.acao, "")
    def execute(self, c):
        try:
            if self.acao == "desligar":
                conexao["manual"] = True; memoria.gravar("blender", "desligado", True); servidor.desligar(); return {"FINISHED"}
            conexao["manual"] = False; ultimo_aviso.clear(); memoria.gravar("blender", "desligado", False)
            servidor.ligar()
            if self.acao == "destino":
                st = servidor.ligados()
                if self.alvo in st: servidor.destino.update(sessao=self.alvo, jogo=st[self.alvo]["jogo"])
            elif self.acao in ("receive", "rig", "anim"):
                o = servidor.nova(self.acao, origem="usuario")
                operacoes.executar(o) if self.acao != "receive" else servidor.mudar(o["id"], estado="studio", alvo=servidor.alvo(o), msg="esperando o Studio")
            elif self.acao == "update": operacoes.atualizar("usuario")
            elif self.acao == "auto": operacoes.definir_modo("manual" if operacoes.modo() == "live" else "live")
            elif self.acao == "modo": operacoes.definir_modo(self.alvo)
            elif self.acao == "pausar": operacoes.pausar(not operacoes.estado["pausado"])
            elif self.acao == "agora": operacoes.sincronizar_agora()
            elif self.acao == "cancel": servidor.cancelar(self.alvo)
            elif self.acao == "select":
                alvo = bpy.data.objects.get(self.alvo)
                for o in c.view_layer.objects: o.select_set(o == alvo)
                if alvo: c.view_layer.objects.active = alvo
        except OSError: self.report({"ERROR"}, f"Porta {servidor.PORTA} ocupada: feche o outro Blender aberto"); return {"CANCELLED"}
        except (ValueError, RuntimeError) as e: self.report({"ERROR"}, str(e)); return {"CANCELLED"}
        return {"FINISHED"}


def texto(l, t, largura=36, icone="NONE"):
    linha = ""
    for p in t.split():
        if linha and len(linha) + len(p) > largura: l.label(text=linha, icon=icone); linha, icone = "", "BLANK1" if icone != "NONE" else "NONE"
        linha += p + " "
    if linha: l.label(text=linha, icon=icone)


class _Painel:
    bl_space_type = "VIEW_3D"; bl_region_type = "UI"; bl_category = "MeshRelay"
    @staticmethod
    def largura(c): return max(24, int(c.region.width / 7.5 / c.preferences.system.ui_scale))

def botao(l, texto_, acao, icone, alvo="", **k):
    o = l.operator("meshrelay.comando", text=texto_, icon=icone, **k); o.acao, o.alvo = acao, alvo

class MR_PT_painel(_Painel, bpy.types.Panel):
    bl_label = "MeshRelay"; bl_idname = "MR_PT_painel"
    def draw(self, c):
        l = self.layout; largura = self.largura(c)
        with servidor.trava: d = dict(servidor.retorno); ativas = [o for o in servidor.ops.values() if o["estado"] not in servidor.FINAIS]
        studios = servidor.ligados()
        b = l.box().column(align=True)
        if not servidor.servidor:
            botao(b, "Conectar", "ligar", "PLAY")
        else:
            r = b.row()
            if studios: r.label(text="Conectado", icon="CHECKMARK")
            else: r.label(text="Abra o Studio e clique em Conectar", icon="SORTTIME")
            botao(r, "", "desligar", "UNLINKED")
            for chave, x in studios.items():
                alvo = chave == servidor.destino["sessao"] or len(studios) == 1
                botao(b, f"{x['jogo'][:28]}" + (" (destino)" if alvo else ""), "destino", "RADIOBUT_ON" if alvo else "RADIOBUT_OFF", chave)
                if x.get("versao") != servidor.VERSAO: texto(b, f"Versões diferentes (Studio {x.get('versao') or '?'}, Blender {servidor.VERSAO}): atualize os dois", largura, "ERROR")
        col = l.column(align=True); col.scale_y = 1.4
        col.operator("meshrelay.enviar_selecao", text="Enviar seleção", icon="EXPORT")
        botao(col, "Receber do Studio", "receive", "IMPORT")
        col = l.column(align=True)
        vivo = operacoes.modo() == "live"
        botao(col, "Live Sync ligado" if vivo else "Live Sync desligado", "auto", "RADIOBUT_ON" if vivo else "RADIOBUT_OFF", depress=vivo)
        if vivo:
            op = c.scene.blender_bridge
            col.prop(op, "escopo", text="")
            if op.escopo == "colecao": col.prop(op, "colecao", text="")
        r = col.row(align=True)
        botao(r, "Atualizar modelos", "update", "FILE_REFRESH")
        if operacoes.modo() != "manual":
            p = operacoes.estado["pausado"]; botao(r, "Retomar" if p else "Pausar", "pausar", "PLAY" if p else "PAUSE")
        for o in ativas[-3:]:
            b = l.box().column(align=True)
            r = b.row(); r.label(text=f"{o['cmd']}: {o['estado']}", icon="TIME"); botao(r, "", "cancel", "X", o["id"])
            if o["total"]: b.progress(factor=o["feito"] / o["total"], text=f"{o['feito']} de {o['total']}")
            if o["msg"]: texto(b, o["msg"], largura)
        if d["msg"] and not ativas:
            b = l.box().column(align=True); texto(b, d["msg"], largura)
            for e in d["erros"][:5]: texto(b, e, largura, "ERROR")
        avisos = operacoes.estado["avisos"] or ultimo_aviso
        if avisos:
            b = l.box().column(align=True)
            for a in avisos[:6]: texto(b, a, largura, "ERROR")
            if len(avisos) > 6: b.label(text=f"e mais {len(avisos) - 6} avisos")
        if bpy.data.filepath == "" or bpy.data.is_dirty: l.label(text="Salve o .blend: ele guarda a ligação", icon="FILE_TICK")

class _Secao(_Painel):
    bl_parent_id = "MR_PT_painel"; bl_options = {"DEFAULT_CLOSED"}

def passa(c, nome): return c.window_manager.meshrelay_busca.strip().lower() in nome.lower()

class MR_PT_modelos(_Secao, bpy.types.Panel):
    bl_label = "Modelos"; bl_idname = "MR_PT_modelos"; bl_options = set()
    def draw_header(self, c): self.layout.label(text="", icon="MESH_CUBE")
    def draw(self, c):
        l = self.layout; p = c.scene.blender_bridge
        col = l.column(align=True); col.scale_y = 1.5
        n = len(escolhidos(c))
        col.operator("meshrelay.enviar_selecao", text=f"Enviar seleção ({n})" if n else "Enviar seleção", icon="EXPORT")
        col.operator("meshrelay.enviar_colecao", text=f"Enviar coleção: {c.collection.name}", icon="OUTLINER_COLLECTION")
        if not n: l.label(text="Selecione objetos para enviar", icon="INFO")
        col = l.column(align=True)
        botao(col, "Receber do Studio", "receive", "IMPORT")
        r = col.row(); r.enabled = bool(operacoes.vinculados()); botao(r, "Atualizar vinculados", "update", "FILE_REFRESH")
        vs = operacoes.vinculados()
        if vs:
            l.prop(c.window_manager, "meshrelay_busca", text="", icon="VIEWZOOM")
            col = l.column(align=True)
            for tipo, d, _ in [v for v in vs if passa(c, v[1].name)][:20]:
                botao(col, d.name, "select", "OUTLINER_COLLECTION" if tipo == "colecao" else "OBJECT_DATA", d.name)
        else: l.label(text="Nenhum modelo vinculado ainda")
        col = l.column(align=True)
        col.prop(p, "agrupar")
        if p.agrupar: col.prop(p, "nome")
        col.prop(p, "escala")
        l.operator("meshrelay.contar", icon="VIEWZOOM")
        if ultima_conta.get("modelos"):
            b = l.box().column(align=True); u = ultima_conta
            b.label(text=f"{u['objetos']} objetos · {u['tris']} triângulos"); b.label(text=f"{u['malhas']} malhas + {u['imagens']} texturas")

class MR_PT_materiais(_Secao, bpy.types.Panel):
    bl_label = "Materiais"; bl_idname = "MR_PT_materiais"
    def draw_header(self, c): self.layout.label(text="", icon="MATERIAL")
    def draw(self, c):
        l = self.layout
        l.prop(c.scene.blender_bridge, "texturas")
        ms = operacoes.materiais(c.selected_objects or None)
        if not ms: l.label(text="Nenhum material na seleção"); return
        for m in ms[:12]:
            mat = bpy.data.materials.get(m["nome"])
            previa = mat.preview_ensure() if mat else None
            b = l.box().column(align=True)
            b.label(text=m["nome"], icon_value=previa.icon_id if previa else 0)
            b.label(text="Mapas: " + (", ".join(m["mapas"]) or "cor lisa"))
        ob = c.object
        r = l.row(); r.enabled = bool(c.mode == "OBJECT" and ob and ob.type == "MESH" and ob.active_material)
        r.operator_menu_enum("meshrelay.converter", "lado", text="Converter material ativo em textura", icon="TEXTURE")
        if not r.enabled: l.label(text="Ative uma malha com material", icon="INFO")

def rigs(c): return [o for o in c.scene.objects if o.type == "ARMATURE" and o.get("mr_rig")]

class MR_PT_rigging(_Secao, bpy.types.Panel):
    bl_label = "Rigging"; bl_idname = "MR_PT_rigging"
    def draw_header(self, c): self.layout.label(text="", icon="ARMATURE_DATA")
    def draw(self, c):
        l = self.layout
        botao(l, "Trazer rig do Studio", "rig", "ARMATURE_DATA")
        arms = rigs(c)
        if not arms: l.label(text="Nenhum rig vindo do Studio"); return
        for a in arms[:8]:
            botao(l, f"{a.name} · {len(a.data.bones)} ossos", "select", "ARMATURE_DATA", a.name)

class MR_PT_animacao(_Secao, bpy.types.Panel):
    bl_label = "Animações"; bl_idname = "MR_PT_animacao"
    def draw_header(self, c): self.layout.label(text="", icon="ACTION")
    def draw(self, c):
        l = self.layout; arms = rigs(c); ob = c.object
        acao = ob.animation_data.action if ob in arms and ob.animation_data else None
        if acao:
            fps = c.scene.render.fps / c.scene.render.fps_base; q = acao.frame_range[1] - acao.frame_range[0]
            l.label(text=f"{acao.name}: {q / fps:.2f} s a {fps:.0f} fps")
            l.prop(acao, "use_cyclic", text="Repetir (loop)")
        r = l.row(); r.enabled = bool(acao); botao(r, "Enviar animação ativa", "anim", "EXPORT")
        if not acao: l.label(text="Ative um rig do Studio com Action", icon="INFO")
        l.operator("screen.animation_play", text="Tocar / parar", icon="PLAY")

class MR_PT_sinc(_Secao, bpy.types.Panel):
    bl_label = "Sincronização"; bl_idname = "MR_PT_sinc"
    def draw_header(self, c): self.layout.label(text="", icon="UV_SYNC_SELECT")
    def draw(self, c):
        l = self.layout; col = l.column(align=True)
        r = col.row(align=True); atual = operacoes.modo()
        for m, nome in (("manual", "Manual"), ("salvar", "Ao salvar"), ("live", "Live")):
            botao(r, nome, "modo", "NONE", m, depress=atual == m)
        r = col.row(align=True)
        botao(r, "Sincronizar agora", "agora", "FILE_REFRESH")
        if atual != "manual":
            p = operacoes.estado["pausado"]; botao(r, "Retomar" if p else "Pausar", "pausar", "PLAY" if p else "PAUSE")
        pend = operacoes.pendentes()
        if pend: texto(col, "Pendentes: " + ", ".join(pend[:6]), self.largura(c), "SORTTIME")
        else: col.label(text="Nada pendente", icon="CHECKMARK")

class MR_PT_auto(_Secao, bpy.types.Panel):
    bl_label = "Automação"; bl_idname = "MR_PT_auto"
    def draw_header(self, c): self.layout.label(text="", icon="SCRIPT")
    def draw(self, c):
        l = self.layout; largura = self.largura(c)
        texto(l, "Agentes e scripts usam o comando meshrelay, só nesta máquina (127.0.0.1).", largura)
        studios = servidor.ligados()
        if not studios: l.label(text="Permissão: sem Studio conectado")
        for x in studios.values():
            l.label(text=f"{x['jogo'][:20]}: agentes {'liberados' if x.get('agentes') else 'bloqueados'}", icon="CHECKMARK" if x.get("agentes") else "LOCKED")
            if x.get("agentes"): l.label(text=f"Assets novos permitidos: {x.get('saldo', 0)}")
        texto(l, "A permissão é dada no plugin do Studio.", largura, "INFO")

class MR_PT_historico(_Secao, bpy.types.Panel):
    bl_label = "Histórico"; bl_idname = "MR_PT_historico"
    def draw_header(self, c): self.layout.label(text="", icon="TIME")
    def draw(self, c):
        l = self.layout
        with servidor.trava: ops = [dict(o) for o in servidor.ops.values() if o["estado"] in servidor.FINAIS]
        if not ops: l.label(text="Nada nesta sessão do Blender"); return
        for o in reversed(ops[-12:]):
            b = l.box().column(align=True)
            b.label(text=f"{time.strftime('%H:%M', time.localtime(o['criada']))} {o['cmd']} · {o['origem']}",
                    icon={"ok": "CHECKMARK", "erro": "ERROR"}.get(o["estado"], "CANCEL"))
            if o["msg"]: texto(b, o["msg"], self.largura(c))


def passo():
    """Fila de operações, sincronização automática e redesenho do painel."""
    if not servidor.servidor and not bpy.app.background and not conexao["manual"] and time.time() - conexao["tentou"] > 5:
        conexao["tentou"] = time.time()          # porta ocupada por outro Blender: assume quando ele fechar
        _ligar_no_inicio()
    if servidor.servidor:
        operacoes.passo()
        if bpy.context.window_manager:
            for w in bpy.context.window_manager.windows:
                for a in w.screen.areas:
                    if a.type == "VIEW_3D":
                        for r in a.regions:
                            if r.type == "UI": r.tag_redraw()
    return 0.5

@bpy.app.handlers.persistent
def ao_carregar(*_):
    servidor.limpar(); operacoes._sujos.clear(); operacoes._assinatura.clear(); operacoes._enviadas.clear(); operacoes._pendentes.clear(); operacoes._vazios.clear()
    operacoes.estado.update(auto_sessao=False, pausado=False, salvou=False, avisos=[], modo="manual", olhar=0.0, por="usuario", esperar=0.0)
    cena = bpy.context.scene
    try: operacoes._assinatura.update(json.loads(cena.get("bb_sinc") or "{}"))
    except ValueError: pass
    m = cena.get("bb_modo")
    if m == "salvar": operacoes.estado["modo"] = m
    # "live" só volta se foi ligado à mão neste computador para este arquivo; o .blend sozinho não liga nada
    if bpy.data.filepath and memoria.obter("live", bpy.data.filepath):
        operacoes.estado.update(auto_sessao=True, modo="live", olhar=1.0)
        operacoes.marcar_sujos()
    if cena.get("bb_destino"): servidor.destino.update(jogo=str(cena["bb_destino"]))

conexao = {"manual": False, "tentou": 0.0}

def _ligar_no_inicio():
    try: servidor.ligar(); ultimo_aviso.clear()
    except OSError: ultimo_aviso[:] = [f"Porta {servidor.PORTA} ocupada por outro programa (outro Blender?)"]

classes = (BBOpcoes, MR_OT_selecao, MR_OT_colecao, MR_OT_contar, MR_OT_converter, MR_OT_comando, MR_PT_painel, MR_PT_modelos, MR_PT_materiais, MR_PT_rigging, MR_PT_animacao,
           MR_PT_sinc, MR_PT_auto, MR_PT_historico)
def _tirar_antigo():
    """O complemento antigo (Blender Bridge 3.0) usa a mesma porta e as mesmas propriedades: desliga antes."""
    import addon_utils
    if "blender_bridge" in bpy.context.preferences.addons: addon_utils.disable("blender_bridge", default_set=True)

def register():
    _tirar_antigo()
    for k in classes: bpy.utils.register_class(k)
    bpy.types.Scene.blender_bridge = bpy.props.PointerProperty(type=BBOpcoes)
    bpy.types.WindowManager.meshrelay_busca = bpy.props.StringProperty(name="Buscar", options={"TEXTEDIT_UPDATE"})
    bpy.app.handlers.depsgraph_update_post.append(operacoes.ao_mudar)
    bpy.app.handlers.load_post.append(ao_carregar)
    bpy.app.handlers.save_post.append(operacoes.ao_salvar)
    bpy.app.handlers.save_pre.append(operacoes.antes_de_salvar)
    bpy.app.timers.register(passo, persistent=True)
    conexao["manual"] = bool(memoria.obter("blender", "desligado"))      # desconectar de propósito vale após reiniciar
    if not bpy.app.background and not conexao["manual"]: _ligar_no_inicio()          # assim um agente encontra o Blender sem clique
def unregister():
    if bpy.app.timers.is_registered(passo): bpy.app.timers.unregister(passo)
    for lista, f in ((bpy.app.handlers.depsgraph_update_post, operacoes.ao_mudar), (bpy.app.handlers.load_post, ao_carregar),
                     (bpy.app.handlers.save_post, operacoes.ao_salvar), (bpy.app.handlers.save_pre, operacoes.antes_de_salvar)):
        if f in lista: lista.remove(f)
    servidor.desligar()
    del bpy.types.Scene.blender_bridge
    del bpy.types.WindowManager.meshrelay_busca
    for k in reversed(classes): bpy.utils.unregister_class(k)
