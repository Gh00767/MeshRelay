"""Lê objetos e coleções do Blender e monta o pacote de envio (protocolo 2). Nada na cena é alterado, só o ID de cada item."""
import hashlib, json, re, time, uuid
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from . import imagens

FORMATO = 2
BLOCO = 900_000          # múltiplo de 4: cada bloco de imagem em base64 decodifica sozinho
MAX_TRI = 18000
VIRA_MALHA = {"MESH", "CURVE", "SURFACE", "FONT", "META"}
EIXOS = Matrix(((-1, 0, 0), (0, 0, 1), (0, 1, 0)))       # Blender (x, y, z) -> Roblox (-x, z, y)
EIXOS_NP = np.array(EIXOS)
ESPACO = uuid.UUID("5b1f6f0e-6c1b-4a53-9c1c-2a1f0d6b7e10")

# ---------- identidade ----------
_sessao = {}             # session_uid -> id: sobrevive ao Ctrl+Z

def _gravar(dono, uid):
    _sessao[dono.session_uid] = uid
    try:
        if dono.get("bb_id") != uid or dono.get("bb_nome") != dono.name: dono["bb_id"], dono["bb_nome"] = uid, dono.name
    except (TypeError, AttributeError, RuntimeError): pass

def derivado(*partes): return uuid.uuid5(ESPACO, "|".join(partes)).hex

def identificar():
    """Garante um ID único por objeto e coleção. Numa cópia, quem fica com o ID é o original."""
    ids = {}
    for tipo, todos in (("o", bpy.data.objects), ("c", bpy.data.collections)):
        grupos = {}
        for d in todos:
            if d.library: ids[d.session_uid] = derivado(d.library.filepath, tipo, d.name); continue
            uid = d.get("bb_id") or _sessao.get(d.session_uid)
            if isinstance(uid, str) and re.fullmatch(r"[0-9a-f]{32}", uid): grupos.setdefault(uid, []).append(d)
            else: _gravar(d, uuid.uuid4().hex)
            ids[d.session_uid] = _sessao.get(d.session_uid)
        for uid, ds in grupos.items():
            certo = min(ds, key=lambda d: (_sessao.get(d.session_uid) != uid, d.get("bb_nome") != d.name, d.session_uid))
            for d in ds:
                _gravar(d, uid if d == certo else uuid.uuid4().hex)
                ids[d.session_uid] = _sessao[d.session_uid]
    return ids


# ---------- geometria ----------
def cf(loc, rot):
    """12 números de um CFrame do Roblox."""
    r = EIXOS @ rot.to_matrix() @ EIXOS.transposed(); p = EIXOS @ loc
    return [round(q, 5) for q in p] + [round(r[i][j], 6) for i in range(3) for j in range(3)]


