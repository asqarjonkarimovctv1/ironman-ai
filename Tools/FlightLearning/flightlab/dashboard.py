"""Local real-evidence dashboard. No Unity renderer or fake V4 telemetry."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import sqlite3
import threading
from urllib.parse import urlsplit

from .optimize import train
from .protocol import BACKEND


HTML = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Flight Learning Laboratory</title><style>
body{background:#0c111a;color:#e9eef7;font:16px system-ui;margin:0;padding:28px;max-width:1100px}
h1{font-size:1.7rem;margin:0 0 8px}h2{font-size:1.1rem}p{color:#a7b6c9}
.badge{display:inline-block;background:#663417;color:#ffe4b9;border:1px solid #bb7545;padding:9px 12px;font-weight:700;letter-spacing:.04em}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px;margin:20px 0}
.card{background:#172230;border:1px solid #344454;border-radius:9px;padding:18px}
input{background:#111b29;color:white;border:1px solid #728399;padding:8px;width:85px;font:inherit}
button{background:#277b80;color:white;border:0;border-radius:5px;padding:10px 15px;margin:4px;cursor:pointer;font:inherit}
button:disabled{opacity:.4;cursor:default}button:hover:not(:disabled){background:#3ba1a6}
pre{white-space:pre-wrap;overflow-wrap:anywhere;color:#d8e7f5}canvas{width:100%;height:220px;background:#101a26}
.small{font-size:.85rem}strong{color:white}
</style><h1>Flight Learning Laboratory</h1><div class="badge">SYNTHETIC / V4 NOT CONNECTED</div>
<p>Only measured toy physics. No suit, cinematic or human evaluation.</p>
<div class="grid"><section class="card"><h2>Training</h2>
<label>Candidate budget <input id="budget" type="number" min="1" max="1000" value="24"></label>
<label>Seed <input id="seed" type="number" min="0" max="2147483647" value="42"></label><div>
<button id="start" onclick="send('start')">Start</button><button id="pause" onclick="send('pause')">Pause</button>
<button id="resume" onclick="send('resume')">Resume</button><button id="stop" onclick="send('stop')">Stop</button></div>
<p class="small">One CPU worker. Pause/stop at candidate boundary. Resume reuses verified episodes.</p></section>
<section class="card"><h2>Actual run</h2><div id="status">Loading...</div></section>
<section class="card"><h2>Evidence</h2><div id="evidence">Loading...</div></section></div>
<section class="card"><h2>Train loss per completed candidate</h2><canvas id="chart" width="900" height="220"></canvas>
<p class="small">Lower is better. Validation is computed after the run; no film/human score.</p></section>
<section class="card"><h2>Best validation / baseline</h2><pre id="result">No completed run.</pre></section>
<script>
const token=__TOKEN__;
async function send(action){try{let r=await fetch('/api/'+action,{method:'POST',headers:{'X-FlightLab-Token':token,'Content-Type':'application/json'},
body:JSON.stringify({budget_candidates:Number(document.getElementById('budget').value),seed:Number(document.getElementById('seed').value)})});
if(!r.ok)alert((await r.json()).error||'Request failed');await refresh()}catch(e){alert(String(e))}}
function chart(trials){let c=document.getElementById('chart'),x=c.getContext('2d');x.clearRect(0,0,c.width,c.height);
let values=trials.filter(t=>t.feasible&&Number.isFinite(t.loss));if(!values.length){x.fillStyle='#a7b6c9';x.fillText('No measured candidates yet',24,32);return}
let hi=Math.max(...values.map(t=>t.loss)),lo=Math.min(...values.map(t=>t.loss));x.strokeStyle='#4dc5bb';x.lineWidth=2;x.beginPath();
values.forEach((t,i)=>{let px=20+i*(c.width-40)/Math.max(1,values.length-1),py=185-(t.loss-lo)/Math.max(.0001,hi-lo)*150;
if(i)x.lineTo(px,py);else x.moveTo(px,py)});x.stroke();x.fillStyle='#d8e7f5';x.fillText('max '+hi.toFixed(3),20,20);x.fillText('min '+lo.toFixed(3),20,207)}
async function refresh(){try{let d=await (await fetch('/api/status')).json();
document.getElementById('status').innerHTML='<strong>'+d.state+'</strong><br>Mode: '+d.backend+'<br>Seed: '+(d.seed??'—')+'<br>Budget: '+(d.budget_candidates??'—');
document.getElementById('evidence').innerHTML='Episodes: '+d.episodes+'<br>Passed: '+d.passed+'<br>Failed: '+d.failed+
'<br>Stored candidates: '+d.candidates+'<br>Completed trials: '+d.trials.length;
document.getElementById('result').textContent=d.result?JSON.stringify({baseline_train_loss:d.result.baseline_train_loss,
best_train_loss:d.result.best_train_loss,baseline_validation_loss:d.result.baseline_validation_loss,
best_validation_loss:d.result.best_validation_loss,best_config:d.result.best_config,status:d.result.status},null,2):'No completed run.';
chart(d.trials);document.getElementById('start').disabled=d.state==='RUNNING';
document.getElementById('resume').disabled=d.state!=='PAUSED';document.getElementById('pause').disabled=d.state!=='RUNNING';
document.getElementById('stop').disabled=d.state!=='RUNNING';}catch(e){document.getElementById('status').textContent=String(e)}}
refresh();setInterval(refresh,1000);
</script></html>"""


