// Tools page, tab "MCP": servers from other people, each one a pack of tools (core/mcp, web/api_mcp.py).
import { api, h } from "./api.js";
import { ask } from "./dialog.js";
import { openCard, addForm } from "./tools_card.js";

let st = null, timer = null, busy = false;
const open = new Set(), draft = { text: "", name: "" };
const COLOR = { running: "ok", failed: "bad", crashed: "bad" };

export function mcpTab(redraw, tell, pills) {
  if (!st) { get(redraw, tell); return [h("p", { class: "muted small" }, "Loading…")]; }
  if (st.servers.some((s) => s.state === "starting")) watch(redraw, tell);
  const send = async (path, body) => {
    if (busy) return void redraw();                  // the switch goes back to what it really is
    busy = true;
    try {
      let out = await api(path, body);
      if (out.ask) out = await ask(out.ask) ? await api(path, { ...body, replace: true }) : { ...out, said: "Nothing was changed." };
      st = out; busy = false; tell(out.said || "");
      return true;
    } catch (e) { busy = false; tell(e.message, true); return false; }
  };
  const tools = { redraw, tell, pills, send, refresh: () => get(redraw, tell) };
  return [
    h("p", { class: "muted small" }, "Here you add tools made by other people (they call such a pack an \"MCP server\"). Three steps: paste what its web page gives, press Add, press Start. Its tools then stand under it. "
      + "New tools start at Ask: you are asked before each use, until you set them to On."),
    h("p", { class: "muted small" }, h("b", {}, "Only add servers you trust. "), "They run with your rights, and the app cannot see or undo what they do to your files. "
      + "If a server later changes what a tool says about itself, that tool is off until you have looked at it."),
    addCard(tools), ...st.servers.map((s) => serverCard(s, tools)),
    st.servers.length ? h("p", { class: "muted small" }, "Kept in " + st.file + ". That file can hold your keys, so do not share it.") : ""];
}

async function get(redraw, tell) {
  try { st = await api("/api/mcp"); } catch (e) { tell(e.message, true); return; }
  redraw();
}

function watch(redraw, tell) {
  clearTimeout(timer);
  timer = setTimeout(() => {                  // do not draw over a field the user is typing in
    if (!document.querySelector("#view-tools .mcp-add")) { st = null; return; }
    const typing = ["TEXTAREA", "INPUT"].includes(document.activeElement?.tagName) && document.activeElement.closest("#view-tools");
    if (typing) watch(redraw, tell); else get(redraw, tell);
  }, 1000);
}

function addCard({ send }) {
  const text = h("textarea", { rows: 5, spellcheck: "false", "aria-label": "Server settings", placeholder: "Paste what the project's page gives, for example:\n{ \"mcpServers\": { \"files\": { \"command\": \"npx\", \"args\": [\"-y\", \"…\"] } } }\nor just its command line, or its web address." });
  const name = h("input", { placeholder: "Short name (may be empty)", "aria-label": "Short name" });
  text.value = draft.text; name.value = draft.name;
  text.oninput = () => { draft.text = text.value; };
  name.oninput = () => { draft.name = name.value; };
  const go = async () => {
    const was = { ...draft };
    draft.text = draft.name = "";
    if (!await send("/api/mcp/add", was)) Object.assign(draft, was);
  };
  return h("div", { class: "perm-card mcp-add" }, h("b", {}, "Add a server"), text, h("div", { class: "row" }, name,
    h("button", { type: "button", class: "btn primary small", onclick: go }, "Add"), h("span", { class: "muted small" }, "Nothing is started yet.")));
}

function more(key, title, body) {              // a part that stays open when the page is drawn again
  const box = h("details", { open: open.has(key) }, h("summary", { class: "small" }, title), open.has(key) ? body() : "");
  box.ontoggle = () => {
    if (box.open === open.has(key)) return;
    if (box.open) { open.add(key); box.append(...[body()].flat()); } else { open.delete(key); while (box.children.length > 1) box.lastChild.remove(); }
  };
  return box;
}

