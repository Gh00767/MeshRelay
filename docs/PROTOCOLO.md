# Protocolo 2
O Blender serve em `127.0.0.1:47811 (o plugin usa http://localhost:47811, porque o Studio bloqueia IP literal)`; o Studio pergunta. Cabeçalho `X-Blender-Bridge: 2`, Host exato e sem Origin; senão 403.

| Rota | Uso |
|---|---|
| GET /estado | `{formato,id,resumo,blocos,ocupado,feito}` a cada 2 s |
| GET /bloco?id=&h=&i= | parte `i` (de 1) do dado `h`; `h=lote` é a descrição |
| POST /reivindicar | `{id,sessao}` → `{ok}`: um Studio por vez |
| POST /resultado | `{id,sessao,msg,feito,total,fim,erros}` |

**Lote:** `{formato:2, nos, malhas, imagens, materiais, presentes}`
- nó: `{uid,nome,tipo,cf[12] relativo ao pai,pecas,filhos,colisao?,attrs?}`
- peça: `{chave,malha,mat,centro,tam,dupla?,cor?}`; uma por material do objeto
- malha (`m`+sha1): caixa 10×10×10 centrada; `v,f,n,fn` e, se houver, `c,fc` (cor por face) ou `u,fu` (UV)
- imagem (`i`+sha1): RGBA em base64, até 1024×1024
- `presentes`: ids que ainda existem no .blend mas não foram enviados; não são apagados no Studio

**Eixos:** Roblox(x,y,z) = Blender(-x,z,y). 1 unidade = 1 stud (mudável no painel).

**No Studio:** nó = Model com etiqueta `BlenderBridge` e atributos `BB_Id, BB_Nome, BB_Rel, BB_Dono`; peça = MeshPart com `BB_Chave, BB_Malha, BB_Mat, BB_Centro, BB_Tam` e os últimos valores aplicados (`BB_Cor`…). Propriedade com valor diferente do último aplicado foi mudada à mão e é mantida.

## 3.0 additions
- `GET /estado?sessao&jogo&agentes&saldo` also returns `op` and, when Blender asks Studio for something, `pedido` {op, cmd, origem, args}.
- `GET /op?id`, `GET /ops`, `GET /status`.
- `POST /comando` {cmd: send|update|receive|sync|list|models|cancel, args}: always treated as an agent.
- `POST /pedido` {op, sessao, fim, sucesso, msg, resultado}: Studio's answer.
- `POST /receber?op&sessao&h&i`: chunks of a Studio export; `h=fim` closes it.

## 4.0.1 additions
- `GET /memoria`, `POST /memoria` {parte, chave, valor}: what survives restarts (live mode per .blend, intentional disconnect, place allowed to reconnect). Works without a registered session. Agent permission and budget are never stored.
- A lot lists new objects in `novos`; an operation carries `por` (who turned Live on).
