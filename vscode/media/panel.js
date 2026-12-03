// Skill Packs panel (runs inside the webview). Draws the data sent by extension.js
// and sends back: ready, refresh, toggle {id, on}, reset {id}, copy.
(function () {
  const vscode = acquireVsCodeApi();
  const $ = (id) => document.getElementById(id);
  let packs = [], query = "";

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text; // textContent only: pack text is never parsed as HTML
    return n;
  };
  const num = (n) => (n < 1000 ? Math.round(n / 10) * 10 : Math.round(n / 100) * 100).toLocaleString("en-US");
  const cost = (p) => p.tokens
    ? `${p.items} ${p.items === 1 ? "skill" : "skills"}, about ${num(p.tokens)} tokens`
    : "Takes no space in chats";

  function drawSummary(project) {
    const big = (a, b) => b.tokens - a.tokens;
    const on = packs.filter((p) => p.on).sort(big), off = packs.filter((p) => !p.on).sort(big);
    const used = on.reduce((s, p) => s + p.tokens, 0), saved = off.reduce((s, p) => s + p.tokens, 0);
    $("where").textContent = project ? `Project: ${project}` : "No project open. Changes apply to every project.";
    $("used").replaceChildren(`${num(used)} tokens`, el("small", "", "used by packs in every chat"));
    $("saved").textContent = saved
      ? `The packs that are off save ${num(saved)} tokens in every chat.`
      : "Every pack is on.";
    const meter = $("meter");
    meter.replaceChildren();
    for (const p of [...on, ...off]) {
      if (!p.tokens) continue;
      const seg = el("span", p.on ? "on" : "off");
      seg.style.flex = `${p.tokens} 1 0`;
      seg.dataset.id = p.id;
      seg.title = `${p.name}: about ${num(p.tokens)} tokens, ${p.on ? "on" : "off"}`;
      meter.append(seg);
    }
    meter.setAttribute("aria-label", `Packs that are on use about ${num(used)} tokens; packs that are off save about ${num(saved)}.`);
  }

  function row(p) {
    const li = el("li", `pack ${p.on ? "is-on" : "is-off"}`);
    li.title = p.about || p.name;
    const text = el("div", "text");
    text.append(el("div", "name", p.name), el("div", "cost", cost(p)));
    if (p.pinned) {
      const mode = el("div", "mode", "Set by you. ");
      const back = el("button", "link", "Back to automatic");
      back.dataset.focus = `reset:${p.id}`;
      back.onclick = () => vscode.postMessage({ type: "reset", id: p.id });
      mode.append(back);
      text.append(mode);
    } else if (p.auto) {
      text.append(el("div", "mode", "Automatic"));
    }
    const sw = el("button", "switch");
    sw.setAttribute("role", "switch");
    sw.setAttribute("aria-checked", String(p.on));
    sw.setAttribute("aria-label", `${p.name}, ${p.on ? "on" : "off"}`);
    sw.dataset.focus = `switch:${p.id}`;
    sw.onclick = () => {
      sw.setAttribute("aria-checked", String(!p.on)); // show the change straight away
      sw.disabled = true;
      vscode.postMessage({ type: "toggle", id: p.id, on: !p.on });
    };
    li.append(text, sw);
    const seg = () => document.querySelector(`#meter [data-id="${CSS.escape(p.id)}"]`);
    li.onmouseenter = () => seg()?.classList.add("hot");
    li.onmouseleave = () => seg()?.classList.remove("hot");
    return li;
  }

  function drawList() {
    const focused = document.activeElement?.dataset?.focus;
    const q = query.trim().toLowerCase();
    const shown = packs.filter((p) => !q || p.name.toLowerCase().includes(q) || (p.about || "").toLowerCase().includes(q));
    const byCost = (a, b) => b.tokens - a.tokens || a.name.localeCompare(b.name);
    const list = $("list");
    list.replaceChildren();
    for (const [title, group] of [["On", shown.filter((p) => p.on)], ["Off", shown.filter((p) => !p.on)]]) {
      if (!group.length) continue;
      const h = el("h2", "", `${title} `);
      h.append(el("span", "", `(${group.length})`));
      const ul = el("ul");
      ul.append(...group.sort(byCost).map(row));
      list.append(h, ul);
    }
    if (!shown.length) list.append(el("p", "empty", packs.length ? `No pack matches "${query.trim()}".` : "No packs are installed."));
    if (focused) document.querySelector(`[data-focus="${CSS.escape(focused)}"]`)?.focus();
  }

  $("search").oninput = (e) => { query = e.target.value; drawList(); };
  $("copy").onclick = () => vscode.postMessage({ type: "copy" });

  window.addEventListener("message", ({ data: m }) => {
    if (m.type === "data") {
      packs = m.data.packs;
      $("problem").hidden = true;
      drawSummary(m.data.project);
      drawList();
      $("notice").hidden = !m.pending;
    } else if (m.type === "error") {
      $("problem").textContent = `Could not read the packs: ${m.message}`;
      $("problem").hidden = false;
      drawList(); // put any half-flipped switch back
    } else if (m.type === "copied") {
      $("copy").textContent = "Copied";
      setTimeout(() => ($("copy").textContent = "Copy command"), 1500);
    }
  });
  vscode.postMessage({ type: "ready" });
})();
