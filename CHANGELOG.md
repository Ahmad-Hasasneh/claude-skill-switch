# Changelog

## 1.0.0

First public version.

- Packaged as a Claude Code plugin: a session-start hook, the `skill-switch` skill and the `/skill-switch:packs` command.
- Only packs that are installed are managed.
- Your own rules in `~/.claude/skill-switch-rules.json`.
- Works from any user account and honours `CLAUDE_CONFIG_DIR`.
- VS Code sidebar finds the plugin and Python by itself, with settings to override both.
