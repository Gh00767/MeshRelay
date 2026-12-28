<p align="center"><img src="docs/brand/banner.png" alt="MeshRelay - Connect. Create. Sync." width="100%"></p>

# MeshRelay
**Connect. Create. Sync.** A free, open-source bridge between Blender and Roblox Studio. [Português](README.pt-BR.md) · [Download](https://github.com/Gh00767/MeshRelay/releases/latest)

**Edit a model in Blender and its linked instances in Roblox update, without re-syncing the whole world.** Every copy keeps its own place, rotation and scale.

![One edit in Blender updates every copy in Studio](media/demos/live-sync.gif)

## Features
- Blender to Studio: objects or collections, hierarchy, pivots, UVs, vertex colours, colour and PBR textures, baking of procedural materials (256/512/1024).
- Studio to Blender: export the selection, edit it, send it back.
- Updates the linked model instead of creating duplicates; unchanged meshes and textures are reused. Scripts, attributes and welds you added stay.
- *Live Sync*: new compatible objects appear in Studio without a click (scope: scene, collection or selection). Also *Manual* and *On save*, with pause.
- Copies made in Studio receive geometry and colour updates and keep their own placement, properties and scripts.
- Rigs (Motor6D R6, AnimationConstraint R15) to Blender and animations back.
- A `meshrelay` command line so AI agents and scripts can operate it, behind your permission and an asset budget.

The interface is in Portuguese.

## Screenshots
| Before | After one edit in Blender |
|---|---|
| ![Before](docs/screenshots/studio-before.jpg) | ![After](docs/screenshots/studio-after.jpg) |

![Blender before and after](docs/screenshots/blender-before-after.jpg)

**Blender panel with Live Sync on**
![Blender with MeshRelay](docs/screenshots/blender-before.png)

| Unified installer | Connected | Sync options | Automation | Animations |
|---|---|---|---|---|
| <img src="docs/screenshots/installer.png" width="200"> | <img src="docs/screenshots/studio-connected.png" width="160"> | <img src="docs/screenshots/panel-sync.png" width="160"> | <img src="docs/screenshots/panel-automation.png" width="160"> | <img src="docs/screenshots/panel-animations.png" width="160"> |

![Materials, rigging and animation preview](docs/screenshots/studio-tabs.jpg)

## Quick install
Windows. Download **MeshRelay-4.0.1-installer.zip** from the [latest release](https://github.com/Gh00767/MeshRelay/releases/latest), extract it, close Blender and Studio, double-click **MeshRelay Setup.cmd** and press *Instalar* (install). No administrator rights. The same window repairs and uninstalls, and moves a previous version (including *Blender Bridge*) to a backup folder.

Components only: `meshrelay.zip` (Blender, *Install from Disk*) and `MeshRelay.rbxmx` (copy to the Studio plugins folder).

**Requirements:** Windows (macOS untested), Blender 5.2 (the only version tested), Roblox Studio, Python 3 for the command line.

From source: `python gerar.py`, then run the installer.

## Quick connect
1. Blender: enable **MeshRelay** in *Edit > Preferences > Add-ons* if needed (sidebar, `N`).
2. Studio: restart, open *Plugins > MeshRelay*, click **Conectar**, accept the request to access `localhost`.
3. To publish new meshes and textures, Studio must allow plugins to create assets.

After the first time the connection comes back by itself. If you disconnect on purpose, it stays off.

## Usage example
1. Open `examples/low_poly_tree.blend` (or append it to your scene).
2. Press *Enviar seleção*, then import it in Studio.
3. Duplicate the tree around your map with `Ctrl+D`.
4. Change the crown in Blender and leave Edit Mode: all copies update where they stand.

![Workflow](media/demos/workflow.gif)

## Free example models
![Gallery](media/gallery.png)

In [`examples/`](examples): sword, low-poly tree, medieval house, wooden chest, mossy rock, street lamp and a simple rigged character (rigid parts on bones, not skinned). Released as **CC0**. `examples/make_examples.py` regenerates them.

## Sync
- Blender to Studio: select and press *Enviar seleção*. Studio shows what arrived and how many assets it would create; nothing is published until you click or grant a budget.
- Studio to Blender: select in Studio and press *Enviar ao Blender*. Objects that already exist in Blender keep their Blender geometry and material; position and name are updated.
- Live Sync modes: *Manual*, *On save*, *Live*, plus pause and resume.

## AI automation
Turn on *Agentes podem operar* in the plugin's Automation tab, then use the `meshrelay` command ([guide](docs/AGENTS.md)). New assets need a budget or a click.

## Compatibility of old links
Models linked with Blender Bridge 3.0 keep working: the internal identifiers (`BB_*` attributes, `BlenderBridge` tag, port 47811) were intentionally not renamed.

## What has been tested
Automated: add-on, local server and CLI against a simulated Studio; rig/animation round trip with data captured from a real Studio.
In a real Studio (empty Baseplate, Blender 5.2, real asset uploads): connect, disconnect, reconnect, Blender restart; grouped model with hierarchy, transforms, UVs and textures; update without duplicates; receive back into Blender; Live, pause/resume and on-save; geometry edit; R6 rig to Blender and an animation back, played in edit mode; command line, permission and asset-budget refusal; save, reopen and Play.
4.0.1, also in a real Studio: automatic creation, six linked copies updated, reconnection after killing Blender and Studio, intentional disconnect, save and reopen.
The screenshots above come from a real session: Live with collection scope, vertex colours, one geometry and colour edit reaching six instances.
**Not tested in a real Studio:** Live with selection scope (automated only), R15 (automated only), procedural baking, macOS, group-owned games, very large scenes.

## Limitations
- Publishing meshes and textures creates assets on your Roblox account or group.
- Studio only lets a plugin read meshes and images that you, the experience owner or your group own.
- A colour changed in Studio is not applied to an object that already exists in Blender.
- Studio to Blender is manual (no live sync in that direction).
- The asset budget and the agent permission are not remembered after Studio closes.
- Creating a model in Live still needs asset budget (Automation tab) or a click for new meshes and textures.
- Moving a whole collection or group in Blender changes the content of every copy, not their placement.
- An unsaved place (`Place1`) does not reconnect by itself.
- Changes still waiting when Blender is closed may not be re-sent; press *Atualizar*.
- Unions and Terrain have no geometry API: a Union arrives as a box and its geometry is not overwritten.
- Geometry edited in Edit Mode is sent when you leave Edit Mode.
- No temporary mesh preview. Skinned meshes are not transferred. Constraints other than rig joints are not transferred.
- Animations are saved as KeyframeSequence in `AnimSaves`; publish them with Studio's own tools.
- One Blender instance at a time (port 47811, local machine only).

## Troubleshooting
- *Port busy*: close the other Blender.
- *Studio not connected*: open the plugin and click **Conectar**; accept the `localhost` permission. Studio refuses IP addresses such as 127.0.0.1, so the plugin uses `localhost`.
- *Cannot create assets*: enable asset creation for plugins in Studio.
- *Agent gets "waiting"* (exit code 2): click import in Studio, or grant permission in the Automation tab.

## Build and test
    python gerar.py
    blender -b --factory-startup --python tests/testar_blender.py
    blender -b --factory-startup --python tests/testar_ponte.py
    blender -b --factory-startup --python tests/testar_animacao.py
    blender -b --factory-startup --python tests/testar_ui.py

## Not affiliated
Not affiliated with or endorsed by the Blender Foundation or Roblox Corporation. "Blender" and "Roblox" are trademarks of their owners.

## License and credits
Code: [GPL-3.0-or-later](LICENSE). Example models in `examples/`: CC0. Developed and maintained by Gh00767 with AI assistance (Claude by Anthropic).
