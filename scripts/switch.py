#!/usr/bin/env python3
"""skill-switch: turn rarely-used plugin packs on/off per project to save context tokens.

  switch.py auto            SessionStart hook: detect what the project needs, write
                            <project>/.claude/settings.local.json enabledPlugins
  switch.py on  <plugin>    force a pack on for this project (sticky)
  switch.py off <plugin>    force a pack off for this project (sticky)
  switch.py reset <plugin>  undo a manual on/off, back to automatic
  switch.py status          show managed packs for this project
  switch.py init            turn managed packs off globally (backs up settings.json)
  switch.py selftest        run the built-in check
"""
import glob, json, os, re, shutil, subprocess, sys, tempfile

# Claude Code's own folder: $CLAUDE_CONFIG_DIR, else ~/.claude
CONFIG = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
USER_SETTINGS = os.path.join(CONFIG, "settings.json")
INSTALLED = os.path.join(CONFIG, "plugins", "installed_plugins.json")
STATE = os.path.join(CONFIG, "skill-switch-state.json")  # sticky on/off per project
USER_RULES = os.path.join(CONFIG, "skill-switch-rules.json")  # your own rules, same shape as below

OFF = "@claude-plugins-official"
# plugin id -> (file-name regex, text in dependency files). Simple name and text matching:
# when a project's pack is missed, add a rule to skill-switch-rules.json, as a JSON list:
#   { "my-pack@my-marketplace": ["\\.ext$", null] }
BUILT_IN = {
    "uipath@uipath-marketplace": (r"\.xaml$|\.uipx$", r"studioVersion|UiPath"),
    "apple-skills@apple-skills": (r"\.swift$|^Package\.swift$|\.xcodeproj$|\.xcworkspace$", None),
    "liquid-glass@liquid-glass-skills": (r"\.swift$|\.xcodeproj$", None),
    "swift-lsp" + OFF: (r"\.swift$", None),
    "kotlin-lsp" + OFF: (r"\.kts?$", None),
    "jdtls-lsp" + OFF: (r"\.java$|^pom\.xml$", None),
    "gopls-lsp" + OFF: (r"^go\.mod$|\.go$", None),
    "rust-analyzer-lsp" + OFF: (r"^Cargo\.toml$|\.rs$", None),
    "clangd-lsp" + OFF: (r"\.(c|cc|cpp|cxx|h|hpp)$|^CMakeLists\.txt$", None),
    "csharp-lsp" + OFF: (r"\.(cs|csproj|sln)$", None),
    "typescript-lsp" + OFF: (r"\.(ts|tsx|js|jsx|mjs)$|^package\.json$|^tsconfig\.json$", None),
    "pyright-lsp" + OFF: (r"\.py$|^pyproject\.toml$", None),
    "ruby-lsp" + OFF: (r"\.rb$|^Gemfile$", None),
    "lua-lsp" + OFF: (r"\.lua$", None),
    "code-modernization" + OFF: (r"\.(cbl|cob|cpy|jcl|pli|rpgle)$", None),
    "mcp-server-dev" + OFF: (None, r"modelcontextprotocol|fastmcp|\bmcp\b"),
    "mcp-tunnels" + OFF: (None, r"modelcontextprotocol|fastmcp"),
    "agent-sdk-dev" + OFF: (None, r"claude-agent-sdk|claude_agent_sdk"),
    "plugin-dev" + OFF: (r"^\.claude-plugin$", None),
    "playground" + OFF: (None, None),  # manual only
}
DEP_FILES = {"package.json", "pyproject.toml", "requirements.txt", "project.json", "go.mod", "Cargo.toml", "Gemfile"}
SKIP = {".git", "node_modules", ".venv", "venv", "build", "dist", "Pods", "DerivedData", ".next", "target", "vendor", "__pycache__"}


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def managed():
    """Built-in rules plus the person's own, kept only for packs that are installed."""
    own = load(USER_RULES, {})
    own = {p: tuple(r) for p, r in own.items() if isinstance(r, list) and len(r) == 2} if isinstance(own, dict) else {}
    installed = load(INSTALLED, {}).get("plugins", {})
    return {p: r for p, r in {**BUILT_IN, **own}.items() if p in installed}


