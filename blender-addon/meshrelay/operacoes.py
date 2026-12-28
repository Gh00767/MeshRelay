"""Executa, na thread principal do Blender, o que precisa da cena: envios, listagem, recebimento e sincronização automática."""
import hashlib, json, re, time
import bpy
from . import animacao, cozinhar, imagens, leitura, memoria, receber, servidor

estado = {"auto_sessao": False, "modo": "manual", "pausado": False, "salvou": False, "avisos": [], "conta": {},
          "olhar": 0.0, "por": "usuario", "esperar": 0.0}
ESPERA = 0.5                       # debounce do live
_sujos = {}                        # uid -> hora da última mudança
_assinatura = {}                   # uid -> estado confirmado pelo Studio
_enviadas = {}                     # operação -> {uid: estado} ainda sem confirmação
_pendentes = set()                 # uids com mudança não confirmada
_vazios = set()                    # session_uid de candidatos que não geram nenhuma peça


def vinculados():
    """Raízes que já foram enviadas: [(tipo, datablock, opções)]."""
    r = []
    for tipo, todos in (("objeto", bpy.data.objects), ("colecao", bpy.data.collections)):
        for d in todos:
            if d.get("bb_envio") and d.users:
                try: op = json.loads(d["bb_envio"])
                except ValueError: continue
                if op.get("uid") == d.get("bb_id"): r.append((tipo, d, op))   # cópia tem outro id e não conta
    return r


def marcar_envio(novo, objetos, colecao, op):
    enviados = raizes(novo)
    for d in ([colecao] if colecao else objetos):
        if d.get("bb_id") in enviados:
            e = {"uid": d["bb_id"], "escala": op.get("escala", 1.0), "texturas": op.get("texturas", True)}
            if op.get("agrupar"): e["grupo"] = op["agrupar"]
            v = json.dumps(e)
            if d.get("bb_envio") != v: d["bb_envio"] = v


def raizes(novo):
    """Ids do que foi escolhido: os nós de topo ou, num envio agrupado, os filhos do grupo."""
    return {f["uid"] for n in novo["corpo"]["nos"] for f in (n["filhos"] if n["tipo"] == "grupo" else [n])}


def _combina(o, visiveis):
    """O objeto (raiz) pode virar um Model sozinho? Câmeras, luzes, auxiliares e referências ficam de fora."""
    if o.library or o.hide_render or o.display_type in {"WIRE", "BOUNDS"} or o not in visiveis: return False
    if o.type in leitura.VIRA_MALHA: return True
    if o.type != "EMPTY": return False
    return bool(o.instance_type == "COLLECTION" and o.instance_collection) or any(f.type in leitura.VIRA_MALHA for f in o.children_recursive)


def candidatos():
    """Raízes compatíveis que ainda não foram enviadas, dentro do escopo escolhido."""
    cena = bpy.context.scene; op = cena.blender_bridge; camada = bpy.context.view_layer
    visiveis = {o for o in camada.objects if o.visible_get(view_layer=camada)}
    if op.escopo == "selecao": base = [o for o in visiveis if o.select_get()]
    elif op.escopo == "colecao": base = list(op.colecao.all_objects) if op.colecao else []
    else: base = list(cena.objects)
    lig = vinculados()
    ja = {d for t, d, _ in lig if t == "objeto"}
    for t, d, _ in lig:
        if t == "colecao": ja |= set(d.all_objects)
    formas = {b.custom_shape for o in cena.objects if o.type == "ARMATURE" and o.pose for b in o.pose.bones if b.custom_shape}
    r = []
    for o in base:
        while o.parent: o = o.parent
        if o in ja or o in formas or o in r or o.session_uid in _vazios or not _combina(o, visiveis): continue
        r.append(o)
    return r