function serverCard(s, tools) {
  const act = (op) => tools.send("/api/mcp/server", { name: s.name, op });
  const button = (label, op, first) => h("button", { type: "button", class: "btn small" + (first ? " primary" : ""), onclick: () => act(op) }, label);
  const waiting = s.tools.filter((t) => t.check === "changed").length;
  const all = h("select", { class: "answer set-all", "aria-label": "Set all tools of this server" }, h("option", { value: "" }, "Set all tools to…"),
    [["on", "On"], ["ask", "Ask"], ["off", "Off"]].map(([v, label]) => h("option", { value: v }, label)));
  all.onchange = () => all.value && tools.send("/api/mcp/tool", { op: "all", name: s.name, value: all.value });
  return h("div", { class: "perm-card mcp-server" },
    h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, s.name), h("span", { class: "small mcp-state " + (COLOR[s.state] || "") }, "  " + (s.on ? s.words : "switched off")),
      h("div", { class: "muted small" }, (s.web ? "Web address: " : "Runs: "), h("code", {}, s.shown)),
      s.state === "running" ? h("div", { class: "muted small" }, [s.about, `${s.tools.length} tools`, s.tokens ? `takes about ${s.tokens} tokens of the model's memory in every chat` : "takes no memory of the model", "MCP " + s.version].filter(Boolean).join(" · ")) : ""),
    tools.pills([["on", "On"], ["off", "Off"]], s.on ? "on" : "off", act)),
    ...s.warnings.map((w) => h("p", { class: "warn small" }, w)),
    s.error ? h("p", { class: "warn small mcp-error" }, s.error) : "",
    waiting ? h("p", { class: "warn small" }, `${waiting} tool${waiting > 1 ? "s" : ""} changed and wait${waiting > 1 ? "" : "s"} for you. Open "Tools" below.`) : "",
    ...s.left_out.map((x) => h("p", { class: "muted small" }, "Left out, because its description is not valid: " + x)),
    s.on ? h("div", { class: "row" },
      ["running", "starting"].includes(s.state) ? [button("Stop", "stop"), button("Restart", "restart")] : button("Start", "start", true),
      h("button", { type: "button", class: "btn small", onclick: () => showLog(s.name, tools.tell) }, "Log"),
      h("button", { type: "button", class: "btn small", onclick: async () => await ask(`Remove ${s.name} and the cards of its tools?`) && act("remove") }, "Remove"),
      s.tools.length ? all : "") : h("div", { class: "row" }, h("button", { type: "button", class: "btn small", onclick: async () => await ask(`Remove ${s.name} and the cards of its tools?`) && act("remove") }, "Remove")),
    more(s.name + "/tools", `Tools (${s.tools.length})`, () => s.tools.length ? s.tools.map((t) => toolRow(t, tools)) : h("p", { class: "muted small" }, "None known yet. Press Start.")),
    more(s.name + "/set", "Settings (time limits, keys, folders)", () => settings(s, tools)),
    s.tools.length ? more(s.name + "/add", "Add a rule, example, automatic fix or time limit to a card", () => addForm(s.tools, async (body) => {
      try { const out = await api("/api/tools/add", body); st = await api("/api/mcp"); tools.tell(out.said); } catch (e) { tools.tell(e.message, true); }
    })) : "",
    s.instructions ? more(s.name + "/says", "What the server says about itself (not sent to the model)", () => h("pre", {}, s.instructions)) : "");
}

