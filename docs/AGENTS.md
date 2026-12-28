# Using MeshRelay from an AI agent or script
Blender must be open with the add-on enabled. Windows: `automation/meshrelay.cmd`; elsewhere `python automation/meshrelay.py`. (`bb` still works.) Everything stays on localhost.

| Command | What it does |
|---|---|
| `status` / `list` / `models` | connection, Blender contents, linked models in Studio |
| `send --objects A B` or `--collection C` | Blender to Studio (`--scale`, `--group`, `--no-textures`) |
| `update` | resend linked models |
| `receive [--models A]` | Studio to Blender |
| `materials` / `bake --objects A --size 512` | list materials, turn procedural materials into images |
| `rig [--models Name]` / `anim [--rig R] [--action A]` | rig to Blender, Action to AnimSaves |
| `sync on|off|pause|resume|now`, `sync --mode manual|salvar|live` | synchronisation |
| `pending`, `ops`, `op ID`, `cancel ID` | state, progress, cancel |

Output is JSON. Exit code: 0 ok, 1 error, 2 waiting for a human click in Studio. Commands that need Studio are refused until the user enables *agents may operate* in the plugin; creating new assets also needs a budget (0, 10, 25 or 100 per session) or a click. Do not try to work around either. With two Studios open, pass `--studio`.
