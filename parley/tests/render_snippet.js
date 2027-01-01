// Reduced public candidate: the artifact header snippet's Links menu and link policy, on a page that is not a parley.
// Builds a page from the snippet's first three parts (style, markup, script) and a link, then checks it in jsdom.
// Run: node tests/render_snippet.js [path to artifact-header-snippet.html]   (needs jsdom on NODE_PATH)
const fs = require("fs"), path = require("path");
const { JSDOM, VirtualConsole } = require("jsdom");
const file = process.argv[2] || path.join(__dirname, "..", "assets", "artifact-header-snippet.html");
const t = fs.readFileSync(file, "utf8");
const a0 = t.indexOf("<style>"), a1 = t.indexOf("</style>", a0) + 8, s0 = t.indexOf("<script>", a1), s1 = t.indexOf("</script>", s0) + 9;
const page = "<!doctype html><html><head>" + t.slice(a0, a1) + "</head><body>" + t.slice(a1, s0) +
  '<p><a id="c" href="https://claude.ai/artifact/xyz">a Claude page</a> <a id="o" href="https://example.org/">elsewhere</a></p>' + t.slice(s0, s1) + "</body></html>";
const errors = [], vc = new VirtualConsole();
vc.on("jsdomError", (e) => errors.push(String((e && e.message) || e)));
const dom = new JSDOM(page, { runScripts: "dangerously", virtualConsole: vc, url: "https://claude.ai/artifact/test", pretendToBeVisual: true });
let ok = 0, bad = 0;
const check = (name, cond, got) => { if (cond) { ok++; console.log("PASS " + name); } else { bad++; console.log("FAIL " + name + " (got " + JSON.stringify(got) + ")"); } };
setTimeout(() => {
  const d = dom.window.document, c = d.getElementById("c"), o = d.getElementById("o"), pick = d.getElementById("ah-links");
  check("no script error", errors.length === 0, errors);
  check("the header has a Links menu on Browser tab", pick && pick.value === "browser", pick && pick.value);
  check("a Claude page link keeps its opener", c.getAttribute("rel") === "opener", c.getAttribute("rel"));
  check("another link is noopener noreferrer", o.getAttribute("rel") === "noopener noreferrer", o.getAttribute("rel"));
  pick.value = "app"; pick.dispatchEvent(new dom.window.Event("change", { bubbles: true }));
  check("Claude app mode: the Claude link is noopener", c.getAttribute("rel") === "noopener", c.getAttribute("rel"));
  console.log(bad ? "FAILED " + bad + " of " + (ok + bad) : "ALL PASS (" + ok + ")");
  process.exit(bad ? 1 : 0);
}, 200);