def criar_novos(forcado=False):
    """Live: marca como vinculado todo modelo compatível recém-criado; o envio sai no mesmo lote das mudanças."""
    if not forcado and (not estado["olhar"] or time.time() - estado["olhar"] < ESPERA): return
    c = bpy.context
    if c.mode != "OBJECT" or (c.screen and c.screen.is_animation_playing): return
    estado["olhar"] = 0.0
    novos = candidatos()
    if not novos: return
    leitura.identificar()
    op = c.scene.blender_bridge
    for d in novos:
        e = {"uid": d["bb_id"], "escala": round(op.escala, 6), "texturas": op.texturas}
        if not montar([d], escala=e["escala"], texturas=e["texturas"])[0]["corpo"]["nos"]:
            _vazios.add(d.session_uid); continue
        if d["bb_id"] not in _assinatura: e["novo"] = True      # já confirmado antes (Ctrl+Z da marca): só atualiza
        d["bb_envio"] = json.dumps(e)
        _sujos[d["bb_id"]] = 0


def apagados():
    """Ids que vieram do Studio e não existem mais neste arquivo."""
    vindos = set(bpy.context.scene.get("bb_recebidos", "").split())
    return sorted(vindos - {d.get("bb_id") for d in [*bpy.data.objects, *bpy.data.collections]})


def montar(objetos=(), colecao=None, modo="", origem="usuario", **op):
    novo, avisos = leitura.montar(objetos, colecao, **op)
    novo["corpo"]["op"] = {"modo": modo, "origem": origem}
    novo["corpo"]["apagados"] = apagados()
    txt = json.dumps(novo["corpo"], separators=(",", ":"))
    novo["dados"]["lote"] = txt; novo["blocos"] = leitura.blocos(txt)
    return novo, avisos


def enviar(objetos=(), colecao=None, modo="", origem="usuario", operacao=None, **op):
    novo, avisos = montar(objetos, colecao, modo, origem, **op)
    estado["avisos"] = avisos
    o = operacao or servidor.nova("send", origem=origem)
    if not novo["corpo"]["nos"]:
        servidor.mudar(o["id"], estado="erro", msg="nada para enviar: escolha objetos com malha visíveis", avisos=avisos)
        return novo["resumo"], avisos + ["nada para enviar: escolha objetos com malha visíveis"], o["id"]
    if not servidor.publicar(novo, o["id"]):
        servidor.mudar(o["id"], estado="erro", msg="o Studio ainda está importando o envio anterior")
        raise RuntimeError("O Studio ainda está importando o envio anterior")
    estado["conta"] = novo["resumo"]
    servidor.mudar(o["id"], estado="aguardando", msg="esperando o Studio", avisos=avisos, resultado={"resumo": novo["resumo"]})
    marcar_envio(novo, objetos, colecao, op)
    acompanhar(o["id"], novo)
    return novo["resumo"], avisos, o["id"]


def acompanhar(i, novo):
    """Envio pedido à mão: quando o Studio confirmar, o que foi enviado deixa de estar pendente."""
    uids = raizes(novo)
    _enviadas[i] = {d["bb_id"]: _assinar_um(t, d, o) for t, d, o in vinculados() if d["bb_id"] in uids}


def escolher(args):
    """objetos/coleção pedidos pelo comando; sem nada, a seleção da cena."""
    if args.get("collection"):
        c = bpy.data.collections.get(args["collection"])
        if not c: raise ValueError(f"coleção '{args['collection']}' não existe")
        return (), c
    if args.get("objects"):
        faltam = [n for n in args["objects"] if n not in bpy.data.objects]
        if faltam: raise ValueError("objetos não encontrados: " + ", ".join(faltam))
        return [bpy.data.objects[n] for n in args["objects"]], None
    sel = [o for o in bpy.context.view_layer.objects if o.select_get() and (o.type in leitura.VIRA_MALHA or o.type == "EMPTY")]
    if not sel: raise ValueError("nada selecionado: use --objects ou --collection")
    return sel, None


