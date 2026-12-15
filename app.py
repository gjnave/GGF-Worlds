"""Local GGF Worlds UI and exclusive inference worker."""
import asyncio
import json
import math
import os
import re
import secrets
import socket
import ipaddress
import subprocess
import sys
import webbrowser
from datetime import datetime
from pathlib import Path
from aiohttp import web
from public_access import PublicAccess

ROOT = Path(__file__).resolve().parent
public = PublicAccess(ROOT)
WORLDS = ROOT / "worlds"
WORLDS.mkdir(exist_ok=True)
state = {"busy": False, "stage": "Ready", "id": "", "error": ""}
worker = None
job = None
lan_site = None
lan_host = ""
lan_key = ""
exiting = asyncio.Event()
sizes = {"Preview": (640,352), "Landscape": (832,480), "HD": (1280,704)}
moves = {"Hold":"idle","Forward":"W","Back":"S","Slide left":"A","Slide right":"D","Turn left":"Left","Turn right":"Right","Look up":"Up","Look down":"Down","Orbit left":"A+Right","Orbit right":"D+Left"}
styles = ["real-world footage","CG","animation/anime","video game"]
views = ["third-person observer","third-person follow","first-person","second-person"]


def save(p):
    target = WORLDS / p["id"] / "world.json"
    tmp = target.with_suffix(".pending")
    tmp.write_text(json.dumps(p, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(target)


def read(id):
    if not re.fullmatch(r"[0-9a-f]{16}", id): raise web.HTTPBadRequest(text="Invalid world")
    file = WORLDS / id / "world.json"
    if not file.is_file(): raise web.HTTPNotFound(text="World not found")
    return json.loads(file.read_text(encoding="utf-8"))


def field(d, key, default="", limit=2000):
    value = d.get(key, default)
    if not isinstance(value, str) or len(value) > limit: raise ValueError(f"Invalid {key}")
    return value.strip()


async def release():
    global worker
    proc, worker = worker, None
    if proc and proc.returncode is None:
        if os.name == "nt":
            killer = await asyncio.create_subprocess_exec("taskkill", "/pid", str(proc.pid), "/t", "/f",
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
            await killer.wait()
        else: proc.kill()
        await proc.wait()


async def render(p, shot):
    global worker
    try:
        if not worker or worker.returncode is not None:
            with (ROOT / "worker.log").open("a", encoding="utf-8") as log:
                worker = await asyncio.create_subprocess_exec(sys.executable, "-u", str(ROOT/"worker.py"),
                    cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                    creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        worker.stdin.write((json.dumps(dict(project=p, shot=shot))+"\n").encode())
        await worker.stdin.drain()
        while raw := await worker.stdout.readline():
            msg = json.loads(raw)
            if "error" in msg: raise RuntimeError(msg["error"])
            if "stage" in msg: state["stage"] = msg["stage"]
            if "done" in msg:
                p["shots"].append(dict(shot, **msg["done"]))
                save(p)
                state["stage"] = f"Turn {len(p['shots'])} saved"
                return
        raise RuntimeError("The worker stopped. See worker.log.")
    except asyncio.CancelledError:
        state.update(stage="Cancelled. Previous turns are saved.")
        await release()
    except Exception as e:
        state.update(error=str(e),stage="Render failed")
        await release()
    finally: state["busy"] = False


async def generate(request):
    global job
    data = await request.json()
    if state["busy"]: raise web.HTTPConflict(text="A turn is already rendering")
    try:
        frames = int(data["frames"])
        if frames not in (24,48,72,120): raise ValueError("Invalid duration")
        key = field(data,"move","Hold")
        movement = moves[key]
        shot = dict(frames=frames,camera=f"{movement} {frames/24:g}",move=key,
                    action=field(data,"action"),description=field(data,"description"))
        path = field(data, "timeline", limit=500)
        if path:
            elapsed = 0.
            for part in path.split(","):
                match = re.fullmatch(r"(W|A|S|D|Left|Right|Up|Down|Shift|idle)((?:\+(?:W|A|S|D|Left|Right|Up|Down|Shift))*)\s+(\d+(?:\.\d+)?)", part.strip(), re.I)
                if not match: raise ValueError("Use camera steps like W 1, D+Left 1.")
                seconds = float(match[3])
                if not 0 < seconds <= 5: raise ValueError("Each move needs a positive duration up to 5 seconds.")
                elapsed += seconds
            if not math.isclose(elapsed, frames / 24, abs_tol=.01): raise ValueError("Camera steps must add up to the shot duration.")
            shot.update(camera=path, move="Camera path")
        if data.get("id"): p = read(data["id"])
        else:
            width,height = sizes[data["size"]]
            scene,subject = field(data,"scene"),field(data,"subject")
            if not scene or not subject: raise ValueError("Enter the scene and subject first.")
            seed = int(data.get("seed",42))
            if seed < 0 or seed > 2147483647: raise ValueError("Seed must be 0–2147483647")
            if data["style"] not in styles or data["view"] not in views: raise ValueError("Invalid style or viewpoint")
            p = dict(id=secrets.token_hex(8),title=field(data,"title","Untitled world",100) or "Untitled world",
                     created=datetime.now().isoformat(timespec="seconds"),width=width,height=height,seed=seed,
                     scene=scene,subject=subject,style=data["style"],view=data["view"],shots=[])
            (WORLDS/p["id"]).mkdir()
            save(p)
    except (ValueError, KeyError,TypeError) as e: raise web.HTTPBadRequest(text=str(e))
    state.update(busy=True,id=p["id"],stage="Starting worker",error="")
    job = asyncio.create_task(render(p, shot))
    return web.json_response(p)


async def info(request):
    worlds = []
    for f in WORLDS.glob("*/world.json"):
        p = read(f.parent.name)
        worlds.append(dict(id=p["id"], title=p["title"], turns=len(p["shots"]), created=p["created"]))
    models = []
    for m in json.loads((ROOT/"models.json").read_text()):
        f=ROOT/"models"/Path(m["path"]).name
        models.append(dict(name=f.name,ready=f.exists() and f.stat().st_size==m["size"]))
    host_local = request.get("is_local", False)
    link = f"http://{lan_host}/connect?key={lan_key}" if host_local and lan_site else ""
    return web.json_response(dict(**state,worlds=sorted(worlds,key=lambda x:x["created"],reverse=True),models=models,
                                  phone=link, public=public.link if host_local else "", local=host_local))


async def world(request): return web.json_response(read(request.match_info["id"]))


async def video(request):
    p=read(request.match_info["id"])
    name=request.match_info["name"]
    if name not in {s["video"] for s in p["shots"]}: raise web.HTTPNotFound()
    return web.FileResponse(WORLDS/p["id"]/name)


async def control(request):
    action=request.match_info["action"]
    if action=="cancel" and state["busy"]:
        job.cancel()
        await job
    elif state["busy"]: raise web.HTTPConflict(text="Cancel the current turn first.")
    elif action in ("release","exit"):
        await release()
        state.update(stage="GPU released",error="")
        if action=="exit": asyncio.get_running_loop().call_later(.3, exiting.set)
    return web.json_response(state)


async def home(request): return web.FileResponse(ROOT/"index.html")
async def logo(request): return web.FileResponse(ROOT/"logo.png")

async def phone(request):
    global lan_host, lan_site, lan_key
    if not request.get("is_local"): raise web.HTTPForbidden()
    if lan_site:
        await lan_site.stop()
        lan_site, lan_key, lan_host = None, "", ""
    else:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            # UDP connect selects the default interface without sending data.
            s.connect(("192.0.2.1", 9))
            ip = s.getsockname()[0]
        if not ipaddress.ip_address(ip).is_private or ip.startswith("127."):
            raise web.HTTPBadRequest(text="Connect this PC to your private Wi-Fi or Ethernet network.")
        port = int((ROOT / "session.port").read_text())
        site = web.TCPSite(request.app["runner"], ip, port)
        await site.start()
        lan_site, lan_host, lan_key = site, f"{ip}:{port}", secrets.token_urlsafe(24)
    return web.json_response({"enabled": bool(lan_site)})

async def connect(request):
    if request.get("is_public"):
        key = request.match_info.get("key", request.query.get("key", ""))
        if not public.link or not secrets.compare_digest(key, public.key):
            raise web.HTTPForbidden(text="Open the complete phone link from Settings on your PC.")
        # Render in place. Phone browsers may block cookies or omit Strict
        # cookies on a cross-site redirect. The page also authenticates requests
        # using its URL token, so playback and API calls do not require cookies.
        response = await home(request)
        response.set_cookie("worlds_public",public.key,httponly=True,secure=True,samesite="Lax")
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["Cache-Control"]="no-store"
        return response
    if not lan_site or request.host != lan_host or not secrets.compare_digest(request.query.get("key",""),lan_key):
        raise web.HTTPForbidden()
    response = web.HTTPFound("/")
    response.set_cookie("worlds_session",lan_key,httponly=True,samesite="Strict")
    response.headers["Referrer-Policy"]="no-referrer"
    response.headers["Cache-Control"]="no-store"
    return response


async def public_toggle(request):
    if not request.get("is_local"): raise web.HTTPForbidden()
    async with public.lock:
        try:
            if public.link: await public.stop()
            else: await public.start(request.app["runner"])
        except Exception as e:
            raise web.HTTPBadRequest(text=str(e) or "Phone connection timed out. Try again.")
    return web.json_response({"enabled":bool(public.link)})

@web.middleware
async def local(request,handler):
    address = request.transport.get_extra_info("sockname")
    is_public = bool(public.port and address[1] == public.port)
    local_socket = address[0] == "127.0.0.1" and not is_public
    request["is_local"] = local_socket
    request["is_public"] = is_public
    if is_public:
        if not public.link or request.host != public.host: raise web.HTTPForbidden()
        connect_route = request.path == "/connect" or re.fullmatch(r"/connect/[A-Za-z0-9_-]{43}",request.path)
        token = request.headers.get("X-Worlds-Key", "")
        # Native video players cannot attach custom headers. Only media GET/HEAD
        # accepts a query credential; mutations still require the same origin.
        if request.method in ("GET","HEAD") and request.path.startswith("/video/"):
            token = request.query.get("key", token)
        authenticated = secrets.compare_digest(request.cookies.get("worlds_public", ""),public.key) or secrets.compare_digest(token,public.key)
        if not connect_route and request.path != "/logo.png" and not authenticated:
            raise web.HTTPForbidden(text="Open the complete phone link from Settings on your PC.")
    elif local_socket:
        if request.host.split(":")[0] not in ("localhost","127.0.0.1"): raise web.HTTPForbidden()
    else:
        if not lan_site or request.host != lan_host: raise web.HTTPForbidden()
        if request.path!="/connect" and not secrets.compare_digest(request.cookies.get("worlds_session",""),lan_key):
            raise web.HTTPForbidden()
    origin = ("https://" if is_public else "http://")+request.host
    if request.method=="POST" and request.headers.get("Origin") != origin: raise web.HTTPForbidden()
    response = await handler(request)
    response.headers["Referrer-Policy"]="no-referrer"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["X-Robots-Tag"]="noindex, nofollow"
    response.headers["Cache-Control"]="no-store"
    return response


async def main():
    import msvcrt
    lock = (ROOT / "session.lock").open("a+b")
    lock.seek(0)
    try: msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        address = ROOT / "session.port"
        if address.is_file() and "--no-browser" not in sys.argv:
            port = int(address.read_text())
            if 8786 <= port < 8816: webbrowser.open(f"http://127.0.0.1:{port}")
        print("GGF Worlds is already running.")
        return
    app=web.Application(middlewares=[local],client_max_size=32000)
    app.add_routes([web.get("/",home),web.get("/logo.png",logo),web.get("/api/status",info),
        web.get("/api/world/{id}",world),web.get("/video/{id}/{name}",video),
        web.get("/connect",connect),web.get("/connect/{key:[A-Za-z0-9_-]{43}}",connect),web.post("/api/phone",phone),web.post("/api/public",public_toggle),
        web.post("/api/generate",generate),web.post("/api/{action:cancel|release|exit}",control)])
    runner=web.AppRunner(app)
    app["runner"]=runner
    await runner.setup()
    for port in range(8786,8816):
        try: await web.TCPSite(runner,"127.0.0.1",port).start()
        except OSError: continue
        break
    else: raise RuntimeError("No free local port")
    url=f"http://127.0.0.1:{port}"
    (ROOT / "session.port").write_text(str(port))
    print(url,flush=True)
    if "--no-browser" not in sys.argv: webbrowser.open(url)
    try: await exiting.wait()
    finally:
        if job and not job.done(): job.cancel(); await job
        await release()
        await public.stop()
        await runner.cleanup()


if __name__=="__main__": asyncio.run(main())