class LabState:
    def __init__(self, data_dir):
        self.root = Path(data_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.token = secrets.token_urlsafe(32)
        self.state = "IDLE"
        self.seed = None
        self.budget = None
        self.result = None
        self.thread = None
        self.stop_event = threading.Event()
        self.lock = threading.Lock()

    def start(self, seed, budget, resume=False):
        if not isinstance(seed, int) or not 0 <= seed <= 2147483647 or \
                not isinstance(budget, int) or not 1 <= budget <= 1000:
            raise ValueError("seed/budget outside permitted range")
        with self.lock:
            if self.thread and self.thread.is_alive():
                raise ValueError("worker already running or stopping")
            if resume and (self.state != "PAUSED" or (seed, budget) != (self.seed, self.budget)):
                raise ValueError("resume requires the same paused run and budget")
            self.seed, self.budget = seed, budget
            self.result = None
            self.stop_event.clear()
            self.state = "RUNNING"
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def _run(self):
        try:
            result = train(self.root, self.budget, self.seed, self.stop_event.is_set)
            with self.lock:
                self.result = result
                self.state = "PAUSED" if result["status"] == "PAUSED" and self.state != "STOPPING" else \
                    "STOPPED" if self.state == "STOPPING" else "COMPLETED"
        except Exception as exc:
            with self.lock:
                self.result = {"error": str(exc)}
                self.state = "ERROR"

    def interrupt(self, stop=False):
        with self.lock:
            if self.state != "RUNNING":
                raise ValueError("no active worker")
            self.state = "STOPPING" if stop else "PAUSING"
            self.stop_event.set()

    def snapshot(self):
        episodes = passed = failed = candidates = 0
        dbpath = self.root / "flightlab.sqlite"
        if dbpath.exists():
            try:
                with sqlite3.connect(f"file:{dbpath}?mode=ro", uri=True, timeout=2) as db:
                    episodes, passed, failed = db.execute("SELECT COUNT(*),COALESCE(SUM(status='PASS'),0),COALESCE(SUM(status='FAIL'),0) FROM episodes").fetchone()
                    candidates = db.execute("SELECT COUNT(*) FROM candidates").fetchone()[0]
            except sqlite3.OperationalError:
                pass  # The first schema transaction may still be in progress.
        with self.lock:
            seed, state, budget, result = self.seed, self.state, self.budget, self.result
        trials = []
        if seed is not None:
            from .evaluate import EVALUATOR_VERSION
            from .protocol import SCHEMA_HASH, canonical_hash
            exp_id = "toy-random-" + canonical_hash([SCHEMA_HASH, seed, EVALUATOR_VERSION])[:12]
            path = self.root / "checkpoints" / (exp_id + ".json")
            if path.exists():
                trials = json.loads(path.read_text()).get("trials", [])
        return {"backend": BACKEND, "state": state, "seed": seed, "budget_candidates": budget,
                "episodes": episodes, "passed": passed, "failed": failed,
                "candidates": candidates, "trials": trials, "result": result}


def serve(data_dir, host="127.0.0.1", port=8765):
    if host not in ("127.0.0.1", "localhost"):
        raise ValueError("dashboard only binds to loopback")
    state = LabState(data_dir)

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, payload, mime="application/json"):
            body = payload.encode()
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _host_ok(self):
            return self.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")

        def do_GET(self):
            if not self._host_ok():
                self._send(403, '{"error":"invalid host"}')
            elif urlsplit(self.path).path == "/":
                self._send(200, HTML.replace("__TOKEN__", json.dumps(state.token)), "text/html")
            elif urlsplit(self.path).path == "/api/status":
                self._send(200, json.dumps(state.snapshot()))
            else:
                self._send(404, '{"error":"not found"}')

        def do_POST(self):
            if not self._host_ok() or self.headers.get("X-FlightLab-Token") != state.token:
                self._send(403, '{"error":"invalid host or token"}')
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 <= length <= 1024:
                    raise ValueError("request too large")
                body = json.loads(self.rfile.read(length))
                action = urlsplit(self.path).path
                if action in ("/api/start", "/api/resume"):
                    state.start(body["seed"], body["budget_candidates"], action == "/api/resume")
                elif action in ("/api/pause", "/api/stop"):
                    state.interrupt(action == "/api/stop")
                else:
                    self._send(404, '{"error":"not found"}')
                    return
                self._send(200, json.dumps({"state": state.state}))
            except (ValueError, KeyError, TypeError) as exc:
                self._send(400, json.dumps({"error": str(exc)}))

    server = ThreadingHTTPServer((host, port), Handler)
    try:
        print(f"{BACKEND} — http://{host}:{server.server_port}", flush=True)
        server.serve_forever()
    finally:
        if state.state == "RUNNING":
            state.interrupt(stop=True)
        if state.thread and state.thread.is_alive():
            state.thread.join(timeout=30)
        server.server_close()
