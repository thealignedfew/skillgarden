// A click records the viewer's display name, never an email address; with no usable name it records "a viewer".
// Renders the template with one alert card in jsdom, with stand-ins for the page's db and user capabilities, presses Merited
// and reads what the page wrote to the card's status document. Run: node tests/render_viewer.js [template]  (jsdom on NODE_PATH)
const fs = require("fs"), path = require("path");
const { JSDOM, VirtualConsole } = require("jsdom");
const file = process.argv[2] || path.join(__dirname, "..", "assets", "parley-template.html");
let html = fs.readFileSync(file, "utf8");
const i = html.indexOf("const DATA = {"), j = html.indexOf("\n};\n", i) + 3;
const data = { seat: "demo-session", reviewer: "Reviewer", updated: "2025-01-15 09:00 UTC", commit_delay_s: 0, questions: [{
  id: "RA_Demo", codename: "#Demo_Alert", title: "A demo alert", opened: "2025-01-15 09:00 UTC", ask: "Is this alert merited?",
  steps: ["Read it", "Rule on it"], dflt: "Nothing changes.", checked: "2025-01-15 09:00 UTC: checked.",
  alert: { id: "A1", kind: "demo", fired: "2025-01-15 09:00 UTC", why: "A made-up finding for the test.", evidence: "none" } }] };
html = html.slice(0, i) + "const DATA = " + JSON.stringify(data) + ";\n" + html.slice(j);
let ok = 0, bad = 0;
const check = (name, cond, got) => { if (cond) { ok++; console.log("PASS " + name); } else { bad++; console.log("FAIL " + name + " (got " + JSON.stringify(got) + ")"); } };
function open(me) {
  const writes = [], errors = [], vc = new VirtualConsole();
  vc.on("jsdomError", (e) => errors.push(String((e && e.message) || e)));
  const snap = { exists: false, data: () => ({}), docs: [] };
  const doc = (p) => ({ onSnapshot(cb) { setTimeout(() => cb(snap), 0); return () => {}; }, get: async () => snap,
    set: async (v) => { writes.push([p, v]); }, update: async (v) => { writes.push([p, v]); }, delete: async () => {} });
  const coll = { doc, onSnapshot(cb) { setTimeout(() => cb(snap), 0); return () => {}; }, get: async () => snap, where() { return coll; }, orderBy() { return coll; }, limit() { return coll; } };
  const db = { doc, collection: () => coll };
  const user = { me: async () => me, id: async () => "u1" };
  const dom = new JSDOM(html, { runScripts: "dangerously", virtualConsole: vc, url: "https://claude.ai/artifact/test", pretendToBeVisual: true,
    beforeParse(w) { w.claude = { use: async (n) => (n === "db" ? db : n === "user" ? user : null) }; } });
  return { dom, writes, errors };
}
async function press(me) {
  const p = open(me);
  await new Promise((r) => setTimeout(r, 400));
  const b = Array.from(p.dom.window.document.querySelectorAll("button")).find((x) => x.dataset.v === "merited");
  if (b) b.dispatchEvent(new p.dom.window.MouseEvent("click", { bubbles: true }));
  await new Promise((r) => setTimeout(r, 300));
  const w = p.writes.filter(([k, v]) => v && v.alert_verdict === "merited");
  return { b, w, all: JSON.stringify(p.writes), errors: p.errors };
}
(async () => {
  const a = await press({ name: "", displayName: "", email: "someone@example.org" });
  check("no script error", a.errors.length === 0, a.errors);
  check("the alert has a Merited button", !!a.b, null);
  check("Merited is saved to the card's status document", a.w.length === 1, a.all);
  check("with no display name the verdict is signed 'a viewer'", a.w[0] && a.w[0][1].alert_verdict_by === "a viewer", a.w[0] && a.w[0][1]);
  check("no email address reaches any write", !/@/.test(a.all), a.all);
  const b = await press({ name: "Sam Demo", email: "sam@example.org" });
  check("with a display name the verdict is signed by it", b.w[0] && b.w[0][1].alert_verdict_by === "Sam Demo", b.w[0] && b.w[0][1]);
  const c = await press({ name: "sam@example.org" });
  check("a name that is an email address is not used", c.w[0] && c.w[0][1].alert_verdict_by === "a viewer" && !/@/.test(c.all), c.all);
  console.log(bad ? "FAILED " + bad + " of " + (ok + bad) : "ALL PASS (" + ok + ")");
  process.exit(bad ? 1 : 0);
})();
