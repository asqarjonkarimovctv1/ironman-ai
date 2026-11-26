"""Loopback-only, exact-frame local review interface."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
from urllib.parse import parse_qs, urlsplit

from .references import connect, frame_annotation, save_annotation, save_segment, summary, LANDMARKS, EMITTERS

HTML = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Film References</title><style>
body{background:#10151e;color:#edf4fa;font:15px system-ui;margin:24px;max-width:1500px}
a{color:#79d8dd}h1{font-size:1.5rem}p,small{color:#a8bdcc}.badge{color:#ffe3ad;background:#48331e;padding:7px 10px}
.grid{display:grid;grid-template-columns:minmax(400px,2fr) minmax(310px,1fr);gap:20px}
.panel{background:#192330;border:1px solid #354456;border-radius:10px;padding:16px;margin-bottom:16px}
.frame{position:relative;max-width:100%;display:inline-block}.frame img{display:block;width:100%;height:auto}
.frame canvas{position:absolute;inset:0;width:100%;height:100%;cursor:crosshair}
input,select,textarea{background:#0d1824;color:white;border:1px solid #637b8d;padding:6px;font:inherit;max-width:100%}
input[type=number]{width:90px}button{background:#2e8589;color:white;border:0;border-radius:5px;padding:8px 12px;margin:4px;cursor:pointer}
button:hover{background:#41a4a9}label{display:inline-block;margin:5px}pre{white-space:pre-wrap;overflow-wrap:anywhere}
</style><h1>Film References</h1><p class="badge">FILM / MANUAL REVIEW · No V4 physics inference</p>
<p>Exact local frames. Choose joint click or box drag; review model proposals before saving. Yellow boxes are unverified predictions.</p>
<div class="grid"><main><section class="panel">
<label>Review target <select id="task"></select></label><label>Model overlay <select id="modelSelect"></select></label>
<label>Frame <input id="frame" type="number" min="0"></label>
<button onclick="step(-1)">◀ One frame</button><button onclick="step(1)">One frame ▶</button><button onclick="openFrame()">Open frame</button>
<div id="info"></div><div class="frame"><img id="image" alt="Exact video frame"><canvas id="overlay" width="1280" height="720"></canvas></div>
<p>Original video playback <button onclick="video.playbackRate=.25">0.25×</button><button onclick="video.playbackRate=.5">0.5×</button><button onclick="video.playbackRate=1">1×</button></p>
<video id="video" controls width="100%"></video><small>Video seeking is approximate. Use the exact frame image for landmark corrections.</small>
</section></main><aside><section class="panel"><h2>Review frame</h2>
<label>Presence <select id="presence"><option>UNKNOWN</option><option>VISIBLE</option><option>NOT_VISIBLE</option></select></label>
<label>Camera <select id="view"></select></label><label>Mode <select id="mode"><option value="joint">Joint click</option><option value="box">Suit box drag</option></select></label>
<label>Joint <select id="joint"></select></label><button onclick="clearJoint()">Clear joint</button><button onclick="clearBox()">Clear box</button>
<button onclick="useProposal()">Use first model box</button><button onclick="useProposalPose()">Use model joints (unverified)</button>
<button onclick="confirmJoint()">Confirm selected joint</button><p id="points"></p><p id="modelInfo"></p>
<h3>Visible repulsor status</h3><div id="emitters"></div>
<label>Review status <select id="reviewStatus"><option>NEEDS_REVIEW</option><option>VERIFIED</option></select></label>
<label>Notes <textarea id="notes" rows="2"></textarea></label>
<button onclick="save()">Save frame correction</button><p id="result"></p></section>
<section class="panel"><h2>Maneuver segment</h2><label>ID <input id="segment" value="manual-001"></label><br>
<label>First <input id="first" type="number"></label><label>Last <input id="last" type="number"></label><br>
<label>Labels, comma-separated <input id="labels" placeholder="banked_turn,boost"></label>
<label>Phase <input id="phase" placeholder="entry"></label><br><button onclick="saveSegment()">Save segment</button>
<p>Segments cannot cross proposed shot boundaries; verify boundaries before labeling.</p></section>
<section class="panel"><h2>Evidence</h2><pre id="summary"></pre></section></aside></div>
<script>
const token=__TOKEN__, source=__SOURCE__, tasks=__TASKS__, pool=__POOL__, queue=__QUEUE__, models=__MODELS__, joints=__JOINTS__, emitters=__EMITTERS__, views=__VIEWS__;
let current=0, predictions=[], dragStart=null, annotation={pose_2d:{},repulsors:{},camera_view:'UNKNOWN',presence:'UNKNOWN',review_status:'NEEDS_REVIEW'};
const $=x=>document.getElementById(x); const video=$('video');video.src='/media';
for(let t of tasks){let opt=new Option(t.reference_id+' · '+t.suggested_label+' ['+t.first_frame+'–'+t.last_frame+']',t.reference_id);$('task').add(opt)}
for(let f of queue)$('task').add(new Option('Review priority '+f.frame_id+' · '+f.reasons,'Q:'+f.frame_id));
for(let f of pool)$('task').add(new Option('Pool '+f.frame_id+' · '+f.status,'P:'+f.frame_id));
for(let m of models)$('modelSelect').add(new Option(m.model_hash.slice(0,12)+' · '+m.frames+' frames',m.model_hash));
$('modelSelect').onchange=()=>openFrame(current);
for(let j of joints)$('joint').add(new Option(j,j));for(let v of views)$('view').add(new Option(v,v));
for(let e of emitters){let row=document.createElement('label');row.textContent=e+' ';
let select=document.createElement('select');select.id='em-'+e;for(let value of ['UNKNOWN','VISIBLE_EMISSION','NO_VISIBLE_EMISSION','OCCLUDED','NOT_PRESENT_ON_SUIT'])select.add(new Option(value,value));row.append(select);$('emitters').append(row,document.createElement('br'))}
$('task').onchange=()=>{let value=$('task').value;if(value.startsWith('Q:')||value.startsWith('P:'))return openFrame(Number(value.slice(2)));
let t=tasks.find(x=>x.reference_id===value);$('first').value=t.first_frame;$('last').value=t.last_frame;openFrame(t.first_frame)};
function step(n){openFrame(current+n)}
async function openFrame(n){n=Number(n??$('frame').value);if(!Number.isInteger(n)||n<0||n>=source.declared_frames)return;
current=n;$('frame').value=n;let r=await fetch('/api/frame?id='+n+'&model='+encodeURIComponent($('modelSelect').value));let d=await r.json();
if(!r.ok){$('result').textContent=d.error;return}
annotation=d.annotation||{pose_2d:{},repulsors:{},camera_view:'UNKNOWN',presence:'UNKNOWN',review_status:'NEEDS_REVIEW'};
predictions=d.predictions||[];
$('presence').value=annotation.presence||'UNKNOWN';$('view').value=annotation.camera_view||'UNKNOWN';
$('reviewStatus').value=annotation.review_status||'NEEDS_REVIEW';$('notes').value=annotation.notes||'';
for(let e of emitters)$('em-'+e).value=annotation.repulsors?.[e]||'UNKNOWN';
$('image').src='/api/frame-image?id='+n;$('info').textContent='Frame '+n+' · PTS '+d.frame.pts.toFixed(6)+' s · Shot '+d.frame.shot_id+' · change '+d.frame.change.toFixed(1);
video.currentTime=d.frame.pts;
$('modelInfo').textContent=predictions.map(p=>p.model_hash.slice(0,8)+': '+p.detections.length+' unverified person/suit proposals').join(' · ')||'No model inference';draw()}
function draw(){let c=$('overlay'),ctx=c.getContext('2d');ctx.clearRect(0,0,c.width,c.height);
for(let pred of predictions)for(let item of pred.detections){let b=item.bbox_norm;if(!b)continue;ctx.strokeStyle='#ffca5c';ctx.setLineDash([8,6]);ctx.lineWidth=2;ctx.strokeRect(b[0]*c.width,b[1]*c.height,(b[2]-b[0])*c.width,(b[3]-b[1])*c.height);
for(let p of Object.values(item.pose_2d||{})){ctx.beginPath();ctx.arc(p.x*c.width,p.y*c.height,3,0,7);ctx.stroke()}}
ctx.setLineDash([]);if(annotation.bbox){let b=annotation.bbox;ctx.strokeStyle='#51f1d0';ctx.lineWidth=3;ctx.strokeRect(b[0]*c.width,b[1]*c.height,(b[2]-b[0])*c.width,(b[3]-b[1])*c.height)}
for(let [name,p] of Object.entries(annotation.pose_2d||{})){if(!p)continue;ctx.fillStyle=p.manuallyVerified?'#51f1d0':'#ffca5c';ctx.beginPath();ctx.arc(p.x*c.width,p.y*c.height,5,0,7);ctx.fill();ctx.fillStyle='#0b1420';ctx.fillRect(p.x*c.width+7,p.y*c.height-12,ctx.measureText(name).width+7,16);ctx.fillStyle='white';ctx.fillText(name,p.x*c.width+10,p.y*c.height)}
$('points').textContent=Object.values(annotation.pose_2d||{}).filter(p=>p?.manuallyVerified).length+' human confirmed joints · '+(annotation.bbox?'box set':'no box')}
function coord(e){let r=$('overlay').getBoundingClientRect();return [Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)),Math.max(0,Math.min(1,(e.clientY-r.top)/r.height))]}
$('overlay').onpointerdown=e=>{if($('mode').value==='box')dragStart=coord(e)};
$('overlay').onpointerup=e=>{let pos=coord(e);if($('mode').value==='box'){if(!dragStart)return;
let box=[Math.min(pos[0],dragStart[0]),Math.min(pos[1],dragStart[1]),Math.max(pos[0],dragStart[0]),Math.max(pos[1],dragStart[1])];dragStart=null;
if((box[2]-box[0])*(box[3]-box[1])>.0001){annotation.bbox=box;$('presence').value='VISIBLE'}}else{
annotation.pose_2d??={};annotation.pose_2d[$('joint').value]={x:pos[0],y:pos[1],confidence:1,visibility:'VISIBLE',occluded:false,manuallyVerified:true}}draw()};
function clearJoint(){annotation.pose_2d[$('joint').value]=null;draw()}
function clearBox(){delete annotation.bbox;draw()}
function useProposal(){let item=predictions.flatMap(p=>p.detections).find(x=>x.bbox_norm);if(!item)return;
annotation.bbox=item.bbox_norm;$('presence').value='VISIBLE';draw()}
function overlap(a,b){let w=Math.max(0,Math.min(a[2],b[2])-Math.max(a[0],b[0])),h=Math.max(0,Math.min(a[3],b[3])-Math.max(a[1],b[1]));return w*h}
function useProposalPose(){let choices=predictions.flatMap(p=>p.detections).filter(x=>Object.keys(x.pose_2d||{}).length);
let item=annotation.bbox?choices.sort((a,b)=>overlap(b.bbox_norm,annotation.bbox)-overlap(a.bbox_norm,annotation.bbox))[0]:choices[0];if(!item)return;
annotation.pose_2d={};for(let [name,p] of Object.entries(item.pose_2d)){annotation.pose_2d[name]={...p,manuallyVerified:false}};draw()}
function confirmJoint(){let p=annotation.pose_2d?.[$('joint').value];if(p){p.manuallyVerified=true;p.confidence=1;p.visibility='VISIBLE';draw()}}
async function post(path,data){let r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-FlightLab-Token':token},body:JSON.stringify(data)});let result=await r.json();$('result').textContent=JSON.stringify(result);return r.ok}
async function save(){annotation.presence=$('presence').value;annotation.camera_view=$('view').value;annotation.repulsors={};for(let e of emitters)annotation.repulsors[e]=$('em-'+e).value;annotation.review_status=$('reviewStatus').value;annotation.notes=$('notes').value;
if(annotation.presence!=='VISIBLE'){delete annotation.bbox;annotation.pose_2d={}}
if(await post('/api/annotation',{frame_id:current,payload:annotation}))loadSummary()}
async function saveSegment(){await post('/api/segment',{segment_id:$('segment').value,first_frame:Number($('first').value),last_frame:Number($('last').value),labels:$('labels').value.split(',').map(s=>s.trim()).filter(Boolean),phase:$('phase').value})}
async function loadSummary(){$('summary').textContent=JSON.stringify(await (await fetch('/api/summary')).json(),null,2)}
loadSummary();$('task').dispatchEvent(new Event('change'));
</script></html>'''


def serve(root, digest, host="127.0.0.1", port=8766):
    if host not in ("127.0.0.1", "localhost"):
        raise ValueError("film review binds only to loopback")
    db = connect(root)
    source = db.execute("SELECT * FROM sources WHERE hash=? AND state='COMPLETE'", (digest,)).fetchone()
    if source is None:
        raise ValueError("import the source first")
    tasks = [dict(x) for x in db.execute("SELECT * FROM tasks WHERE source_hash=? ORDER BY reference_id", (digest,))]
    pool=[];queue=[];models=[]
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='review_pool'").fetchone():
        latest=db.execute("SELECT version FROM review_pool WHERE source_hash=? ORDER BY rowid DESC LIMIT 1",(digest,)).fetchone()
        if latest:
            pool=[dict(x) for x in db.execute("SELECT frame_id,status FROM review_pool WHERE source_hash=? AND version=? ORDER BY frame_id",(digest,latest[0]))]
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='review_queue'").fetchone():
        latest=db.execute("SELECT version FROM review_queue WHERE source_hash=? ORDER BY rowid DESC LIMIT 1",(digest,)).fetchone()
        if latest:
            queue=[{"frame_id":x["frame_id"],"reasons":", ".join(json.loads(x["reasons"]))}
                   for x in db.execute("SELECT frame_id,reasons FROM review_queue WHERE source_hash=? AND version=? ORDER BY priority DESC",(digest,latest[0]))]
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='predictions'").fetchone():
        models=[{"model_hash":x[0],"frames":x[1]} for x in db.execute(
                "SELECT model_hash,COUNT(*) FROM predictions WHERE source_hash=? GROUP BY model_hash ORDER BY MAX(rowid) DESC",(digest,))]
    folder = Path(root) / "references" / "frames" / digest
    token = secrets.token_urlsafe(32)
    html = HTML.replace("__TOKEN__", json.dumps(token)).replace("__SOURCE__", json.dumps(dict(source)))
    for key, value in (("TASKS", tasks), ("POOL", pool), ("QUEUE", queue), ("MODELS",models),
                       ("JOINTS", LANDMARKS), ("EMITTERS", EMITTERS),
                       ("VIEWS", ("FRONT", "REAR", "SIDE_LEFT", "SIDE_RIGHT", "TOP", "BOTTOM", "THREE_QUARTER", "POV", "UNKNOWN"))):
        html = html.replace("__"+key+"__", json.dumps(value))
    db.close()

    class Handler(BaseHTTPRequestHandler):
        def send_body(self, code, body, mime="application/json", extra=None):
            if isinstance(body, str): body = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items(): self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost"):
                return self.send_body(403, '{"error":"invalid host"}')
            url = urlsplit(self.path)
            if url.path == "/": return self.send_body(200, html, "text/html; charset=utf-8")
            if url.path == "/media":
                path = Path(source["local_path"])
                if not path.is_file(): return self.send_body(404, b"")
                total = path.stat().st_size; requested=self.headers.get("Range", "")
                try:
                    start = int(requested.split("=")[1].split("-")[0]) if requested.startswith("bytes=") else 0
                    specified_end = requested.split("=")[1].split("-")[1] if requested.startswith("bytes=") else ""
                    end = min(int(specified_end) if specified_end else start+1024*1024-1, total-1)
                    if not 0 <= start < total: raise ValueError()
                    if end < start: raise ValueError()
                except ValueError: return self.send_body(416, b"")
                with path.open("rb") as f: f.seek(start); chunk=f.read(end-start+1)
                return self.send_body(206, chunk, "video/mp4", {"Accept-Ranges":"bytes", "Content-Range":f"bytes {start}-{end}/{total}"})
            if url.path in ("/api/frame", "/api/frame-image"):
                try: fid=int(parse_qs(url.query)["id"][0])
                except (ValueError, KeyError, IndexError): return self.send_body(400, '{"error":"invalid frame"}')
                if not 0 <= fid < source["declared_frames"]: return self.send_body(404, '{"error":"frame missing"}')
                if url.path.endswith("image"):
                    path=folder/f"{fid:06d}.jpg"
                    return self.send_body(200, path.read_bytes(), "image/jpeg") if path.exists() else self.send_body(404, '{"error":"materialize frames first"}')
                with connect(root) as conn:
                    frame=conn.execute("SELECT * FROM frames WHERE source_hash=? AND frame_id=?", (digest,fid)).fetchone()
                    annotation=frame_annotation(conn,digest,fid)
                    predictions=[]
                    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='predictions'").fetchone():
                        chosen=parse_qs(url.query).get("model",[""])[0]
                        if chosen:
                            predictions=[json.loads(x[0]) for x in conn.execute("SELECT payload FROM predictions WHERE source_hash=? AND frame_id=? AND model_hash=?",(digest,fid,chosen))]
                        else:
                            predictions=[json.loads(x[0]) for x in conn.execute("SELECT payload FROM predictions WHERE source_hash=? AND frame_id=? ORDER BY rowid DESC LIMIT 2",(digest,fid))]
                return self.send_body(200,json.dumps({"frame":dict(frame),"annotation":annotation,"predictions":predictions}))
            if url.path == "/api/summary":
                with connect(root) as conn: result=summary(conn,digest)
                return self.send_body(200,json.dumps(result))
            return self.send_body(404,'{"error":"not found"}')

        def do_POST(self):
            if self.headers.get("Host", "").split(":")[0] not in ("127.0.0.1", "localhost") or self.headers.get("X-FlightLab-Token") != token:
                return self.send_body(403,'{"error":"invalid token/host"}')
            try:
                size=int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 16000: raise ValueError("invalid request size")
                data=json.loads(self.rfile.read(size))
                with connect(root) as conn:
                    if urlsplit(self.path).path == "/api/annotation":
                        revision=save_annotation(conn,digest,data["frame_id"],data["payload"])
                    elif urlsplit(self.path).path == "/api/segment":
                        revision=save_segment(conn,digest,data["segment_id"],data["first_frame"],data["last_frame"],data["labels"],data.get("phase"))
                    else: return self.send_body(404,'{"error":"not found"}')
                return self.send_body(200,json.dumps({"revision":revision}))
            except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
                return self.send_body(400,json.dumps({"error":str(exc)}))

    server=ThreadingHTTPServer((host,port),Handler)
    try:
        print(f"Film References / local human review — http://{host}:{server.server_port}",flush=True)
        server.serve_forever()
    finally:
        server.server_close()
