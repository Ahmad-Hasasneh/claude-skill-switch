---
name: skill-switch
description: Turns rarely-used plugin packs (language servers, Apple/iOS, UiPath, MCP/plugin/agent-SDK dev, code-modernization, playground and any pack the user added a rule for) on or off per project to save context tokens. Use when a task needs a pack that is switched off, when the user asks which packs are on, asks to turn a pack on or off, or asks to set up skill-switch.
---

# skill-switch

A SessionStart hook runs `switch.py auto`. It scans the git project and writes the packs
that project needs into `<project>/.claude/settings.local.json` (kept out of git). Only
packs that have a rule are managed; every other pack is left alone.

Run the script with `python3`; where that is missing (often on Windows), use `python`.

```bash
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/switch.py" <command>
```

## When a task needs a pack that is off

```bash
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/switch.py" on <pack>   # e.g. swift-lsp, mcp-server-dev
```

It stays on for that project (pinned). Do not ask before switching. Then tell the user in
one short line: "Turned on <pack>. Type /reload-plugins to use it now." Claude cannot run
/reload-plugins itself.

## Other commands

- `status`: what is on and off here.
- `off <pack>`: pin a pack off for this project.
- `reset <pack>`: undo a pin, back to automatic.
- `init`: first-time setup. Turns every managed pack off by default, for every project, and
  saves a backup of the settings file first. Run it only when the user asks to set up
  skill-switch, and tell them where the backup is.
- `selftest`: run the built-in check.

Outside a git project, `on` and `off` change the default for every project
(`~/.claude/settings.json`); the automatic hook writes nothing there.

## Rules for other packs

Built-in rules cover the packs listed in `scripts/switch.py`. The user can add their own in
`~/.claude/skill-switch-rules.json`: a pack id, then a file-name pattern and a pattern looked
for in dependency files (either can be `null`):

```json
{ "my-pack@my-marketplace": ["\\.ext$", null] }
```

## Undo everything

Restore `~/.claude/settings.json.skill-switch.backup` (made by `init`), then uninstall this plugin.