class Leitor:
    def __init__(self, dg, op):
        self.dg, self.op, self.avisos = dg, op, set()
        self.imgs = imagens.Imagens(self.avisos)
        self.malhas, self.materiais, self.dados = {}, {}, {}
        self.ids = identificar()
        self._mat, self._geo = {}, {}
        self.enviados = set()

    def aviso(self, t): self.avisos.add(t)

    def material(self, mat):
        k = mat.session_uid if mat else 0
        if k not in self._mat: self._mat[k] = imagens.material(mat, self.imgs, self.op["texturas"], self.avisos)
        return self._mat[k]

    def _guardar_material(self, m, cor):
        d = {k: m[k] for k in ("transp", "material", "refl", "mapas", "tinta", "alfa", "pixel", "emisCor", "emisForca") if m.get(k)}
        d["cor"] = [int(q) for q in cor]
        h = hashlib.sha1(json.dumps(d, sort_keys=True).encode()).hexdigest()[:16]
        self.materiais[h] = d
        return h

    def geometria(self, ob, assar):
        """Peças do objeto no espaço local (com 'assar' aplicado). Resultado reaproveitado por cópias da mesma malha."""
        ev = ob.evaluated_get(self.dg)
        try: me = ev.to_mesh()
        except RuntimeError: me = None
        if not me: return []
        try:
            me.calc_loop_triangles()
            T = len(me.loop_triangles)
            if not T: return []
            def ler(col, campo, n, tipo): a = np.empty(len(col) * n, tipo); col.foreach_get(campo, a); return a.reshape(-1, n) if n > 1 else a
            vs = ler(me.vertices, "co", 3, np.float32).astype(np.float64)
            tv, tl = ler(me.loop_triangles, "vertices", 3, np.int32), ler(me.loop_triangles, "loops", 3, np.int32)
            tm, tp = ler(me.loop_triangles, "material_index", 1, np.int32), ler(me.loop_triangles, "polygon_index", 1, np.int32)
            nl = ler(me.corner_normals, "vector", 3, np.float32).astype(np.float64)
            liso = ler(me.polygons, "use_smooth", 1, np.bool_)[tp]
            aresta = ler(me.loops, "edge_index", 1, np.int32)
            aberta = bool((np.bincount(aresta, minlength=len(me.edges)) == 1).any())
            m3 = EIXOS_NP @ np.array(assar)
            vs = vs @ m3.T
            nl = nl @ np.linalg.inv(m3)
            nl /= np.maximum(np.linalg.norm(nl, axis=1, keepdims=True), 1e-9)
            if np.linalg.det(m3) < 0: tv, tl = tv[:, ::-1], tl[:, ::-1]
            # triângulos sem área não entram
            a, b, c = vs[tv[:, 0]], vs[tv[:, 1]], vs[tv[:, 2]]
            tam = max(float(np.ptp(vs, axis=0).max()), 1e-9)
            vale = np.linalg.norm(np.cross(b - a, c - a), axis=1) > 1e-10 * tam * tam
            slots = [s.material for s in ob.material_slots] or [None]
            tm = np.clip(tm, 0, len(slots) - 1)
            # materiais sem textura com o mesmo acabamento dividem uma peça só (menos assets)
            grupos = {}
            for s in np.unique(tm[vale]):
                m = self.material(slots[s])
                k = ("t", int(s)) if m["mapas"] else ("l", m["material"], m["transp"], m["refl"])
                grupos.setdefault(k, []).append(int(s))
            pecas = []
            for k, ss in grupos.items():
                sel = np.nonzero(vale & np.isin(tm, ss))[0]
                m = self.material(slots[ss[0]])
                cores = None if m["mapas"] else self._cores(me, ob, slots, ss, tm[sel], tv[sel], tl[sel])
                uv = self._uv(me, ob, m["uv"]) if m["mapas"] else None
                culling = slots[ss[0]] is not None and slots[ss[0]].use_backface_culling
                for i in range(0, len(sel), MAX_TRI):
                    q = sel[i:i + MAX_TRI]; w = slice(i, i + MAX_TRI)
                    p = self._peca(vs, tv[q], tl[q], nl if liso[q].any() else None, cores[w] if cores is not None else None, uv)
                    p.update(chave=f"s{ss[0]}" + (f".{i // MAX_TRI}" if i else ""), mat=self._guardar_material(m, p.pop("cor") or m["cor"]))
                    if aberta and not culling: p["dupla"] = True
                    pecas.append(p)
            return pecas
        finally: ev.to_mesh_clear()

    def _cores(self, me, ob, slots, ss, tm, tv, tl):
        r = np.empty((len(tm), 3), np.int32)
        for s in ss:
            m = self.material(slots[s]); q = tm == s
            attr = None
            if m["vertice"] is not None:
                attr = me.color_attributes.get(m["vertice"]) if m["vertice"] else me.color_attributes.active_color
                if m["vertice"] and not attr: self.aviso(f"{ob.name}: não tem a cor de vértice '{m['vertice']}'")
            if attr:
                a = np.empty(len(attr.data) * 4, np.float32); attr.data.foreach_get("color_srgb", a); a = a.reshape(-1, 4)[:, :3]
                r[q] = np.clip(np.round(a[(tl if attr.domain == "CORNER" else tv)[q]].mean(1) * 255), 0, 255)
            else: r[q] = m["cor"]
        return r

    def _uv(self, me, ob, info):
        camada = me.uv_layers.get(info[0]) if info[0] else next((u for u in me.uv_layers if u.active_render), None)
        if not camada:
            self.aviso(f"{ob.name}: não tem UV; a textura não vai aparecer certa"); return np.zeros((len(me.loops), 2))
        u = np.empty(len(me.loops) * 2, np.float32); camada.uv.foreach_get("vector", u); u = u.reshape(-1, 2).astype(np.float64)
        a, b, c, d, tx, ty = info[1:]
        x = u[:, 0] * a + u[:, 1] * b + tx; y = u[:, 0] * c + u[:, 1] * d + ty
        return np.stack([x, 1 - y], 1)

    def _peca(self, vs, tv, tl, nl, cores, uv):
        usados, f = np.unique(tv, return_inverse=True); v = vs[usados]
        mn, mx = v.min(0), v.max(0); meio, tam = (mn + mx) / 2, mx - mn
        # malha sempre em caixa 10x10x10: o tamanho vai na peça, não no asset (toda parede reta divide a mesma malha)
        fino = tam < 1e-4 * max(tam.max(), 1e-9); k = np.where(fino, 1, 10 / np.where(fino, 1, tam))
        corpo = {"formato": FORMATO, "v": np.round((v - meio) * k, 4).ravel().tolist(), "f": f.ravel().tolist()}
        if nl is None:
            v = (v - meio) * k
            a, b, c = v[f.reshape(-1, 3)[:, 0]], v[f.reshape(-1, 3)[:, 1]], v[f.reshape(-1, 3)[:, 2]]
            n = np.cross(b - a, c - a); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-30)
            n, i = np.unique(np.round(n, 3) + 0., axis=0, return_inverse=True); i = np.repeat(i.ravel(), 3)
        else:
            nn = nl[tl.ravel()] / k; nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-30)
            n, i = np.unique(np.round(nn, 3) + 0., axis=0, return_inverse=True)
        corpo["n"], corpo["fn"] = n.ravel().tolist(), i.ravel().tolist()
        cor, qtd = None, 0
        if cores is not None:
            c, i = np.unique(cores, axis=0, return_inverse=True); qtd = len(c)
            if qtd == 1: cor = c[0].tolist()              # uma cor só: vai na peça, e trocar a cor não cria asset
            else: corpo["c"], corpo["fc"] = c.tolist(), i.ravel().tolist(); cor = list(imagens.PALETA_PADRAO)
        if uv is not None:
            u, i = np.unique(np.round(uv[tl.ravel()], 5) + 0., axis=0, return_inverse=True)
            corpo["u"], corpo["fu"] = u.ravel().tolist(), i.ravel().tolist()
        txt = json.dumps(corpo, separators=(",", ":"))
        h = "m" + hashlib.sha1(txt.encode()).hexdigest()
        self.malhas[h] = {"tris": len(tv), "cores": qtd if qtd > 1 else 0}; self.dados[h] = txt
        return {"malha": h, "centro": [round(float(q), 5) for q in meio], "tam": [round(float(q), 5) for q in tam], "cor": cor}

    def pecas(self, ob, resto):
        """'resto' = matriz 3x3 que sobra depois de tirar posição e rotação (escala, espelho, cisalhamento)."""
        d = [resto[i][i] for i in range(3)]
        reta = all(abs(resto[i][j]) < 1e-5 * max(map(abs, d)) for i in range(3) for j in range(3) if i != j) and min(d) > 1e-6
        assar = Matrix.Identity(3) if reta else resto
        # cópias que dividem a mesma malha são lidas uma vez só
        chave = None
        if ob.data and not ob.modifiers and not getattr(ob.data, "shape_keys", None) and ob.type == "MESH":
            chave = (ob.data.session_uid, tuple(s.material.session_uid if s.material else 0 for s in ob.material_slots), tuple(round(q, 6) for l in assar for q in l))
        ps = self._geo.get(chave) if chave else None
        if ps is None: ps = self.geometria(ob, assar)
        if chave: self._geo[chave] = ps
        ps = [dict(p) for p in ps]
        e = [d[0], d[2], d[1]] if reta else [1, 1, 1]
        for p in ps:
            for k in ("centro", "tam"): p[k] = [round(q * s, 5) for q, s in zip(p[k], e)]
        return ps

    # ---------- árvore ----------
    def no_objeto(self, ob, filhos_de, base, antes, prefixo=""):
        """base = CFrame do nó pai (loc, rot); antes = matriz aplicada sobre a do objeto (escala geral, instâncias)."""
        M = antes @ ob.matrix_world
        loc, rot, _ = M.decompose()
        proprio = self.ids[ob.session_uid]
        uid = derivado(prefixo, proprio) if prefixo else proprio
        n = {"uid": uid, "nome": ob.name[:90], "tipo": "objeto", "cf": self.rel(base, loc, rot), "pecas": [], "filhos": []}
        if ob.type in VIRA_MALHA: n["pecas"] = self.pecas(ob, rot.to_matrix().transposed() @ M.to_3x3())
        elif ob.type == "EMPTY" and ob.instance_type == "COLLECTION" and ob.instance_collection:
            c = ob.instance_collection
            sub = M @ Matrix.Translation(-Vector(c.instance_offset))
            n["filhos"] += self.filhos_da_colecao(c, (loc, rot), sub, uid)
        elif ob.type == "LIGHT": self.aviso(f"'{ob.name}': luzes do Blender não são enviadas (use emissão no material ou crie a luz no Studio)")
        if ob.instance_type in {"VERTS", "FACES"} or any(m.type == "PARTICLE_SYSTEM" for m in ob.modifiers):
            self.aviso(f"'{ob.name}': cópias geradas por partículas ou instâncias não são enviadas; use 'Tornar instâncias reais'")
        if ob.get("bb_aprox"):
            for p in n["pecas"]: p["fixa"] = True
        if ob.get("roblox_colisao"): n["colisao"] = str(ob["roblox_colisao"])
        props = {k[7:]: v for k, v in ob.items() if k.startswith("roblox_") and k != "roblox_colisao" and isinstance(v, (int, float, str, bool))}
        if props: n["attrs"] = props
        for f in filhos_de.get(ob, ()): n["filhos"].append(self.no_objeto(f, filhos_de, (loc, rot), antes, prefixo))
        n["filhos"] = [f for f in n["filhos"] if f]
        if not n["pecas"] and not n["filhos"]: return None    # fora do envio: continua em "presentes"
        self.enviados.add(uid)
        return n

    @staticmethod
    def rel(base, loc, rot):
        if base is None: return cf(loc, rot)
        i = base[1].inverted()
        return cf(i @ (loc - base[0]), i @ rot)

    def visivel(self, ob): return ob.visible_get(view_layer=self.op["camada"]) if not self.op.get("ocultos") else True

    def hierarquia(self, obs):
        """Filhos e raízes entre os objetos do conjunto; pai fora do conjunto é pulado."""
        obs = list(dict.fromkeys(obs)); dentro = set(obs); filhos, raizes = {}, []
        for o in obs:
            p = o.parent
            while p and p not in dentro: p = p.parent
            if p: filhos.setdefault(p, []).append(o)
            else: raizes.append(o)
        return filhos, raizes

    def filhos_da_colecao(self, c, base, antes, prefixo="", feitos=None):
        """Subcoleções viram grupos; o parentesco entre objetos vale mais que a coleção."""
        topo = feitos is None
        if topo:
            todos = [o for o in c.all_objects if prefixo or self.visivel(o)]
            feitos = {"f": self.hierarquia(todos), "ja": set()}
        filhos, raizes = feitos["f"]; r = []
        for s in c.children:
            fs = self.filhos_da_colecao(s, base, antes, prefixo, feitos)
            uid = self.ids[s.session_uid]
            if prefixo: uid = derivado(prefixo, uid)
            if fs: self.enviados.add(uid); r.append({"uid": uid, "nome": s.name[:90], "tipo": "colecao", "cf": cf(Vector(), Quaternion()), "pecas": [], "filhos": fs})
        for o in c.objects:
            if o in raizes and o not in feitos["ja"]:
                feitos["ja"].add(o); n = self.no_objeto(o, filhos, base, antes, prefixo)
                if n: r.append(n)
        return r


