"""Servidor local (só 127.0.0.1): o Studio e a linha de comando falam com o Blender por aqui.
Roda em outra thread e nunca toca em bpy: o que precisa da cena vira operação na fila (operacoes.py)."""
import json, socket, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from .leitura import BLOCO, FORMATO
from . import memoria

PORTA = 47811
VERSAO = "4.0.1"
LIMITE_RECEBIDO = 600_000_000      # teto do total vindo do Studio numa operação
trava = threading.RLock()
VAZIO = {"id": "", "resumo": {}, "blocos": 0, "dados": {}, "op": "", "alvo": "", "jogo": ""}
lote = VAZIO
retorno = {"msg": "", "feito": 0, "total": 0, "fim": True, "visto": 0.0, "erros": []}
dono = {"sessao": "", "visto": 0.0, "fim": False}
studios = {}                       # sessão -> {jogo, visto, agentes, saldo, versao}
destino = {"sessao": "", "jogo": ""}  # para onde vão os envios; só muda por escolha explícita
sinc = {"modo": "manual", "pausado": False, "pendentes": 0}   # atualizado pelo passo() do Blender
ops = {}                           # id -> operação (as 100 últimas)
recebidos = {}                     # id da operação -> {h: {i: texto}}
servidor = None
FINAIS = ("ok", "erro", "cancelado")
COMANDOS = {"send", "update", "receive", "sync", "list", "models", "cancel", "rig", "anim", "materials", "bake", "pending"}


# ---------- operações ----------
def nova(cmd, args=None, origem="agente", estado="fila"):
    with trava:
        o = {"id": uuid.uuid4().hex[:10], "cmd": cmd, "args": args or {}, "origem": origem, "estado": estado, "msg": "",
             "feito": 0, "total": 0, "erros": [], "avisos": [], "resultado": None, "cancelar": False, "criada": time.time(), "visto": time.time(), "alvo": ""}
        ops[o["id"]] = o
        for k in list(ops)[:-100]:
            if ops[k]["estado"] in FINAIS: del ops[k]; recebidos.pop(k, None)
        return o

def mudar(i, **k):
    with trava:
        o = ops.get(i)
        if o and o["estado"] not in FINAIS: o.update(k, visto=time.time())
        if o and o["estado"] in FINAIS: recebidos.pop(i, None)
        return o

def publica(o): return {k: v for k, v in o.items() if k not in ("cancelar", "visto")}

def ligados():
    agora = time.time()
    with trava: return {s: d for s, d in studios.items() if agora - d["visto"] < 8}

def alvo(o):
    """Qual Studio executa a operação. Com mais de um aberto, é preciso dizer qual (args.studio)."""
    st = ligados()
    if not st: raise ValueError("Nenhum Roblox Studio conectado: abra o plugin MeshRelay e clique em Conectar")
    q = o["args"].get("studio")
    if not q and destino["jogo"]:
        s = destino["sessao"] if destino["sessao"] in st else _casa(st, destino["jogo"])
        if s: return s
        raise ValueError(f"O destino '{destino['jogo']}' não está conectado")
    if q:
        for s, d in st.items():
            if s.startswith(q) or d["jogo"] == q: return s
        raise ValueError(f"Studio '{q}' não está conectado")
    if len(st) > 1: raise ValueError("Há mais de um Studio conectado: use --studio com um destes: " + ", ".join(f"{s[:8]} ({d['jogo']})" for s, d in st.items()))
    return next(iter(st))

def renovar(s):
    with trava:
        if s in studios: studios[s]["visto"] = time.time()

def _casa(st, q):
    return next((s for s, d in st.items() if s.startswith(q) or d["jogo"] == q), "")

