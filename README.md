# Skill Switch for Claude Code

Every plugin pack you install adds its list of skills to every chat, even in projects that never use it. Skill Switch turns the rarely-used packs on only where they are needed, so each chat starts with fewer tokens used.

- **Automatic.** When a session starts in a git project, it looks at the project's files and turns on the packs that project needs (a Swift project gets the Swift packs, and so on).
- **A VS Code sidebar.** One switch per pack, with the number of tokens each pack costs and how much the packs that are off save you.
- **By hand when you want.** Ask Claude to turn a pack on or off, or type `/skill-switch:packs` to see the list.

> **Unofficial.** This project is not made or supported by Anthropic.

## Requirements

- Claude Code with plugins.
- Python 3.10 or newer (only the standard library is used) and git.
- For the sidebar: VS Code 1.85 or newer, or an editor built on it.

## Install

### 1. The plugin

At the prompt of a Claude Code session:

```
/plugin marketplace add Ahmad-Hasasneh/claude-skill-switch
/plugin install skill-switch@claude-skill-switch
```

Or from a shell:

```
claude plugin marketplace add Ahmad-Hasasneh/claude-skill-switch
claude plugin install skill-switch@claude-skill-switch
```

From the next session on, packs are switched automatically in every git project.

### 2. First-time setup (optional)

Ask Claude: **"set up skill-switch"**. This turns the managed packs off by default for every folder, not only git projects. Your settings file is backed up first as `~/.claude/settings.json.skill-switch.backup`.

### 3. The VS Code sidebar (optional)

```
git clone https://github.com/Ahmad-Hasasneh/claude-skill-switch
cd claude-skill-switch/vscode
npx @vscode/vsce package
code --install-extension skill-packs-1.0.0.vsix
```

A **Skill Packs** icon appears in the activity bar. The sidebar uses the plugin from step 1, so install that first.

## Use

- Change a switch in the sidebar, or ask Claude ("turn on swift-lsp", "which packs are on?").
- After any change, type `/reload-plugins` in Claude to apply it in the open session.
- A pack you switch by hand stays that way for the project. **Back to automatic** in the sidebar undoes it.

## Which packs are managed

Only packs that have a rule and are installed on your machine. Every other pack is left alone. The built-in rules, in [`scripts/switch.py`](scripts/switch.py), cover the official language-server packs (TypeScript, Python, Go, Rust, Java, Kotlin, Swift, C/C++, C#, Ruby, Lua), MCP, plugin and Agent SDK development, code modernization, playground, and a few community packs (Apple, Liquid Glass, UiPath).

Add your own rules in `~/.claude/skill-switch-rules.json`: the pack's id, then a pattern for file names and a pattern looked for in dependency files (`package.json`, `pyproject.toml` and the like). Either can be `null`.

```json
{
  "my-pack@my-marketplace": ["\\.ext$", null],
  "other-pack@my-marketplace": [null, "some-library"]
}
```

## What it changes on your machine

- `<project>/.claude/settings.local.json`: the `enabledPlugins` entries of managed packs. The file is added to the project's `.git/info/exclude`, so it is never committed.
- `~/.claude/skill-switch-state.json`: the packs you switched by hand, per project.
- `~/.claude/settings.json`: only when you run the first-time setup, or switch a pack outside a git project.

Nothing leaves your machine. `CLAUDE_CONFIG_DIR` is honoured.

## Uninstall

1. If you ran the first-time setup, restore `~/.claude/settings.json.skill-switch.backup`.
2. `/plugin uninstall skill-switch@claude-skill-switch`
3. `code --uninstall-extension ahmad-hasasneh.skill-packs`
4. Delete `~/.claude/skill-switch-state.json` and, if you made one, `~/.claude/skill-switch-rules.json`.

## Supported systems

| | Plugin | Sidebar |
| --- | --- | --- |
| macOS | Tested | Tested (VS Code) |
| Linux | Self-check runs in CI | Not tested by the author |
| Windows | Self-check runs in CI | Not tested by the author |

Known limits:

- The token numbers are estimates (about four characters per token) and do not count MCP tools.
- On Windows, if `python3` opens the Microsoft Store, set `skillPacks.pythonPath` in VS Code to your real Python.
- The list of installed packs is read from a Claude Code file that is not a documented interface, so a future Claude Code version may need an update here.

## Development

```
python3 scripts/switch.py selftest
claude plugin validate .
claude --plugin-dir .
```

## Credits

The icon uses the "toggle-right" symbol from [Lucide](https://lucide.dev) (ISC License, © Lucide Contributors), recoloured.

## License

[MIT](LICENSE)
