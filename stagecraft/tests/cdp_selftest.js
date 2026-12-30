/* Runs a page's #selftest in headless Chrome at exact viewport widths using Emulation.setDeviceMetricsOverride (the headless window cannot be narrower than 500 px).
   node cdp_selftest.js <file url without hash> <mode: selftest|selftest-mock> <width> [<width> ...]   Profiles go to the folder in SC_TEMP (else the system temp folder) and are removed. */
const { spawn } = require("child_process"), fs = require("fs"), http = require("http");
const CHROME = process.env.SC_CHROME || [process.env.ProgramFiles, process.env["ProgramFiles(x86)"], process.env.LOCALAPPDATA].filter(Boolean).map((b) => require("path").join(b, "Google", "Chrome", "Application", "chrome.exe")).find((p) => fs.existsSync(p)) || "chrome";   /* SC_CHROME names the browser; else the usual install folders, else chrome on the PATH */
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const getJSON = (u) => new Promise((res, rej) => http.get(u, (r) => { let d = ""; r.on("data", (c) => (d += c)); r.on("end", () => { try { res(JSON.parse(d)); } catch (e) { rej(e); } }); }).on("error", rej));
async function run(url, mode, width) {
  const prof = require("path").join(process.env.SC_TEMP || require("os").tmpdir(), "stagecraft_cdp_" + process.pid + "_" + width);
  fs.mkdirSync(prof, { recursive: true });
  const ch = spawn(CHROME, ["--headless=new", "--disable-gpu", "--remote-debugging-port=0", "--user-data-dir=" + prof, "--window-size=1400,1000", "about:blank"], { stdio: "ignore" });
  ch.on("error", (e) => { console.error("could not start the browser " + CHROME + " (" + e.message + "): set SC_CHROME to the full path of Chrome or Edge"); process.exit(2); });
  try {
    let list = null, port = 0;   /* port 0: Chrome picks a free one and writes it into the profile folder */
    for (let i = 0; i < 100 && !list; i++) {
      try { port = parseInt(fs.readFileSync(require("path").join(prof, "DevToolsActivePort"), "utf8").split(/\r?\n/)[0], 10); list = await getJSON("http://127.0.0.1:" + port + "/json"); } catch (e) { await sleep(200); }
    }
    const page = list.find((t) => t.type === "page");
    const ws = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((r) => (ws.onopen = r));
    let id = 0; const wait = {};
    ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && wait[d.id]) { wait[d.id](d); delete wait[d.id]; } };
    const send = (method, params) => new Promise((r) => { const i = ++id; wait[i] = r; ws.send(JSON.stringify({ id: i, method, params })); });
    await send("Page.enable");
    await send("Emulation.setDeviceMetricsOverride", { width, height: 800, deviceScaleFactor: 1, mobile: false });
    await send("Page.navigate", { url: url + "#" + mode });
    let txt = "";
    for (let i = 0; i < 240; i++) {
      await sleep(500);
      const r = await send("Runtime.evaluate", { expression: "(document.getElementById('pb-selftest')||{}).textContent||''", returnByValue: true });
      txt = (r.result && r.result.result && r.result.result.value) || "";
      if (/SUMMARY/.test(txt)) break;
    }
    const w = await send("Runtime.evaluate", { expression: "innerWidth", returnByValue: true });
    ws.close();
    const lines = txt.split("\n");
    return { width, inner: w.result.result.value, summary: (lines.find((l) => l.startsWith("SUMMARY")) || "NO SUMMARY"), fails: lines.filter((l) => l.startsWith("FAIL")).map((l) => l.slice(0, 260)) };
  } finally {
    try { ch.kill(); } catch (e) {}
    await sleep(800);
    try { fs.rmSync(prof, { recursive: true, force: true }); } catch (e) {}
  }
}
(async () => {
  const [url, mode, ...ws] = process.argv.slice(2);
  for (const w of ws) { const r = await run(url, mode, parseInt(w, 10)); console.log(mode, "width", r.width, "inner", r.inner, "|", r.summary); r.fails.forEach((f) => console.log("   ", f)); }
})();
