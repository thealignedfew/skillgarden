// Reduced public candidate: newest cards first by default; the reader's sort is remembered in this browser.
// Renders a page (default: the template with its example DATA) twice in jsdom sharing one localStorage origin.
// Run: node tests/render_sort.js [path to a page]   (needs jsdom on NODE_PATH)
const fs = require("fs"), path = require("path");
const { JSDOM, VirtualConsole } = require("jsdom");
const file = process.argv[2] || path.join(__dirname, "..", "assets", "parley-template.html");
const html = fs.readFileSync(file, "utf8");
let ok = 0, bad = 0;
const check = (name, cond, got) => { if (cond) { ok++; console.log("PASS " + name); } else { bad++; console.log("FAIL " + name + " (got " + JSON.stringify(got) + ")"); } };
function open(storage) {
  const errors = [], vc = new VirtualConsole();
  vc.on("jsdomError", (e) => errors.push(String((e && e.message) || e)));
  const dom = new JSDOM(html, { runScripts: "dangerously", virtualConsole: vc, url: "https://claude.ai/artifact/test", pretendToBeVisual: true,
    beforeParse(w) { if (storage) Object.keys(storage).forEach((k) => w.localStorage.setItem(k, storage[k])); } });
  return { dom, errors };
}
const a = open(null);
setTimeout(() => {
  const d = a.dom.window.document;
  check("no script error while the page draws", a.errors.length === 0, a.errors);
  const sel = d.querySelector('select[aria-label="Sort"]');
  check("the sort menu opens on Newest first", sel && sel.value === "newest", sel && sel.value);
  check("Newest first is the first choice in the menu", sel && sel.options[0].value === "newest", sel && sel.options[0].value);
  sel.value = "oldest"; sel.dispatchEvent(new a.dom.window.Event("change", { bubbles: true }));
  const stored = a.dom.window.localStorage.getItem("parley-sort");
  check("a changed sort is kept in this browser", stored === "oldest", stored);
  const b = open({ "parley-sort": "oldest" });
  setTimeout(() => {
    const s2 = b.dom.window.document.querySelector('select[aria-label="Sort"]');
    check("the next visit opens on the reader's own choice", s2 && s2.value === "oldest", s2 && s2.value);
    const c = open({ "parley-sort": "not-a-sort" });
    setTimeout(() => {
      const s3 = c.dom.window.document.querySelector('select[aria-label="Sort"]');
      check("a stored value that is not a sort is ignored", s3 && s3.value === "newest", s3 && s3.value);
      console.log(bad ? "FAILED " + bad + " of " + (ok + bad) : "ALL PASS (" + ok + ")");
      process.exit(bad ? 1 : 0);
    }, 200);
  }, 200);
}, 200);