def listar():
    lig = {d.name: t for t, d, _ in vinculados()}
    return {"arquivo": bpy.data.filepath, "objetos": [{"nome": o.name, "tipo": o.type, "colecoes": [c.name for c in o.users_collection],
                "vinculado": o.name in lig, "auto": bool(o.get("bb_auto"))} for o in bpy.context.scene.objects][:2000],
            "colecoes": [{"nome": c.name, "objetos": len(c.all_objects), "vinculado": lig.get(c.name) == "colecao", "auto": bool(c.get("bb_auto"))} for c in bpy.data.collections]}


def atualizar(origem, operacao=None, so=None):
    """Reenvia os modelos vinculados, sem criar de novo o que foi apagado no Studio."""
    todos = vinculados()
    vs = [v for v in todos if so is None or v[1].get("bb_id") in so]
    nomes = {v[2].get("grupo") for v in vs} - {None}
    vs += [v for v in todos if v[2].get("grupo") in nomes and v not in vs]   # grupo vai inteiro, senão perde membros
    if not vs: raise ValueError("nenhum modelo vinculado ainda: envie um primeiro")
    cols = [v for v in vs if v[0] == "colecao"]
    obs = [v for v in vs if v[0] == "objeto"]
    lotes = [((), d, o) for _, d, o in cols]
    grupos = {}
    for _, d, o in obs: grupos.setdefault((o.get("escala", 1.0), o.get("texturas", True), o.get("grupo", "")), []).append(d)
    for (esc, tex, nome), ds in grupos.items(): lotes.append((ds, None, {"escala": esc, "texturas": tex, "grupo": nome}))
    total = {"corpo": None}
    for objetos, col, o in lotes:
        novo, avisos = montar(objetos, col, "atualizar", origem, escala=o.get("escala", 1.0), texturas=o.get("texturas", True), agrupar=o.get("grupo", ""))
        estado["avisos"] = avisos
        if total["corpo"] is None: total, av = novo, avisos
        else:
            a, b = total["corpo"], novo["corpo"]
            for n in b["nos"]:
                igual = next((x for x in a["nos"] if x["uid"] == n["uid"]), None)   # mesmo grupo em outra escala
                if igual: igual["filhos"] += n["filhos"]
                else: a["nos"].append(n)
            for k in ("malhas", "imagens", "materiais"): a[k].update(b[k])
            a["presentes"] = sorted(set(a["presentes"]) & set(b["presentes"]))
            total["dados"].update(novo["dados"]); av += avisos
    enviados = set()
    def ver(n): enviados.add(n["uid"]); [ver(f) for f in n["filhos"]]
    for n in total["corpo"]["nos"]: ver(n)
    total["corpo"]["presentes"] = [u for u in total["corpo"]["presentes"] if u not in enviados]
    # só estes podem ser criados num lote de atualização; o resto que foi apagado no Studio continua apagado
    total["corpo"]["op"]["novos"] = sorted(d["bb_id"] for _, d, o in vs if o.get("novo") and d["bb_id"] in enviados)
    total["corpo"]["op"]["por"] = estado["por"]
    txt = json.dumps(total["corpo"], separators=(",", ":")); total["dados"]["lote"] = txt; total["blocos"] = leitura.blocos(txt)
    total["resumo"] = {"modelos": len(total["corpo"]["nos"]), "objetos": sum(leitura.contar(n) for n in total["corpo"]["nos"]), "malhas": len(total["corpo"]["malhas"]),
                       "imagens": len(total["corpo"]["imagens"]), "tris": sum(m["tris"] for m in total["corpo"]["malhas"].values()), "nomes": [n["nome"] for n in total["corpo"]["nos"]][:40]}
    o = operacao or servidor.nova("update", origem=origem)
    if not total["corpo"]["nos"]: servidor.mudar(o["id"], estado="erro", msg="nada para atualizar"); return o["id"]
    if not servidor.publicar(total, o["id"]):
        if operacao: servidor.mudar(o["id"], estado="erro", msg="o Studio está ocupado")
        raise RuntimeError("O Studio ainda está importando o envio anterior")
    servidor.mudar(o["id"], estado="aguardando", msg="esperando o Studio", avisos=av, resultado={"resumo": total["resumo"]})
    if origem != "auto": acompanhar(o["id"], total)
    return o["id"]