def escolher_destino(pedido=""):
    """(sessão, lugar) que recebe o próximo envio. Nunca troca de lugar sozinho."""
    st = ligados()
    if pedido:
        s = _casa(st, pedido)
        if not s: raise ValueError(f"Studio '{pedido}' não está conectado")
        destino.update(sessao=s, jogo=st[s]["jogo"])
    elif destino["jogo"]:
        s = destino["sessao"] if destino["sessao"] in st else _casa(st, destino["jogo"])
        if s: destino["sessao"] = s
        return s, destino["jogo"]
    elif len(st) == 1:
        s = next(iter(st)); destino.update(sessao=s, jogo=st[s]["jogo"])
    elif st:
        raise ValueError("Há mais de um Studio conectado: escolha o destino no painel MeshRelay (ou --studio): " + ", ".join(f"{s[:8]} ({d['jogo']})" for s, d in st.items()))
    else: return "", ""
    return destino["sessao"], destino["jogo"]

def expirar():
    agora = time.time()
    with trava:
        for o in list(ops.values()):
            if o["estado"] == "aguardando" and agora - o["visto"] > 600: mudar(o["id"], estado="cancelado", msg="ninguém confirmou em 10 minutos", conexao=True)
            elif o["estado"] == "studio" and agora - o["visto"] > 180: mudar(o["id"], estado="erro", msg="o Studio parou de responder", conexao=True)


recusas = []   # últimas recusas, para diagnóstico em /status