function toolRow(t, { send, tell, pills, refresh }) {
  const seconds = h("input", { type: "number", min: 1, max: 86400, class: "small", style: "width:6em", placeholder: String(t.limit), "aria-label": "Time limit of " + t.tool });
  seconds.value = t.seconds;
  seconds.onchange = () => send("/api/mcp/tool", { op: "seconds", name: t.name, value: seconds.value });
  const set = async (v) => { try { await api("/api/tools", { set: { ["tool." + t.name]: v } }); await refresh(); } catch (e) { tell(e.message, true); } };
  const inputs = Object.entries(t.inputs);
  return h("div", { class: "perm-row" }, h("div", { class: "perm-text" }, h("b", {}, t.tool), h("span", { class: "muted small" }, t.calls ? `  works ${t.works}% of the last ${t.calls}` : ""),
    h("div", { class: "muted small clamp", title: t.text }, t.about),
    t.claims.length ? h("div", { class: "muted small" }, `The server claims: ${t.claims.join(", ")}. The app does not check that.`) : "",
    t.check === "changed" ? h("div", { class: "warn small" }, h("b", {}, "Changed, and off until you accept it."), ...t.difference.map((d) => h("pre", {}, d)),
      h("button", { type: "button", class: "btn small", onclick: () => send("/api/mcp/tool", { op: "accept", name: t.name }) }, "Accept the change")) : "",
    t.check === "gone" ? h("div", { class: "muted small" }, "The server has this tool no more. It is not offered.") : "",
    more(t.name, "Inputs, examples, time limit", () => h("div", { class: "small" },
      inputs.length ? inputs.map(([k, v]) => h("div", {}, h("b", {}, k), ": " + v)) : h("div", { class: "muted" }, "No inputs."),
      t.worked.length ? h("div", {}, h("div", { class: "muted" }, "Worked lately with:"), t.worked.map((w) => h("code", { style: "display:block" }, w))) : "",
      h("div", { class: "row" }, "Time limit ", seconds, ` seconds (empty = as the ${t.whose === "app" ? "app" : "server"})`))),
    t.cards.length ? h("div", { class: "row card-links" }, t.cards.map((c) => h("button", { type: "button", class: "btn small", onclick: () => openCard(c.id, refresh) },
      `Card v${c.version}` + (c.project ? " · one project" : "") + (c.status === "trial" ? " · on trial" : "")))) : ""),
  pills([["on", "On"], ["ask", "Ask"], ["off", "Off"]], t.state, set));
}

const WEB = [["url", "Address", 1], ["headers", "Keys for the address, one per line, like  Authorization: Bearer YOUR_KEY", 2]];
const LOCAL = [["command", "Program", 1], ["args", "What comes after it, one part per line", 4], ["env", "Variables and keys, one per line, like  API_KEY=value", 3],
  ["path", "Folders to add to PATH, one per line", 2], ["cwd", "Folder it starts in (empty = your user folder)", 1]];
function settings(s, { send }) {
  const boxes = {};
  const field = ([id, label, rows]) => {
    const box = boxes[id] = rows > 1 ? h("textarea", { rows, spellcheck: "false", "aria-label": label }) : h("input", { "aria-label": label });
    box.value = s[id];
    return h("label", { class: "small mcp-field" }, label, box);
  };
  const time = (id, label, normal) => {
    const box = boxes[id] = h("input", { type: "number", min: 1, max: 86400, placeholder: String(normal), "aria-label": label });
    box.value = s[id];
    return h("label", { class: "small mcp-field" }, label, box);
  };
  const save = () => send("/api/mcp/server", { name: s.name, op: "set", set: Object.fromEntries(Object.entries(boxes).filter(([id, b]) => b.value !== String(s[id])).map(([id, b]) => [id, b.value])) });
  return h("div", {}, time("seconds", `Time limit of a call, seconds (empty = ${st.seconds}). Raise this when a slow tool runs into a time-out; a single tool can have its own limit.`, st.seconds),
    time("start_seconds", `Time to start, seconds (empty = ${st.start})`, st.start), ...(s.web ? WEB : LOCAL).map(field),
    h("div", { class: "row" }, h("button", { type: "button", class: "btn primary small", onclick: save }, "Save")));
}

async function showLog(name, tell) {
  try {
    const { log } = await api("/api/mcp/server", { name, op: "log" });
    const box = h("dialog", { class: "mem-dialog" }, h("h2", {}, "Log of " + name), h("pre", {}, log), h("button", { type: "button", class: "btn small", onclick: () => box.close() }, "Close"));
    box.onclose = () => box.remove();
    document.body.append(box);
    box.showModal();
  } catch (e) { tell(e.message, true); }
}

export const forgetMcp = () => { st = null; };