MODOS = ("manual", "salvar", "live")


def modo():
    return "live" if estado["auto_sessao"] else estado["modo"]


def lembrar_live():
    if bpy.data.filepath: memoria.gravar("live", bpy.data.filepath, modo() == "live")


def definir_modo(novo, por="usuario"):
    if novo not in MODOS: raise ValueError("modo deve ser manual, salvar ou live")
    estado.update(auto_sessao=novo == "live", modo=novo, pausado=False)
    bpy.context.scene["bb_modo"] = novo
    estado["por"] = por
    if novo != "manual": assinar(so_novas=True)
    if novo == "live": _vazios.clear(); estado["olhar"] = 1.0
    if por == "usuario": lembrar_live()      # só o que a pessoa ligou no painel volta sozinho


def pausar(sim=True):
    estado["pausado"] = sim
    if not sim: estado["olhar"] = 1.0; marcar_sujos()          # o que mudou durante a pausa sai num lote só


def sincronizados():
    """Raízes que entram na sincronização automática."""
    geral = modo() in ("live", "salvar")
    return {d["bb_id"]: (t, d, o) for t, d, o in vinculados() if geral or d.get("bb_auto")}


def sincronizar(args, por="usuario"):
    ligar = args.get("on", True)
    if args.get("mode"): definir_modo(args["mode"], por)
    elif args.get("collection") or args.get("objects"):
        objetos, col = escolher(args)
        for d in ([col] if col else objetos): d["bb_auto"] = ligar
        if ligar: assinar(so_novas=True)
    elif args.get("pause") is not None: pausar(bool(args["pause"]))
    elif args.get("now"): sincronizar_agora()
    else: definir_modo("live" if ligar else "manual", por)
    return {"sessao": estado["auto_sessao"], "modo": modo(), "pausado": estado["pausado"], "pendentes": pendentes(),
            "vinculados": [{"nome": d.name, "auto": estado["auto_sessao"] or bool(d.get("bb_auto"))} for _, d, _ in vinculados()]}


def materiais(objetos=None):
    """Materiais em uso na cena (ou nos objetos dados), com os mapas que cada um tem."""
    r = {}
    for ob in (objetos if objetos is not None else bpy.context.scene.objects):
        for i, s in enumerate(getattr(ob, "material_slots", ())):
            m = s.material
            if not m: continue
            d = r.get(m.name)
            if not d:
                p = imagens.principled(m)
                mapas = [n for n, soq, _ in cozinhar.PASSOS if p and soq in p.inputs and p.inputs[soq].is_linked]
                d = r[m.name] = {"nome": m.name, "mapas": mapas, "objeto": ob.name, "slot": i, "usos": 0}
            d["usos"] += 1
    return list(r.values())


def assar(args):
    """bake --objects X [--material M] [--size 256|512|1024]: material procedural -> imagens."""
    nomes, lado = args.get("objects") or [], int(args.get("size", 512))
    if lado not in (256, 512, 1024): raise ValueError("tamanho: 256, 512 ou 1024")
    obs = [bpy.data.objects.get(n) for n in nomes]
    if not obs or None in obs: raise ValueError("informe objetos existentes em --objects")
    feitos = []
    for ob in obs:
        for i, s in enumerate(ob.material_slots):
            if s.material and args.get("material") in (None, s.material.name): feitos.append(cozinhar.converter(ob, i, lado).name)
    if not feitos: raise ValueError("nenhum material para converter nesses objetos")
    return {"criados": feitos}