def montar(objetos=(), colecao=None, dg=None, escala=1.0, texturas=True, agrupar="", ocultos=False, camada=None):
    """Monta o lote. objetos: envia cada raiz (com os filhos). colecao: a coleção inteira num Model."""
    dg = dg or bpy.context.evaluated_depsgraph_get()
    op = {"texturas": texturas, "ocultos": ocultos, "camada": camada or bpy.context.view_layer}
    L = Leitor(dg, op)
    antes = Matrix.Scale(escala, 4)
    zero = (Vector(), Quaternion())
    if colecao:
        desl = Vector(colecao.instance_offset) * escala
        uid = L.ids[colecao.session_uid] if colecao.session_uid in L.ids else derivado(cena_id(), "raiz")
        L.enviados.add(uid)
        fs = L.filhos_da_colecao(colecao, (desl, Quaternion()), antes)
        nos = [{"uid": uid, "nome": colecao.name[:90], "tipo": "colecao", "cf": cf(desl, Quaternion()), "pecas": [], "filhos": fs}] if fs else []
    else:
        todos = []
        for o in objetos: todos += [o] + [f for f in o.children_recursive if ocultos or L.visivel(f)]
        filhos, raizes = L.hierarquia(todos)
        nos = [n for n in (L.no_objeto(o, filhos, zero if agrupar else None, antes) for o in raizes) if n]
        if agrupar and nos:
            uid = derivado(cena_id(), "grupo", agrupar); L.enviados.add(uid)
            nos = [{"uid": uid, "nome": agrupar[:90], "tipo": "grupo", "cf": cf(Vector(), Quaternion()), "pecas": [], "filhos": nos}]
    dados = {**L.dados, **L.imgs.dados}
    imgs = {h: dict(i, blocos=blocos(dados[h])) for h, i in L.imgs.itens.items()}
    malhas = {h: dict(i, blocos=blocos(dados[h])) for h, i in L.malhas.items()}
    usadas = set()
    for m in L.materiais.values(): usadas |= set(m["mapas"].values()) if m.get("mapas") else set()
    imgs = {h: i for h, i in imgs.items() if h in usadas}
    # existem no arquivo mas não foram neste envio (ocultos, fora da camada): o Studio não pode apagar
    presentes = sorted(set(L.ids.values()) - L.enviados)
    corpo = {"formato": FORMATO, "nos": nos, "malhas": malhas, "imagens": imgs, "materiais": L.materiais, "presentes": presentes}
    txt = json.dumps(corpo, separators=(",", ":"))
    dados = {h: dados[h] for h in list(malhas) + list(imgs)}
    dados["lote"] = txt
    resumo = {"modelos": len(nos), "objetos": sum(contar(n) for n in nos), "malhas": len(malhas), "imagens": len(imgs),
              "tris": sum(m["tris"] for m in malhas.values()), "nomes": [n["nome"] for n in nos][:40]}
    ident = hashlib.sha1(f"{time.time()}{txt[:200]}".encode()).hexdigest()[:12]
    return {"id": ident, "resumo": resumo, "blocos": blocos(txt), "dados": dados, "corpo": corpo}, sorted(L.avisos)

def blocos(t): return (len(t) + BLOCO - 1) // BLOCO
def contar(n): return (n["tipo"] == "objeto") + sum(contar(f) for f in n["filhos"])

def cena_id():
    c = bpy.context.scene
    if not c.get("bb_id"):
        c["bb_id"] = uuid.uuid4().hex
    return c["bb_id"]
