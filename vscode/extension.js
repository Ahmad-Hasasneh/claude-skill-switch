// Skill Packs: a sidebar panel with one switch per Claude Code plugin pack.
// All logic lives in the skill-switch plugin's scripts/switch.py; this is only the UI.
const vscode = require("vscode");
const { execFile } = require("child_process");
const crypto = require("crypto");
const fs = require("fs");
const os = require("os");
const path = require("path");

// Claude Code's own folder: $CLAUDE_CONFIG_DIR, else ~/.claude
const CONFIG = process.env.CLAUDE_CONFIG_DIR || path.join(os.homedir(), ".claude");
const setting = (name) => vscode.workspace.getConfiguration("skillPacks").get(name);

// switch.py ships in the skill-switch plugin: find where Claude Code installed it.
function script() {
  if (setting("scriptPath")) return setting("scriptPath");
  try {
    const { plugins } = JSON.parse(fs.readFileSync(path.join(CONFIG, "plugins", "installed_plugins.json"), "utf8"));
    const copies = plugins[Object.keys(plugins).find((id) => id.startsWith("skill-switch@"))];
    const copy = copies.find((c) => c.scope === "user") ?? copies[0];
    return path.join(copy.installPath, "scripts", "switch.py");
  } catch {
    throw new Error("The skill-switch plugin is not installed in Claude Code. Install it, or set skillPacks.scriptPath.");
  }
}

// switch.py needs only Python's standard library, so any Python 3 will do.
async function run(args) {
  const cwd = vscode.workspace.workspaceFolders?.[0]?.uri.fsPath ?? os.homedir();
  const file = script();
  for (const py of setting("pythonPath") ? [setting("pythonPath")] : ["python3", "python", "py"]) {
    try {
      return await new Promise((resolve, reject) =>
        execFile(py, ["-I", file, ...args], { cwd, timeout: 30000 }, (err, out, errOut) =>
          err ? reject(Object.assign(new Error((errOut || err.message).trim()), { code: err.code })) : resolve(out)));
    } catch (e) {
      if (e.code !== "ENOENT") throw e; // this Python is not there: try the next name
    }
  }
  throw new Error("Python 3 was not found. Install it, or set skillPacks.pythonPath.");
}

class Panel {
  constructor(extensionUri) {
    this.media = vscode.Uri.joinPath(extensionUri, "media");
    this.pending = false; // a change was made here and Claude has not reloaded yet
  }

  resolveWebviewView(view) {
    this.view = view;
    const w = view.webview;
    w.options = { enableScripts: true, localResourceRoots: [this.media] };
    const nonce = crypto.randomBytes(16).toString("hex");
    const uri = (f) => w.asWebviewUri(vscode.Uri.joinPath(this.media, f));
    w.html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src ${w.cspSource}; script-src 'nonce-${nonce}'">
<link rel="stylesheet" href="${uri("panel.css")}">
</head>
<body>
<header class="top">
  <section class="summary">
    <p class="where" id="where"></p>
    <p class="used" id="used"></p>
    <div class="meter" id="meter" role="img"></div>
    <p class="saved" id="saved"></p>
  </section>
  <input class="search" id="search" type="search" placeholder="Search packs" aria-label="Search packs">
</header>
<p class="problem" id="problem" hidden></p>
<div id="list"></div>
<div class="notice" id="notice" hidden>
  <p>Saved. To apply, type <code>/reload-plugins</code> in Claude.</p>
  <button id="copy">Copy command</button>
</div>
<script nonce="${nonce}" src="${uri("panel.js")}"></script>
</body>
</html>`;
    w.onDidReceiveMessage((m) => this.onMessage(m));
    view.onDidChangeVisibility(() => view.visible && this.refresh());
  }

  post(message) { return this.view?.webview.postMessage(message); }

  async refresh() {
    if (!this.view) return;
    try {
      this.post({ type: "data", data: JSON.parse(await run(["status", "--json"])), pending: this.pending });
    } catch (e) {
      this.post({ type: "error", message: e.message });
    }
  }

  async onMessage(m) {
    if (m.type === "copy") {
      await vscode.env.clipboard.writeText("/reload-plugins");
      return this.post({ type: "copied" });
    }
    if (m.type === "toggle" || m.type === "reset") {
      try {
        await run(m.type === "reset" ? ["reset", String(m.id)] : [m.on ? "on" : "off", String(m.id)]);
        this.pending = true;
      } catch (e) {
        return this.post({ type: "error", message: e.message });
      }
    }
    return this.refresh(); // also covers "ready" and "refresh"
  }
}

function activate(context) {
  const panel = new Panel(context.extensionUri);
  context.subscriptions.push(
    vscode.window.registerWebviewViewProvider("skillPacks.list", panel),
    vscode.commands.registerCommand("skillPacks.refresh", () => panel.refresh()),
  );
  // Redraw when settings change elsewhere (Claude, the auto hook, /plugin).
  for (const pattern of [
    new vscode.RelativePattern(vscode.Uri.file(CONFIG), "settings.json"),
    "**/.claude/settings*.json",
  ]) {
    const w = vscode.workspace.createFileSystemWatcher(pattern);
    w.onDidChange(() => panel.refresh());
    w.onDidCreate(() => panel.refresh());
    context.subscriptions.push(w);
  }
  return panel; // lets a test drive the panel
}

module.exports = { activate, deactivate() {} };