def executar(o):
    cmd, args = o["cmd"], o["args"]
    if cmd == "list": servidor.mudar(o["id"], estado="ok", resultado=listar())
    elif cmd == "materials": servidor.mudar(o["id"], estado="ok", resultado=materiais())
    elif cmd == "bake": servidor.mudar(o["id"], estado="ok", resultado=assar(args))
    elif cmd == "pending": servidor.mudar(o["id"], estado="ok", resultado={"modo": modo(), "pausado": estado["pausado"], "pendentes": pendentes()})
    elif cmd == "sync": servidor.mudar(o["id"], estado="ok", resultado=sincronizar(args, o["origem"]))
    elif cmd == "send":
        objetos, col = escolher(args)
        enviar(objetos, col, origem=o["origem"], operacao=o, escala=float(args.get("scale", 1)),
               texturas=args.get("textures", True), agrupar=str(args.get("group", "")))
    elif cmd == "update": atualizar(o["origem"], o)
    elif cmd in ("receive", "models", "rig", "anim"):
        s = servidor.alvo(o)
        if cmd == "anim": args = dict(args, animacao=animacao.amostrar(animacao.rig_alvo(args.get("rig", "")), args.get("action", "")))
        o["args"] = args
        servidor.mudar(o["id"], estado="studio", alvo=s, msg="esperando o Studio")


# ---------- sincronização automática ----------
def raiz_de(ob, lig):
    """uid das raízes vinculadas que contêm o objeto."""
    r = set()
    p = ob
    while p:
        if p.get("bb_id") in lig and lig[p["bb_id"]][0] == "objeto": r.add(p["bb_id"])
        p = p.parent
    for uid, (t, d) in lig.items():
        if t == "colecao" and ob.name in d.all_objects: r.add(uid)
    return r


def _assinar_um(t, d, o):
    novo, _ = montar((() if t == "colecao" else [d]), d if t == "colecao" else None, "atualizar", "auto", escala=o.get("escala", 1.0), texturas=o.get("texturas", True))
    return hashlib.sha1(json.dumps([novo["corpo"]["nos"], novo["corpo"]["materiais"]], sort_keys=True).encode()).hexdigest()


def assinar(so_novas=False):
    """Guarda como confirmado o estado atual das raízes vinculadas, para comparar a próxima mudança."""
    for t, d, o in vinculados():
        if o.get("novo"): continue          # ainda não existe no Studio
        if not so_novas or d["bb_id"] not in _assinatura: _assinatura[d["bb_id"]] = _assinar_um(t, d, o)


def marcar_sujos():
    agora = time.time()
    for uid in sincronizados(): _sujos[uid] = agora


def _usam(d, lig):
    """Raízes afetadas por um datablock: só quem usa a malha ou o material; o resto confere todas."""
    if isinstance(d, (bpy.types.Mesh, bpy.types.Curve)): usa = lambda o: o.data == d
    elif isinstance(d, bpy.types.Material): usa = lambda o: any(s.material == d for s in o.material_slots)
    else: return set(lig)
    r = set()
    for uid, (t, raiz, _) in lig.items():
        obs = raiz.all_objects if t == "colecao" else [raiz, *raiz.children_recursive]
        if any(usa(o) or (o.instance_collection and any(usa(x) for x in o.instance_collection.all_objects)) for o in obs): r.add(uid)
    return r


@bpy.app.handlers.persistent
def ao_mudar(cena, dg):
    agora = time.time()
    if modo() == "live":
        estado["olhar"] = agora
        for u in dg.updates: _vazios.discard(getattr(u.id.original, "session_uid", None))
    lig = sincronizados()
    if not lig: return
    for u in dg.updates:
        d = u.id.original
        if isinstance(d, bpy.types.Object): afetados = raiz_de(d, {k: v[:2] for k, v in lig.items()})
        elif isinstance(d, bpy.types.Scene): continue
        else: afetados = _usam(d, lig)
        for uid in afetados: _sujos[uid] = agora


@bpy.app.handlers.persistent
def ao_salvar(*_):
    if modo() == "live" and estado["por"] == "usuario": lembrar_live()
    if modo() == "salvar": marcar_sujos(); estado["salvou"] = True


@bpy.app.handlers.persistent
def antes_de_salvar(*_):
    # o que ainda não foi confirmado pelo Studio continua pendente depois de reabrir o arquivo
    bpy.context.scene["bb_sinc"] = json.dumps(_assinatura)


