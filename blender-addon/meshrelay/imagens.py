"""Materiais e texturas: segue os nós do Principled BSDF e prepara as imagens no formato que o Roblox usa."""
import base64, hashlib
import bpy
import numpy as np

LADO_MAX = 1024          # limite de uma textura no Roblox
NIVEIS = 16              # metal e rugosidade constantes viram mapas planos com 16 níveis (reaproveitados entre modelos)
PALETA_PADRAO = (163, 162, 165)


def srgb8(c):
    from mathutils import Color
    s = Color(c[:3]).from_scene_linear_to_srgb()
    return [max(0, min(255, round(q * 255))) for q in s]


def para_srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= .0031308, a * 12.92, 1.055 * np.power(a, 1 / 2.4) - .055)


def para_linear(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= .04045, a / 12.92, np.power((a + .055) / 1.055, 2.4))


# ---------- leitura dos nós ----------
def principled(mat):
    if not mat or not mat.node_tree: return None
    nos = mat.node_tree.nodes
    saida = next((n for n in nos if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
    if saida and saida.inputs["Surface"].is_linked:
        de = origem(saida.inputs["Surface"])
        if de and de[0].type == "BSDF_PRINCIPLED": return de[0]
        return None
    return next((n for n in nos if n.type == "BSDF_PRINCIPLED"), None)


def origem(entrada):
    """(nó, saída) ligado à entrada, pulando desvios; None se não houver."""
    for _ in range(64):
        if not entrada.is_linked: return None
        l = entrada.links[0]
        if l.from_node.type != "REROUTE": return l.from_node, l.from_socket
        entrada = l.from_node.inputs[0]
    return None


def entrada(no, *nomes, tipo=None):
    for s in no.inputs:
        if s.name in nomes and s.enabled and (tipo is None or s.type == tipo): return s


def constante(s):
    v = s.default_value
    return list(v) if hasattr(v, "__len__") else v


def ler(s):
    """Traduz uma entrada: ('const', v) | ('img', nó, canal, inverter) | ('mult', nó, cor) | ('vertice', camada) | ('?', motivo)."""
    de = origem(s)
    if not de: return ("const", constante(s))
    n, sai = de
    if n.type == "TEX_IMAGE": return ("img", n, "A" if sai.name == "Alpha" else None, False)
    if n.type == "RGB": return ("const", list(n.outputs[0].default_value))
    if n.type == "VALUE": return ("const", n.outputs[0].default_value)
    if n.type in {"VERTEX_COLOR", "ATTRIBUTE"}:
        return ("vertice", n.layer_name if n.type == "VERTEX_COLOR" else n.attribute_name)
    if n.type in {"SEPARATE_COLOR", "SEPRGB"} and getattr(n, "mode", "RGB") == "RGB":
        r = ler(n.inputs[0])
        canal = {"Red": "R", "Green": "G", "Blue": "B", "R": "R", "G": "G", "B": "B"}.get(sai.name)
        if r[0] == "img" and r[2] is None and canal: return ("img", r[1], canal, r[3])
    if n.type == "INVERT":
        f = entrada(n, "Fac", "Factor"); r = ler(entrada(n, "Color"))
        if f and not f.is_linked and f.default_value == 1 and r[0] == "img": return ("img", r[1], r[2], not r[3])
    if n.type in {"MIX", "MIX_RGB"} and n.blend_type == "MULTIPLY" and getattr(n, "data_type", "RGBA") == "RGBA":
        if n.type == "MIX":
            f = entrada(n, "Factor", tipo="VALUE"); a = entrada(n, "A", tipo="RGBA"); b = entrada(n, "B", tipo="RGBA")
        else: f, a, b = n.inputs[0], n.inputs[1], n.inputs[2]
        if f and not f.is_linked and f.default_value == 1:
            a, b = ler(a), ler(b)
            if a[0] == "const": a, b = b, a
            if b[0] == "const" and a[0] == "img" and a[2] is None and not a[3]: return ("mult", a[1], b[1])
    return ("?", n.bl_label or n.type)


def mapeamento(no):
    """UV usada pelo nó de imagem: ((camada, m00, m01, m10, m11, tx, ty), None) ou (None, motivo)."""
    if no.projection != "FLAT": return None, "projeção " + no.projection.lower()
    m = (1., 0., 0., 1., 0., 0.)
    de = origem(no.inputs["Vector"])
    if de and de[0].type == "MAPPING":
        mp = de[0]
        if mp.vector_type not in {"POINT", "TEXTURE"}: return None, "nó Mapping em modo " + mp.vector_type.lower()
        if any(mp.inputs[k].is_linked for k in ("Location", "Rotation", "Scale") if k in mp.inputs): return None, "nó Mapping com valores ligados"
        import math
        loc, rot, esc = (mp.inputs[k].default_value for k in ("Location", "Rotation", "Scale"))
        if abs(rot[0]) > 1e-5 or abs(rot[1]) > 1e-5: return None, "nó Mapping girado fora do plano"
        c, s = math.cos(rot[2]), math.sin(rot[2])
        if mp.vector_type == "POINT": m = (c * esc[0], -s * esc[1], s * esc[0], c * esc[1], loc[0], loc[1])
        else:
            if not esc[0] or not esc[1]: return None, "nó Mapping com escala zero"
            a = (c / esc[0], s / esc[0], -s / esc[1], c / esc[1])
            m = a + (-(a[0] * loc[0] + a[1] * loc[1]), -(a[2] * loc[0] + a[3] * loc[1]))
        de = origem(mp.inputs["Vector"])
        if not de: return None, "nó Mapping sem coordenada ligada"
    camada = ""
    if de:
        n, sai = de
        if n.type == "UVMAP": camada = n.uv_map
        elif not (n.type == "TEX_COORD" and sai.name == "UV"): return None, f"coordenada '{sai.name}'"
    return (camada,) + tuple(round(float(q), 6) for q in m), None


# ---------- pixels ----------
class Imagens:
    """Imagens de um envio, sem repetição: a chave é o conteúdo final."""
    def __init__(self, avisos):
        self.itens, self.dados, self.avisos, self._px = {}, {}, avisos, {}

    def pixels(self, img):
        k = img.session_uid
        if k not in self._px:
            w, h = img.size
            r = None
            if w and h and img.channels in (1, 3, 4):
                try:
                    p = np.empty(w * h * img.channels, np.float32); img.pixels.foreach_get(p)
                    p = p.reshape(h, w, img.channels)
                    if img.channels == 1: p = np.dstack([p, p, p, np.ones((h, w), np.float32)])
                    elif img.channels == 3: p = np.dstack([p, np.ones((h, w), np.float32)])
                    if max(w, h) > LADO_MAX:
                        self.avisos.add(f"imagem '{img.name}' tem {w}x{h}: reduzida para o limite de {LADO_MAX} do Roblox")
                        p = reduzir(p, LADO_MAX)
                    r = p
                except RuntimeError: pass
            if r is None: self.avisos.add(f"imagem '{img.name}' não foi encontrada ou não abriu: textura ignorada")
            self._px[k] = r
        return self._px[k]

    @staticmethod
    def codificada_em_srgb(img):
        # imagem de 8/16 bits guarda o valor original do arquivo; imagem float já está em linear
        return not img.is_float and img.colorspace_settings.name.lower().startswith("srgb")

    def cor(self, img):
        """RGB pronto para o ColorMap (sRGB) + alfa do arquivo."""
        p = self.pixels(img)
        if p is None: return None
        return p[..., :3] if self.codificada_em_srgb(img) else para_srgb(p[..., :3])

    def dado(self, r):
        """Canal único (0..1), com o mesmo valor que o Blender usa no cálculo."""
        _, no, canal, inv = r
        p = self.pixels(no.image) if no.image else None
        if p is None: return None
        if canal == "A": v = p[..., 3]
        else:
            q = p[..., :3]
            if self.codificada_em_srgb(no.image): q = para_linear(q)
            v = q[..., "RGB".index(canal)] if canal else q @ np.array([.2126, .7152, .0722], np.float32)
        return 1 - v if inv else v

    def guardar(self, rgb, alfa=None):
        h, w = rgb.shape[:2]
        a = np.empty((h, w, 4), np.uint8)
        a[..., :3] = np.clip(np.round((rgb if rgb.ndim == 3 else rgb[..., None]) * 255), 0, 255)
        a[..., 3] = 255 if alfa is None else np.clip(np.round(alfa * 255), 0, 255)
        b = a[::-1].tobytes()                           # Blender guarda de baixo para cima; o Roblox, de cima para baixo
        chave = "i" + hashlib.sha1(b"%dx%d:" % (w, h) + b).hexdigest()
        if chave not in self.itens:
            self.itens[chave] = {"w": w, "h": h}
            self.dados[chave] = base64.b64encode(b).decode()
        return chave

    def plano(self, v):
        v = round(max(0, min(1, v)) * (NIVEIS - 1)) / (NIVEIS - 1)
        return self.guardar(np.full((4, 4), v, np.float32))


def reduzir(p, lado):
    h, w = p.shape[:2]; f = lado / max(w, h)
    nw, nh = max(1, round(w * f)), max(1, round(h * f))
    if w % nw == 0 and h % nh == 0:
        return p.reshape(nh, h // nh, nw, w // nw, 4).mean((1, 3))
    t = bpy.data.images.new("bb_temp", w, h, alpha=True, float_buffer=True)
    try:
        t.pixels.foreach_set(p.astype(np.float32).ravel()); t.scale(nw, nh)
        r = np.empty(nw * nh * 4, np.float32); t.pixels.foreach_get(r)
        return r.reshape(nh, nw, 4)
    finally: bpy.data.images.remove(t)


def igualar(a, forma):
    """Amostra 'a' no tamanho 'forma' (quando dois mapas do mesmo material têm tamanhos diferentes)."""
    h, w = forma
    if a.shape[:2] == (h, w): return a
    return a[(np.arange(h) * a.shape[0] // h)][:, (np.arange(w) * a.shape[1] // w)]


# ---------- material completo ----------
def material(mat, imgs, com_texturas, avisos):
    """Descreve o material para o Roblox. 'uv' só existe quando há textura; 'vertice' = camada de cor de vértice."""
    r = {"cor": list(PALETA_PADRAO), "transp": 0, "material": "SmoothPlastic", "refl": 0, "vertice": None, "uv": None, "mapas": {}}
    if not mat: r["vertice"] = ""; return r
    nome = mat.name
    incompativel = []
    p = principled(mat)
    if not p:
        r["cor"] = srgb8(mat.diffuse_color)
        if mat.node_tree and mat.node_tree.nodes: incompativel.append("o material não usa o Principled BSDF")
    else:
        base, alfa = ler(p.inputs["Base Color"]), ler(p.inputs["Alpha"])
        metal, rug = ler(p.inputs["Metallic"]), ler(p.inputs["Roughness"])
        em_cor, em_forca = ler(p.inputs["Emission Color"]), ler(p.inputs["Emission Strength"])
        no_normal = origem(p.inputs["Normal"])
        if metal[0] == "const" and metal[1] >= .5: r["material"] = "Metal"
        vidro = ler(p.inputs["Transmission Weight"])
        if vidro[0] == "const" and vidro[1] >= .5: r["material"] = "Glass"; r["transp"] = .5
        if alfa[0] == "const" and alfa[1] < 1: r["transp"] = round(1 - alfa[1], 3)
        forca = em_forca[1] if em_forca[0] == "const" else 0
        if em_forca[0] == "?": incompativel.append("força da emissão")
        brilha = forca > 0 and (em_cor[0] != "const" or max(em_cor[1][:3]) > 0)

        # texturas: todas precisam usar a mesma UV
        def usar(rr, qual):
            no = rr[1]
            if not com_texturas: return False
            if not no.image: return False
            uv, motivo = mapeamento(no)
            if motivo: incompativel.append(f"{qual}: {motivo}"); return False
            if r["uv"] is None: r["uv"] = uv
            elif r["uv"] != uv: incompativel.append(f"{qual}: usa UV diferente da textura principal"); return False
            return imgs.pixels(no.image) is not None

        if base[0] == "const": r["cor"] = srgb8(base[1])
        elif base[0] == "vertice": r["vertice"] = base[1] or ""
        elif base[0] == "?": incompativel.append(f"cor: nó '{base[1]}'"); r["cor"] = srgb8(mat.diffuse_color)
        elif base[0] == "img" and base[2] or base[0] == "img" and base[3]:
            incompativel.append("cor: canal separado ou invertido"); r["cor"] = srgb8(mat.diffuse_color)
        elif usar(base, "cor"):
            rgb = imgs.cor(base[1].image)
            a = None
            if alfa[0] == "img" and usar(alfa, "transparência"): a = igualar(imgs.dado(alfa), rgb.shape[:2]); r["alfa"] = True
            r["mapas"]["cor"] = imgs.guardar(rgb, a)
            r["cor"] = [255, 255, 255]
            if base[0] == "mult": r["tinta"] = srgb8(base[2])
            if base[1].interpolation == "Closest": r["pixel"] = True
        elif not com_texturas: r["cor"] = srgb8(mat.diffuse_color)
        if alfa[0] == "?" or (alfa[0] == "img" and "alfa" not in r and com_texturas): incompativel.append("transparência por textura sem textura de cor")

        if no_normal:
            n = no_normal[0]
            if n.type == "NORMAL_MAP" and n.space == "TANGENT" and not n.inputs["Strength"].is_linked:
                c = ler(n.inputs["Color"])
                if c[0] == "img" and c[2] is None and not c[3]:
                    if usar(c, "normal"):
                        if imgs.codificada_em_srgb(c[1].image): avisos.add(f"material '{nome}': a imagem do normal map está em sRGB; mude para Non-Color")
                        q = imgs.pixels(c[1].image)[..., :3].copy(); f = n.inputs["Strength"].default_value
                        if getattr(n, "convention", "OPENGL") == "DIRECTX": q[..., 1] = 1 - q[..., 1]
                        if abs(f - 1) > 1e-3:
                            v = q * 2 - 1; v[..., :2] *= f
                            q = v / np.maximum(np.linalg.norm(v, axis=2, keepdims=True), 1e-6) * .5 + .5
                        r["mapas"]["normal"] = imgs.guardar(q)
                else: incompativel.append("normal: a imagem não está ligada direto")
            else: incompativel.append(f"normal: nó '{n.bl_label or n.type}'")
        for rr, k, qual in ((rug, "rug", "rugosidade"), (metal, "metal", "metal")):
            if rr[0] == "img":
                if usar(rr, qual): r["mapas"][k] = imgs.guardar(imgs.dado(rr))
            elif rr[0] in {"?", "vertice", "mult"}: incompativel.append(f"{qual}: nó não suportado")

        if brilha:
            if em_cor[0] == "img" and em_cor[2] is None and not em_cor[3] and usar(em_cor, "emissão"):
                q = para_linear(imgs.cor(em_cor[1].image)); lum = q.max(2)
                peso = lum.sum()
                tom = (q.reshape(-1, 3).sum(0) / peso) if peso > 0 else np.ones(3)
                tom = tom / max(tom.max(), 1e-6)
                if peso > 0 and np.abs(q - lum[..., None] * tom).mean() > .02: avisos.add(f"material '{nome}': a emissão tem várias cores; o Roblox usa uma cor só")
                r["mapas"]["emis"] = imgs.guardar(lum)
                r["emisCor"], r["emisForca"] = srgb8(tom), round(min(forca, 20), 3)
            elif em_cor[0] == "const" and r["mapas"]:
                r["mapas"]["emis"] = imgs.plano(1)
                r["emisCor"], r["emisForca"] = srgb8(em_cor[1]), round(min(forca, 20), 3)
            elif em_cor[0] in {"const", "vertice"}:
                r["material"] = "Neon"
                if em_cor[0] == "const": r["cor"] = srgb8(em_cor[1]); r["vertice"] = None
            elif com_texturas and em_cor[0] in {"?", "mult"}: incompativel.append("cor da emissão")
        if r["mapas"]:                                  # com textura, metal e rugosidade constantes também precisam de mapa
            if "rug" not in r["mapas"] and rug[0] == "const": r["mapas"]["rug"] = imgs.plano(rug[1])
            if "metal" not in r["mapas"] and metal[0] == "const" and metal[1] > .03: r["mapas"]["metal"] = imgs.plano(metal[1])
            r["material"] = "Glass" if r["material"] == "Glass" else "SmoothPlastic"
        else: r["uv"] = None
    # escolhas manuais (propriedades personalizadas do material)
    if mat.get("roblox_material"): r["material"] = str(mat["roblox_material"])
    if mat.get("roblox_reflexo") is not None: r["refl"] = round(float(mat["roblox_reflexo"]), 3)
    if mat.get("roblox_transparencia") is not None: r["transp"] = round(float(mat["roblox_transparencia"]), 3)
    if incompativel and com_texturas:
        avisos.add(f"material '{nome}' não é igual no Roblox ({'; '.join(dict.fromkeys(incompativel))}). Use 'Converter em textura'")
        r["converter"] = True
    r["nome"] = nome
    return r
