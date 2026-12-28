#!/usr/bin/env python3
"""meshrelay: comanda o MeshRelay aberto no Blender. Para agentes de IA e scripts. Só usa a máquina local.

  meshrelay status                      conexão com o Blender e com o Studio
  meshrelay list                        objetos e coleções do .blend aberto
  meshrelay models                      modelos vinculados no Studio
  meshrelay send [--objects A B | --collection C] [--scale N] [--group Nome] [--no-textures]
  meshrelay update                      reenvia os modelos vinculados
  meshrelay receive [--models A B] [--scale N]     Studio -> Blender (sem --models, a seleção do Studio)
  meshrelay rig [--models Nome] [--scale N]        Studio -> Blender: rig com Motor6D e animações salvas
  meshrelay anim [--rig Nome] [--action Nome]      Blender -> Studio: grava em AnimSaves
  meshrelay materials                   materiais em uso e os mapas de cada um
  meshrelay bake --objects A [--material M] [--size 256|512|1024]
  meshrelay pending                     modo de sincronização e o que falta enviar
  meshrelay sync on|off [--objects A B | --collection C]
  meshrelay sync --mode manual|salvar|live
  meshrelay sync pause|resume|now
  meshrelay op ID | bb ops | bb cancel ID

Espera a operação terminar e imprime JSON (--no-wait não espera). Saída 0 = ok, 1 = erro, 2 = esperando clique no Studio."""
import argparse, json, sys, time, urllib.error, urllib.request

URL = "http://127.0.0.1:47811"


def pedir(rota, corpo=None):
    r = urllib.request.Request(URL + rota, data=None if corpo is None else json.dumps(corpo).encode(),
                               headers={"X-Blender-Bridge": "2", "X-MeshRelay": "2", "Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=15) as f: return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="meshrelay", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["status", "list", "models", "send", "update", "receive", "sync", "rig", "anim", "materials", "bake", "pending", "op", "ops", "cancel"])
    ap.add_argument("valor", nargs="?")
    ap.add_argument("--material"); ap.add_argument("--size", type=int); ap.add_argument("--rig"); ap.add_argument("--action"); ap.add_argument("--objects", nargs="+"); ap.add_argument("--collection"); ap.add_argument("--models", nargs="+")
    ap.add_argument("--mode", choices=["manual", "salvar", "live"]); ap.add_argument("--scale", type=float); ap.add_argument("--group"); ap.add_argument("--studio")
    ap.add_argument("--no-textures", action="store_true"); ap.add_argument("--no-wait", action="store_true")
    ap.add_argument("--timeout", type=float, default=600)
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    def sai(d, cod=0): print(json.dumps(d, ensure_ascii=False, indent=1)); return cod
    try:
        if a.cmd == "status": return sai(pedir("/status"))
        if a.cmd == "ops": return sai(pedir("/ops"))
        if a.cmd == "op": return sai(pedir(f"/op?id={a.valor}"))
        args = {k: v for k, v in (("objects", a.objects), ("collection", a.collection), ("models", a.models), ("scale", a.scale),
                                  ("group", a.group), ("studio", a.studio), ("rig", a.rig), ("action", a.action), ("material", a.material), ("size", a.size)) if v is not None}
        if a.no_textures: args["textures"] = False
        if a.cmd == "sync":
            if a.mode: args["mode"] = a.mode
            elif a.valor in ("on", "off"): args["on"] = a.valor == "on"
            elif a.valor in ("pause", "resume"): args["pause"] = a.valor == "pause"
            elif a.valor == "now": args["now"] = True
            else: return sai({"erro": "use: meshrelay sync on|off|pause|resume|now ou --mode manual|salvar|live"}, 1)
        if a.cmd == "cancel": args["id"] = a.valor
        o = pedir("/comando", {"cmd": a.cmd, "args": args})
        if a.no_wait or a.cmd == "cancel": return sai(o)
        fim = time.time() + a.timeout
        while o["estado"] not in ("ok", "erro", "cancelado") and time.time() < fim:
            if o["estado"] == "aguardando" and a.cmd in ("send", "update"):
                time.sleep(6); o = pedir(f"/op?id={o['id']}")       # dá tempo de o Studio importar sozinho
                if o["estado"] == "aguardando" and "clique" in o["msg"]: return sai(o, 2)
                continue
            time.sleep(0.5); o = pedir(f"/op?id={o['id']}")
        if isinstance(o.get("resultado"), dict): o["resultado"].pop("marcas", None)
        return sai(o, 0 if o["estado"] == "ok" else 2 if o["estado"] == "aguardando" else 1)
    except urllib.error.HTTPError as e: return sai({"erro": f"o Blender recusou ({e.code})"}, 1)
    except (urllib.error.URLError, OSError): return sai({"erro": "Blender não responde: abra o Blender com o complemento MeshRelay ligado"}, 1)


if __name__ == "__main__": sys.exit(main())
