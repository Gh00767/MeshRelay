"""O que precisa sobreviver a fechar o Blender ou o Studio, num arquivo da pasta de configuração do Blender
(fora da pasta do complemento, para atualizar sem perder). Nunca guarda permissões de agentes nem saldo."""
import json, os, re
import bpy

URI = re.compile(r"rbxassetid://\d{1,20}")


def caminho():
    return os.environ.get("MESHRELAY_MEMORIA") or os.path.join(bpy.utils.user_resource("CONFIG"), "meshrelay_memoria.json")


def ler():
    try:
        with open(caminho(), encoding="utf-8") as f: d = json.load(f)
    except (OSError, ValueError): d = {}
    return d if isinstance(d, dict) else {}


def gravar(parte, chave, valor):
    """Grava de uma vez (arquivo temporário + troca), para nunca deixar um JSON pela metade."""
    d = ler(); p = d.setdefault(parte, {})
    if p.get(chave) == valor: return
    p[chave] = valor
    try:
        os.makedirs(os.path.dirname(caminho()), exist_ok=True)
        with open(caminho() + ".tmp", "w", encoding="utf-8") as f: json.dump(d, f)
        os.replace(caminho() + ".tmp", caminho())
    except OSError: pass


def obter(parte, chave, padrao=None):
    p = ler().get(parte)
    return p.get(chave, padrao) if isinstance(p, dict) else padrao


def aceitar_do_studio(dados):
    """O plugin só pode guardar: lugar ligado/desligado, hash -> asset já publicado e cor de vértice."""
    n = 0
    for k, v in list(dados.items())[:500]:
        if not isinstance(k, str) or len(k) > 120: continue
        lugar = k.startswith("MR_lugar_") and isinstance(v, bool)
        asset = k.startswith("BB2_") and (isinstance(v, bool) or (isinstance(v, str) and URI.fullmatch(v) is not None))
        if lugar or asset: gravar("studio", k, v); n += 1
    return n
