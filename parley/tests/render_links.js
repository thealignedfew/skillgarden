// Reduced public candidate: links stay in the browser. Renders the parley template (its example DATA) in jsdom and checks the rel
// a Claude page link and another web link get, by default and after the reader picks "Claude app", including a link added later.
// Run: node tests/render_links.js [path to parley-template.html]   (needs jsdom on NODE_PATH)
const fs = require("fs"), path = require("path");
const { JSDOM, VirtualConsole } = require("jsdom");
const file = process.argv[2] || path.join(__dirname, "..", "assets", "parley-template.html");
const errors = [];
const vc = new VirtualConsole();
vc.on("jsdomError", (e) => errors.push(String((e && e.message) || e)));
const dom = new JSDOM(fs.readFileSync(file, "utf8"), { runScripts: "dangerously", virtualConsole: vc, url: "https://claude.ai/artifact/test", pretendToBeVisual: true });
const w = dom.window, d = w.document;
let ok = 0, bad = 0;
const check = (name, cond, got) => { if (cond) { ok++; console.log("PASS " + name); } else { bad++; console.log("FAIL " + name + " (got " + JSON.stringify(got) + ")"); } };
setTimeout(() => {
  check("no script error while the page draws", errors.length === 0, errors);
  const pick = d.getElementById("plinks");
  check("a Links menu sits in the header, Browser tab by default", pick && pick.value === "browser", pick && pick.value);
  const host = d.body;
  const mk = (href) => { const a = d.createElement("a"); a.href = href; a.textContent = href; host.appendChild(a); return a; };
  const cl = mk("https://claude.ai/artifact/abc"), other = mk("https://example.org/page");
  setTimeout(() => {
    check("a Claude page link drawn later keeps its opener (stays in the browser)", cl.getAttribute("rel") === "opener" && cl.getAttribute("target") === "_blank", cl.getAttribute("rel"));
    check("another web link is noopener noreferrer", other.getAttribute("rel") === "noopener noreferrer", other.getAttribute("rel"));
    cl.setAttribute("rel", "x");
    cl.dispatchEvent(new w.MouseEvent("auxclick", { bubbles: true, button: 1 }));
    check("a middle click sets the rel again on the clicked link", cl.getAttribute("rel") === "opener", cl.getAttribute("rel"));
    cl.setAttribute("rel", "x");
    cl.dispatchEvent(new w.MouseEvent("contextmenu", { bubbles: true }));
    check("a right click sets it too", cl.getAttribute("rel") === "opener", cl.getAttribute("rel"));
    pick.value = "app"; pick.dispatchEvent(new w.Event("change", { bubbles: true }));
    check("Claude app mode: a Claude link is noopener", cl.getAttribute("rel") === "noopener", cl.getAttribute("rel"));
    check("Claude app mode: another web link is still noopener noreferrer", other.getAttribute("rel") === "noopener noreferrer", other.getAttribute("rel"));
    let stored = null; try { stored = w.localStorage.getItem("parley-links"); } catch (e) {}
    check("the choice is kept in this browser", stored === "app", stored);
    const lookalike = mk("https://claude.ai.example.net/x");
    setTimeout(() => {
      check("a look-alike host is not treated as a Claude page", lookalike.getAttribute("rel") === "noopener noreferrer", lookalike.getAttribute("rel"));
      console.log(bad ? "FAILED " + bad + " of " + (ok + bad) : "ALL PASS (" + ok + ")");
      process.exit(bad ? 1 : 0);
    }, 50);
  }, 50);
}, 200);