def pendentes():
    """Nomes dos modelos com mudança ainda não confirmada."""
    return sorted(d.name for uid, (t, d, o) in ((v[1]["bb_id"], v) for v in vinculados()) if uid in _pendentes)


def confirmar():
    """A assinatura só avança quando o Studio termina a operação com sucesso."""
    for i, assinaturas in list(_enviadas.items()):
        o = servidor.ops.get(i)
        if o and o["estado"] not in servidor.FINAIS: continue
        del _enviadas[i]
        if o and o["estado"] == "ok":          # avisos não impedem: erro de verdade termina em "erro"
            _assinatura.update(assinaturas)
            _pendentes.difference_update(assinaturas)
            for _, d, op in vinculados():
                if op.get("novo") and d["bb_id"] in assinaturas: op.pop("novo"); d["bb_envio"] = json.dumps(op)
            jogo = servidor.destino["jogo"]
            if jogo and not re.fullmatch(r"Place\d*", jogo): bpy.context.scene["bb_destino"] = jogo
        elif not o or o.get("conexao"):        # caiu a conexão ou expirou: volta para a fila (recusa e cancelamento não)
            for uid in assinaturas: _sujos[uid] = time.time()


def sincronizar_agora(so=None):
    """Envia já o que mudou (ou as raízes pedidas)."""
    if modo() == "live": criar_novos(forcado=True)
    uids = set(so) if so else set(sincronizados())
    for uid in uids: _sujos[uid] = 0
    auto(forcado=True)


def auto(forcado=False):
    """Envia o que mudou desde a última confirmação: live (debounce curto), ao salvar, ou a pedido."""
    confirmar()
    if modo() == "live" and not estado["pausado"]: criar_novos()
    if not forcado:
        if estado["pausado"] or not _sujos or time.time() < estado["esperar"]: return
        if modo() == "salvar" and not estado["salvou"]:
            if not any(d.get("bb_auto") for _, d, _ in vinculados()): return
        if time.time() - max(_sujos.values()) < ESPERA: return
    c = bpy.context
    if c.mode != "OBJECT" or (c.screen and c.screen.is_animation_playing) or servidor.ocupado_por(): return
    uids = set(_sujos) | _pendentes; sujos = dict(_sujos); _sujos.clear(); estado["salvou"] = False
    agora = {}
    for t, d, o in vinculados():
        uid = d["bb_id"]
        if uid not in uids: continue
        a = _assinar_um(t, d, o)
        if _assinatura.get(uid) == a: _pendentes.discard(uid)
        else: agora[uid] = a; _pendentes.add(uid)
    # nada novo desde o lote que já está na fila: não reenvia
    if not agora or any(all(e.get(u) == a for u, a in agora.items()) for e in _enviadas.values()): return
    try: i = atualizar("auto", so=set(agora))
    except Exception:
        _sujos.update(sujos); estado["esperar"] = time.time() + 5      # tenta de novo, sem martelar
        raise
    _enviadas[i] = agora


def passo():
    """Uma volta da fila. O timer chama; em modo sem janela, quem usa o complemento chama."""
    servidor.expirar()
    servidor.sinc.update(modo=modo(), pausado=estado["pausado"], pendentes=len(_pendentes))
    with servidor.trava:
        pend = [o for o in servidor.ops.values() if o["estado"] in ("fila", "montar")]
    for o in pend[:1]:
        try:
            if o["estado"] == "montar" and o["cmd"] == "rig":
                r = animacao.criar_rig(o["resultado"], float(o["args"].get("scale", 1)))
                servidor.mudar(o["id"], estado="ok", resultado=r, msg=f"{r['rig']}: {r['ossos']} ossos")
            elif o["estado"] == "montar": receber.concluir(o)
            elif o["estado"] == "fila": executar(o)
        except Exception as e:
            servidor.mudar(o["id"], estado="erro", msg=str(e)[:300])
    try: auto()
    except Exception as e: estado["avisos"] = [f"sincronização automática: {e}"]