class Servidor(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True
    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"): self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Rotas(BaseHTTPRequestHandler):
    timeout = 10
    def log_message(self, *a): pass
    def recusar(self, cod, motivo):
        with trava:
            recusas.append({"hora": time.strftime("%H:%M:%S"), "rota": urlparse(getattr(self, "path", "")).path[:40], "motivo": motivo[:120]})
            del recusas[:-10]
    def send_error(self, code, message=None, explain=None):   # recusas do próprio http.server
        self.recusar(code, f"{code} {message or ''}"); super().send_error(code, message, explain)
    def negar(self):
        h = self.headers
        self.recusar(403, f"host={h.get('Host')!r} origin={h.get('Origin')!r} cabecalho={h.get('X-MeshRelay') or h.get('X-Blender-Bridge')!r}")
        return self.sai(403)
    def ok(self):   # páginas da internet não passam: sem Origin, Host exato e cabeçalho próprio
        h = self.headers
        return h.get("Host") in (f"127.0.0.1:{PORTA}", f"localhost:{PORTA}") and not h.get("Origin") and (h.get("X-MeshRelay") or h.get("X-Blender-Bridge")) == "2"
    def sai(self, cod, txt="{}", tipo="application/json"):
        b = (txt if isinstance(txt, str) else json.dumps(txt)).encode()
        self.send_response(cod); self.send_header("Content-Type", tipo); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if not self.ok(): return self.negar()
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        expirar()
        if u.path == "/estado": return self.estado(q)
        if u.path == "/bloco":
            with trava: atual = lote
            t = atual["dados"].get(q.get("h", "")) if q.get("id") == atual["id"] else None; i = q.get("i", "")
            if t and i.isascii() and i.isdigit() and 0 < int(i) <= (len(t) + BLOCO - 1) // BLOCO:
                return self.sai(200, t[(int(i) - 1) * BLOCO:int(i) * BLOCO], "text/plain")
        if u.path == "/memoria": return self.sai(200, {"studio": memoria.ler().get("studio", {})})
        with trava:
            if u.path == "/op" and q.get("id") in ops: return self.sai(200, publica(ops[q["id"]]))
            if u.path == "/ops": return self.sai(200, {"ops": [publica(dict(o, resultado=None)) for o in ops.values()]})
            if u.path == "/status":
                return self.sai(200, {"versao": VERSAO, "formato": FORMATO, "blender": True, "recusas": list(recusas),
                    "studios": [{"sessao": s[:8], "jogo": d["jogo"], "agentes": d["agentes"], "saldo": d["saldo"], "versao": d["versao"], "destino": s == destino["sessao"]} for s, d in ligados().items()], "sinc": sinc,
                    "ativas": [o["id"] for o in ops.values() if o["estado"] not in FINAIS]})
        self.sai(404)

    def estado(self, q):
        s = q.get("sessao", "")[:64]
        with trava:
            atual = lote; retorno["visto"] = time.time(); ocup = ocupado_por(); pedido = None
            if s:
                studios[s] = {"visto": time.time(), "jogo": q.get("jogo", "")[:60], "agentes": q.get("agentes") == "1", "saldo": int(q.get("saldo") or 0), "versao": q.get("versao", "")[:16]}
                for o in ops.values():
                    if o["alvo"] == s and o["estado"] == "studio" and not o.get("entregue"):
                        o["entregue"] = True
                        pedido = {"op": o["id"], "cmd": o["cmd"], "origem": o["origem"], "args": o["args"]}
                        break
            o = ops.get(atual["op"])
            vale = atual["id"] if not o or o["estado"] not in FINAIS else ""
            if vale and s:
                st = ligados(); jogo = studios[s]["jogo"]
                if atual["alvo"] not in st:          # sem destino ainda, ou o Studio reabriu (mesmo lugar, sessão nova)
                    if atual["jogo"] == jogo or (not atual["jogo"] and len(st) == 1):
                        atual["alvo"], atual["jogo"] = s, jogo; destino.update(sessao=s, jogo=jogo)
                    elif atual["jogo"]: vale = ""
                if atual["alvo"] in st and atual["alvo"] != s: vale = ""
            return self.sai(200, {"formato": FORMATO, "versao": VERSAO, "sinc": sinc, "dirigido": bool(s) and atual["alvo"] == s, "id": vale, "resumo": atual["resumo"], "blocos": atual["blocos"],
                "ocupado": "" if ocup in ("", s) else "outro", "op": atual.get("op", ""), "feito": dono["fim"], "pedido": pedido})

    def corpo(self, limite):
        n = int(self.headers.get("Content-Length", 0))
        if not 0 < n <= limite: raise ValueError("tamanho")
        return self.rfile.read(n)

    def do_POST(self):
        if not self.ok(): return self.negar()
        try:
            u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if u.path == "/receber": renovar(q.get("sessao", "")[:64]); return self.receber(q, self.corpo(1_000_000))
            limite = {"/comando": 100_000, "/reivindicar": 20_000, "/resultado": 20_000, "/pedido": 1_000_000, "/memoria": 100_000}.get(u.path)
            if not limite: return self.sai(404)
            d = json.loads(self.corpo(limite))
            if u.path == "/comando": return self.comando(d)
            if u.path == "/memoria":            # vale sem sessão registrada: desconectar precisa ser lembrado
                return self.sai(200, {"ok": True, "guardados": memoria.aceitar_do_studio(d["dados"])})
            sessao = str(d["sessao"])[:64]
            renovar(sessao)
            with trava:
                if u.path == "/pedido": return self.pedido(d, sessao)
                if d.get("id") != lote["id"] or not sessao: return self.sai(200, {"ok": False})
                o = ops.get(lote["op"])
                if u.path == "/reivindicar":          # um Studio por vez importa o lote
                    livre = ocupado_por() in ("", sessao) and (not o or o["estado"] not in FINAIS)
                    if livre:
                        dono.update(sessao=sessao, visto=time.time(), fim=False)
                        if o: mudar(o["id"], estado="studio", alvo=sessao, entregue=True, cancelar=False)
                    return self.sai(200, {"ok": livre})
                if d.get("aguardando"):               # esperando o clique no painel: sem posse, não trava ninguém
                    if o: mudar(o["id"], estado="aguardando", msg=str(d.get("msg", ""))[:300])
                    if dono["sessao"] == sessao: dono["sessao"] = ""
                    return self.sai(200, {"ok": True})
                if dono["sessao"] != sessao and not d.get("recusa"): return self.sai(200, {"ok": False})
                dono.update(visto=time.time(), fim=bool(d.get("fim")))
                if dono["fim"]: dono["sessao"] = ""
                erros = [str(e)[:200] for e in list(d.get("erros", []))[:20]]
                retorno.update(msg=str(d.get("msg", ""))[:300], feito=int(d.get("feito", 0)), total=int(d.get("total", 0)), fim=bool(d.get("fim")), erros=erros)
                if o:
                    final = ("cancelado" if o["cancelar"] else "ok" if d.get("sucesso") else "erro") if d.get("fim") else "studio"
                    mudar(o["id"], estado=final, msg=retorno["msg"], feito=retorno["feito"], total=retorno["total"], erros=erros)
                return self.sai(200, {"ok": True, "cancelar": bool(o and o["cancelar"])})
        except (ValueError, TypeError, AttributeError, KeyError) as e: self.sai(400, {"erro": str(e)[:100]})

    def comando(self, d):
        cmd, args = d.get("cmd"), d.get("args") or {}
        if cmd not in COMANDOS or not isinstance(args, dict): return self.sai(400, {"erro": "comando desconhecido"})
        if cmd == "cancel":
            o = cancelar(str(args.get("id", "")))
            return self.sai(200 if o else 404, publica(o) if o else {"erro": "operação não encontrada"})
        return self.sai(200, publica(nova(cmd, args)))          # tudo que chega por HTTP conta como agente

    def pedido(self, d, sessao):
        o = ops.get(str(d.get("op", "")))
        if not o or o["alvo"] != sessao: return self.sai(200, {"ok": False})
        if d.get("fim") and d.get("sucesso") and o["cmd"] == "rig" and not o["cancelar"]:
            mudar(o["id"], estado="montar", resultado=d.get("resultado"), msg="montando o rig no Blender")
        elif d.get("fim"):
            mudar(o["id"], estado="cancelado" if o["cancelar"] else "ok" if d.get("sucesso") else "erro",
                  msg=str(d.get("msg", ""))[:300], resultado=d.get("resultado"), avisos=list(d.get("avisos", []))[:40])
        else: mudar(o["id"], msg=str(d.get("msg", ""))[:300], feito=int(d.get("feito", 0)), total=int(d.get("total", 0)))
        return self.sai(200, {"ok": True, "cancelar": o["cancelar"]})

    def receber(self, q, dados):
        with trava:
            o = ops.get(q.get("op", "")); h = q.get("h", ""); i = int(q.get("i", "0"))
            if not o or o["estado"] != "studio" or o["cmd"] != "receive" or o["alvo"] != q.get("sessao"): return self.sai(403)
            if not h.isalnum() or len(h) > 40 or not 0 < i <= 2000: return self.sai(400)
            r = recebidos.setdefault(o["id"], {})
            if sum(len(t) for p in r.values() for t in p.values()) + len(dados) > LIMITE_RECEBIDO: return self.sai(413)
            r.setdefault(h, {})[i] = dados.decode("utf-8")
            if h == "fim": mudar(o["id"], estado="montar", msg="montando no Blender")
            else: o["visto"] = time.time()
        self.sai(200, {"ok": True})


def cancelar(i):
    with trava:
        o = ops.get(i)
        if not o: return None
        if o["estado"] in ("fila", "aguardando", "montar"): mudar(i, estado="cancelado", msg="cancelado")
        elif o["estado"] == "studio": o["cancelar"] = True
        return o

def ocupado_por(): return dono["sessao"] if time.time() - dono["visto"] < 180 else ""

def ligar():
    global servidor
    if not servidor:
        servidor = Servidor(("127.0.0.1", PORTA), Rotas)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()

def desligar():
    global servidor
    if servidor: servidor.shutdown(); servidor.server_close(); servidor = None

def publicar(novo, op=""):
    """Troca o lote em oferta. Devolve False se o Studio ainda está importando o anterior."""
    global lote
    ligar()
    with trava:
        if ocupado_por(): return False
        al, jogo = escolher_destino(str((ops.get(op) or {}).get("args", {}).get("studio") or ""))
        velha = ops.get(lote.get("op", ""))
        if velha and velha["estado"] not in FINAIS: mudar(velha["id"], estado="cancelado", msg="substituído por um envio mais novo")
        lote = dict(novo, op=op, alvo=al, jogo=jogo)
        dono.update(sessao="", visto=0.0, fim=False)
        retorno.update(msg="Pronto. Esperando o Studio (ligue o plugin MeshRelay)", feito=0, total=0, fim=False, erros=[])
    return True

def limpar():
    global lote
    with trava: lote = VAZIO; ops.clear(); recebidos.clear(); destino.update(sessao="", jogo="")
