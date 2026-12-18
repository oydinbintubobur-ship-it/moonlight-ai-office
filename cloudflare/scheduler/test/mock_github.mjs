// Локал синов учун сохта GitHub API. Режимлар: POST /__mode {fail:N} — кейинги N та dispatch 500 қайтарсин.
import http from "node:http";
let fail = 0, dispatches = [], runs = [];
http.createServer((req, res) => {
  let b = ""; req.on("data", (d) => (b += d)); req.on("end", () => {
    const u = req.url;
    if (u === "/__mode") { fail = JSON.parse(b).fail || 0; res.end("ok"); return; }
    if (u === "/__log") { res.setHeader("content-type", "application/json"); res.end(JSON.stringify({ dispatches, runs: runs.length })); return; }
    if (/\/dispatches$/.test(u) && req.method === "POST") {
      if (!/^Bearer /.test(req.headers.authorization || "")) { res.statusCode = 401; return res.end("{}"); }
      if (fail > 0) { fail--; res.statusCode = 500; return res.end("boom"); }
      dispatches.push(new Date().toISOString()); runs.push({ html_url: "https://example.invalid/run/" + runs.length, created_at: new Date().toISOString() }); res.statusCode = 204; return res.end();
    }
    if (/\/runs\?/.test(u)) { res.setHeader("content-type", "application/json"); res.end(JSON.stringify({ workflow_runs: runs.slice(-1) })); return; }
    res.statusCode = 404; res.end("{}");
  });
}).listen(8799, "127.0.0.1", () => console.log("mock GitHub :8799"));
