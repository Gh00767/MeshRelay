<p align="center"><img src="docs/brand/banner.png" alt="MeshRelay - Connect. Create. Sync." width="100%"></p>

# MeshRelay
**Connect. Create. Sync.** Ponte livre e gratuita entre o Blender e o Roblox Studio, para qualquer jogo. [English](README.md) · [Baixar](https://github.com/Gh00767/MeshRelay/releases/latest)

**Edite o modelo no Blender e as instâncias vinculadas no Roblox se atualizam, sem ressincronizar o mundo inteiro.** Cada cópia mantém posição, rotação e escala.

![Uma edição atualiza todas as cópias](media/demos/live-sync.gif)

## O que faz
- Blender → Studio: objetos ou coleções, hierarquia, pivôs, UVs, cor por vértice, texturas PBR, conversão de material procedural (256/512/1024).
- Studio → Blender: exportar a seleção, editar e devolver.
- Atualiza o modelo vinculado sem duplicar; o que não mudou é reaproveitado. Scripts, atributos e soldas continuam.
- Live Sync: objeto novo compatível aparece no Studio sem clique (escopo: cena, coleção ou seleção). Também Manual e Ao salvar, com pausa.
- Cópias feitas no Studio recebem geometria e cor novas e mantêm posição, propriedades e scripts próprios.
- Rigs (R6, R15) viram armadura no Blender; animações vão e voltam.
- Linha de comando `meshrelay` para agentes de IA e scripts ([guia](docs/AGENTS.md)).

## Capturas
| Antes | Depois de uma edição no Blender |
|---|---|
| ![Antes](docs/screenshots/studio-before.jpg) | ![Depois](docs/screenshots/studio-after.jpg) |

![Painel no Blender com Live Sync](docs/screenshots/blender-before.png)

| Instalador | Conectado | Sincronização | Automação | Animações |
|---|---|---|---|---|
| <img src="docs/screenshots/installer.png" width="200"> | <img src="docs/screenshots/studio-connected.png" width="160"> | <img src="docs/screenshots/panel-sync.png" width="160"> | <img src="docs/screenshots/panel-automation.png" width="160"> | <img src="docs/screenshots/panel-animations.png" width="160"> |

![Materials, rigging and animation preview](docs/screenshots/studio-tabs.jpg)

## Modelos de exemplo (CC0)
![Galeria](media/gallery.png)

Em [`examples/`](examples): espada, árvore low-poly, casa medieval, baú, rocha com musgo, poste e um personagem com rig simples (partes rígidas em ossos, sem skin).

## Instalar
Baixe **MeshRelay-4.0.1-installer.zip** na [última release](https://github.com/Gh00767/MeshRelay/releases/latest), extraia, feche o Blender e o Studio, dê dois cliques em **MeshRelay Setup.cmd** e clique em *Instalar*. Não precisa de administrador. A mesma janela repara e desinstala; a versão anterior (inclusive Blender Bridge) vai para uma pasta de backup.

A partir do código-fonte, rode antes `python gerar.py`.

## Conectar
1. Blender: se o instalador não ativou, ative **MeshRelay** em *Edit > Preferences > Add-ons* (painel na lateral, tecla N).
2. Studio: reinicie, abra *Plugins > MeshRelay*, clique em **Conectar** e aceite o acesso a `localhost`.
3. Para criar malhas e texturas, permita que plugins criem assets.

Você só clica em **Conectar** na primeira vez: a conexão volta sozinha após queda ou reinício do Blender ou do Studio. Se desconectar de propósito, continua desligado. Permissão de agentes e saldo sempre começam desligados.

## Sincronizar
- Blender → Studio: selecione e clique em *Enviar seleção*. O Studio mostra o que chegou e quantos assets criaria; nada é publicado sem clique ou saldo liberado.
- Studio → Blender: selecione no Studio e clique em *Enviar ao Blender*. O que já existe no Blender mantém geometria e material; posição e nome são atualizados.
- Live Sync: *Manual*, *Ao salvar* ou *Live*, com pausar e retomar.

## Automação por IA
Ligue *Agentes podem operar* na aba Automação e use o comando `meshrelay` ([guia](docs/AGENTS.md)). Asset novo exige saldo ou clique.

## Testado
Automatizado: complemento, servidor e comandos contra um Studio simulado; rig e animação com dados de um Studio real.
Em Studio real (Baseplate vazia, Blender 5.2, com publicação de assets): conectar, desconectar, reconectar e reiniciar o Blender; modelo agrupado com hierarquia, transformações, UVs e texturas; atualizar sem duplicar; receber de volta; Live, pausar/retomar e ao salvar; edição de geometria; rig R6 e animação tocando em modo de edição; linha de comando, recusa de permissão e de saldo; salvar, reabrir e Play.
Na 4.0.1, também em Studio real: criação automática, seis cópias vinculadas atualizadas, reconexão após encerrar Blender e Studio, desconexão intencional, salvar e reabrir.
**Não testado em Studio real:** criação automática com escopo de seleção (só automatizado), R15 (só automatizado), conversão de material procedural, macOS, jogos de grupo, cenas muito grandes.

## Limitações
- Publicar cria assets na sua conta ou grupo.
- O Studio só deixa o plugin ler malhas e imagens suas, do dono da experiência ou do grupo.
- Cor alterada no Studio não é aplicada a um objeto que já existe no Blender.
- Studio → Blender é manual.
- O saldo de assets e a permissão de agentes não são lembrados depois de fechar o Studio.
- Criar modelo no Live ainda precisa de saldo (aba Automação) ou clique para malha e textura novas.
- Mover uma coleção ou grupo inteiro no Blender muda o conteúdo de todas as cópias, não o lugar delas.
- Lugar não salvo (`Place1`) não reconecta sozinho.
- Alterações ainda pendentes ao fechar o Blender podem não ser reenviadas; use *Atualizar*.
- Union e Terrain não têm API de geometria.
- Geometria editada vai ao sair do Modo Edição.
- Sem prévia temporária de malha; malha com skin não é transferida.
- Um Blender por vez (porta 47811, só na própria máquina).

## Problemas comuns
Porta ocupada: feche o outro Blender. Studio não conecta: clique em Conectar e aceite a permissão. Agente parado em "aguardando": confirme no Studio ou libere na aba Automação.

## Licença e créditos
Código: [GPL-3.0-or-later](LICENSE). Modelos de exemplo em `examples/`: CC0. Desenvolvido por Gh00767 com assistência de IA (Claude, da Anthropic).

Sem vínculo com a Blender Foundation ou a Roblox Corporation.