RULES = managed()


def scan(root, max_depth=3, max_files=20000):
    names, dep_text, seen = set(), "", 0
    base = root.rstrip(os.sep).count(os.sep)
    for d, dirs, files in os.walk(root):
        depth = d.count(os.sep) - base
        names.update(x for x in dirs if x == ".claude-plugin" or x.endswith((".xcodeproj", ".xcworkspace")))
        dirs[:] = [x for x in dirs if x not in SKIP and depth < max_depth]
        for f in files:
            names.add(f)
            if f in DEP_FILES or f.endswith(".csproj"):
                try:
                    with open(os.path.join(d, f), encoding="utf-8", errors="ignore") as fh:
                        dep_text += fh.read(200000)
                except OSError:
                    pass
        seen += len(files)
        if seen > max_files:
            break
    return names, dep_text


def detect(root):
    names, dep_text = scan(root)
    want = {}
    for plugin, (name_re, text_re) in RULES.items():
        hit = bool(name_re and any(re.search(name_re, n) for n in names))
        hit = hit or bool(text_re and re.search(text_re, dep_text))
        want[plugin] = hit
    return want


def project_root(start):
    try:
        out = subprocess.run(["git", "-C", start, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def apply(root, want):
    """Write managed keys only; leave everything else in settings.local.json alone."""
    sticky = load(STATE, {}).get(root, {})
    want = {**want, **sticky}
    path = os.path.join(root, ".claude", "settings.local.json")
    data = load(path, {})
    ep = data.setdefault("enabledPlugins", {})
    changed = {p: v for p, v in want.items() if ep.get(p) != v}
    if changed:
        ep.update(changed)
        save(path, data)
        exclude = os.path.join(root, ".git", "info", "exclude")  # never commit it
        try:
            text = open(exclude).read() if os.path.exists(exclude) else ""
            if ".claude/settings.local.json" not in text:
                with open(exclude, "a") as f:
                    f.write("\n.claude/settings.local.json\n")
        except OSError:
            pass
    return changed


def start_dir():
    if os.environ.get("CLAUDE_PROJECT_DIR"):
        return os.environ["CLAUDE_PROJECT_DIR"]
    if not sys.stdin.isatty():
        try:
            return json.load(sys.stdin).get("cwd") or os.getcwd()
        except (json.JSONDecodeError, ValueError):
            pass
    return os.getcwd()


def short(p):
    return p.split("@")[0]


def cmd_auto():
    root = project_root(start_dir())
    if not root:  # not a repo: keep global defaults, write nothing
        return
    changed = apply(root, detect(root))
    on = [short(p) for p, v in changed.items() if v]
    if on:  # only worth a reload when something the session lacks was switched on
        print(f"skill-switch turned on packs for this project: {', '.join(on)}. "
              "Tell the user in one short line to type /reload-plugins to use them now.")


def resolve(plugin):
    known = set(RULES) | set(load(USER_SETTINGS, {}).get("enabledPlugins", {}))
    match = [p for p in known if p == plugin or short(p) == plugin]
    if not match:
        sys.exit(f"Unknown pack '{plugin}'. Known: {', '.join(sorted(short(p) for p in known))}")
    return match


def front(path):
    """(name, description) from a markdown file's frontmatter; first body line if no description."""
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            text = f.read(20000)
    except OSError:
        return "", ""
    m = re.match(r"---\s*\n(.*?)\n---\s*\n?(.*)", text, re.S)
    if not m:
        return "", next((x.strip() for x in text.split("\n") if x.strip()), "")[:200]
    lines, out = m.group(1).split("\n"), {}
    for i, line in enumerate(lines):
        k = re.match(r"(name|description):\s*(.*)", line)
        if not k:
            continue
        val = k.group(2).strip()
        if val in ("", ">", ">-", ">+", "|", "|-", "|+"):  # folded/block value on the next lines
            block = []
            for nxt in lines[i + 1:]:
                if nxt.strip() and not nxt.startswith((" ", "\t")):
                    break
                block.append(nxt.strip())
            val = " ".join(x for x in block if x)
        out[k.group(1)] = val.strip("\"'")
    desc = out.get("description") or next((x.strip() for x in m.group(2).split("\n") if x.strip()), "")[:200]
    return out.get("name", ""), desc


def pack_info(pid):
    """(about, item count, tokens its listing costs per chat). An estimate: chars/4 of the
    name+description lines Claude Code lists for skills, commands and agents; MCP tools not counted."""
    entries = load(INSTALLED, {}).get("plugins", {}).get(pid) or []
    path = next((e.get("installPath") for e in entries if e.get("scope") == "user"), None)
    path = path or (entries[0].get("installPath") if entries else None)
    if not path or not os.path.isdir(path):
        return "", 0, 0
    about = load(os.path.join(path, ".claude-plugin", "plugin.json"), {}).get("description", "")
    files = (glob.glob(os.path.join(path, "skills", "*", "SKILL.md"))
             + glob.glob(os.path.join(path, "commands", "*.md"))
             + glob.glob(os.path.join(path, "agents", "*.md")))
    chars = 0
    for f in files:
        name, desc = front(f)
        chars += len(name or os.path.basename(f)) + min(len(desc), 1536) + 12
    return about if isinstance(about, str) else "", len(files), chars // 4


def cmd_reset(plugin):
    """Undo a manual on/off for this project, so the pack is automatic again."""
    pid = resolve(plugin)[0]
    root = project_root(os.getcwd())
    if not root:
        sys.exit("No project is open, so there is nothing to reset.")
    state = load(STATE, {})
    state.get(root, {}).pop(pid, None)
    save(STATE, state)
    if pid not in RULES:  # core pack: drop the project override so the default applies again
        path = os.path.join(root, ".claude", "settings.local.json")
        data = load(path, {})
        if data.get("enabledPlugins", {}).pop(pid, None) is not None:
            save(path, data)
    apply(root, detect(root))
    print(f"{short(pid)} is automatic again for {os.path.basename(root)}. Type /reload-plugins to apply.")


def cmd_force(plugin, value):
    match = resolve(plugin)
    root = project_root(os.getcwd())
    if root:  # pin for this project
        state = load(STATE, {})
        state.setdefault(root, {})[match[0]] = value
        save(STATE, state)
        apply(root, detect(root))
        where = os.path.basename(root)
    else:  # no project: change the default for everywhere
        data = load(USER_SETTINGS, None)
        if data is None:
            sys.exit("Could not read ~/.claude/settings.json")
        data.setdefault("enabledPlugins", {})[match[0]] = value
        save(USER_SETTINGS, data)
        where = "all projects (default)"
    print(f"{short(match[0])} is now {'ON' if value else 'OFF'} for {where}. Type /reload-plugins to apply.")


def effective(root):
    ep = dict(load(USER_SETTINGS, {}).get("enabledPlugins", {}))
    if root:  # same precedence as Claude Code: project shared, then project local
        for f in ("settings.json", "settings.local.json"):
            ep.update(load(os.path.join(root, ".claude", f), {}).get("enabledPlugins", {}))
    return ep


def cmd_status(as_json=False):
    root = project_root(os.getcwd())
    ep = effective(root)
    if as_json:
        sticky = load(STATE, {}).get(root, {}) if root else {}
        packs = []
        for p, v in sorted(ep.items(), key=lambda kv: short(kv[0])):
            about, items, tokens = pack_info(p)
            packs.append({"id": p, "name": short(p), "on": bool(v), "auto": p in RULES,
                          "pinned": p in sticky, "about": about, "items": items, "tokens": tokens})
        print(json.dumps({"project": os.path.basename(root) if root else None, "packs": packs}))
        return
    on = sorted(short(p) for p, v in ep.items() if v)
    off = sorted(short(p) for p, v in ep.items() if not v)
    print(f"Project: {os.path.basename(root) if root else 'none (default packs)'}")
    print(f"ON  ({len(on)}): {', '.join(on)}")
    print(f"OFF ({len(off)}): {', '.join(off)}")


def cmd_init():
    data = load(USER_SETTINGS, None)
    if data is None:
        sys.exit("Could not read ~/.claude/settings.json")
    backup = USER_SETTINGS + ".skill-switch.backup"
    if not os.path.exists(backup):
        shutil.copy2(USER_SETTINGS, backup)
    ep = data.setdefault("enabledPlugins", {})
    changed = [short(p) for p in RULES if ep.get(p) is not False]
    for p in RULES:
        ep[p] = False
    save(USER_SETTINGS, data)
    print(f"Turned off globally: {', '.join(changed) or 'nothing (already done)'}. Backup: {backup}")


def selftest():
    global STATE, RULES
    RULES = dict(BUILT_IN)  # the check does not depend on what this machine has installed
    with tempfile.TemporaryDirectory() as t:
        STATE = os.path.join(t, "state.json")
        repo = os.path.join(t, "app")
        os.makedirs(os.path.join(repo, "Sources"))
        open(os.path.join(repo, "Sources", "main.swift"), "w").close()
        with open(os.path.join(repo, "package.json"), "w") as f:
            f.write('{"dependencies":{"@modelcontextprotocol/sdk":"1"}}')
        os.makedirs(os.path.join(repo, "node_modules", "x"))
        open(os.path.join(repo, "node_modules", "x", "a.rb"), "w").close()  # must be skipped
        subprocess.run(["git", "init", "-q", repo], check=True)
        w = detect(repo)
        assert w["apple-skills@apple-skills"] and w["swift-lsp" + OFF] and w["typescript-lsp" + OFF]
        assert w["mcp-server-dev" + OFF] and not w["ruby-lsp" + OFF] and not w["uipath@uipath-marketplace"]
        local = os.path.join(repo, ".claude", "settings.local.json")
        save(local, {"permissions": {"allow": ["Bash(ls)"]}, "enabledPlugins": {"other@x": True}})
        assert apply(repo, w) and not apply(repo, w)  # second run is a no-op
        d = load(local, {})
        assert d["permissions"]["allow"] == ["Bash(ls)"] and d["enabledPlugins"]["other@x"] is True
        save(STATE, {repo: {"uipath@uipath-marketplace": True}})
        apply(repo, w)
        assert load(local, {})["enabledPlugins"]["uipath@uipath-marketplace"] is True  # pin wins
        assert ".claude/settings.local.json" in open(os.path.join(repo, ".git", "info", "exclude")).read()
        md = os.path.join(t, "SKILL.md")
        with open(md, "w") as f:
            f.write("---\nname: demo\ndescription: >-\n  First line\n  second line\nmodel: x\n---\nBody\n")
        assert front(md) == ("demo", "First line second line")
        with open(md, "w") as f:
            f.write("---\nname: demo\n---\n\nBody line\n")
        assert front(md) == ("demo", "Body line")
    print("selftest ok")


if __name__ == "__main__":
    a = sys.argv[1:] or ["status"]
    if a[0] in ("on", "off") and len(a) > 1:
        cmd_force(a[1], a[0] == "on")
    elif a[0] == "reset" and len(a) > 1:
        cmd_reset(a[1])
    else:
        {"auto": cmd_auto, "init": cmd_init, "selftest": selftest}.get(
            a[0], lambda: cmd_status("--json" in a))()
