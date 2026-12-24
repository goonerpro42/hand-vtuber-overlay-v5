import asyncio
import json
import sys
import threading
import webbrowser
from pathlib import Path

from aiohttp import web
from pynput import keyboard, mouse

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ASSETS = ROOT / "assets"
HOST, PORT = "127.0.0.1", 8765
clients = set()
loop = None
pressed = set()
state = {
    "left": "left_rest",
    "right_click": False,
    "mouse_x": 0.5,
    "mouse_y": 0.5,
    "visible": True,
    "sensitivity": 1.0,
}


def publish():
    if loop and loop.is_running():
        asyncio.run_coroutine_threadsafe(broadcast(), loop)


async def broadcast():
    message = json.dumps(state)
    for ws in list(clients):
        try:
            await ws.send_str(message)
        except Exception:
            clients.discard(ws)


def update_left():
    # W = sprite 3; Space = sprite 2. Physical VK code keeps W working
    # regardless of the currently selected keyboard layout on Windows.
    if "w" in pressed:
        state["left"] = "left_press_b"
    elif "space" in pressed:
        state["left"] = "left_press_a"
    else:
        state["left"] = "left_rest"
    publish()


def key_name(key):
    try:
        if key == keyboard.Key.space:
            return "space"
        vk = getattr(key, "vk", None)
        if vk == 0x57:
            return "w"
        char = getattr(key, "char", None)
        if char and char.lower() == "w":
            return "w"
    except Exception:
        pass
    return None


def key_press(key):
    name = key_name(key)
    if name and name not in pressed:
        pressed.add(name)
        update_left()


def key_release(key):
    name = key_name(key)
    if name and name in pressed:
        pressed.remove(name)
        update_left()


def mouse_move(x, y):
    try:
        from screeninfo import get_monitors
        monitor = get_monitors()[0]
        width, height = monitor.width, monitor.height
    except Exception:
        width, height = 1920, 1080
    state["mouse_x"] = max(0.0, min(1.0, x / max(1, width)))
    state["mouse_y"] = max(0.0, min(1.0, y / max(1, height)))
    publish()


def mouse_click(x, y, button, is_pressed):
    if str(button).endswith("right"):
        state["right_click"] = bool(is_pressed)
        publish()


OVERLAY_HTML = r'''<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
html,body{margin:0;width:100%;height:100%;overflow:hidden;background:transparent}
canvas{display:block;width:100vw;height:100vh}
</style></head><body>
<canvas id="scene" width="1920" height="1080"></canvas>
<script>
const names=["desk","left_rest","left_press_a","left_press_b","right_idle","right_click"];
const sprites={}; for(const n of names){const im=new Image();im.src="/assets/"+n+".webp";sprites[n]=im;}
const canvas=document.getElementById("scene"),ctx=canvas.getContext("2d");
let state={left:"left_rest",right_click:false,mouse_x:.5,mouse_y:.5,visible:true,sensitivity:1};
let armDx=0, armDy=0, armAngle=0, armReach=1;
function clamp(v,a,b){return Math.max(a,Math.min(b,v));}
function drawRightArm(name){
  const im=sprites[name]; if(!im||!im.complete||!im.naturalWidth)return;
  // Keep V2's smooth cursor-follow response, but convert its X/Y travel
  // into a shoulder-pivoted swing/reach so the upper end never detaches.
  const targetX=clamp((state.mouse_x-.5)*84,-42,42)*state.sensitivity;
  const targetY=clamp((state.mouse_y-.5)*48,-24,24)*state.sensitivity;
  armDx+=(targetX-armDx)*.22;
  armDy+=(targetY-armDy)*.22;
  const targetAngle=clamp((armDx/42)*.34+(armDy/24)*.17,-.48,.48);
  const targetReach=clamp(1+(armDx/42)*.035-(armDy/24)*.025,.94,1.06);
  armAngle+=(targetAngle-armAngle)*.22;
  armReach+=(targetReach-armReach)*.18;
  const shoulderX=790, shoulderY=500;
  ctx.save();
  ctx.translate(shoulderX,shoulderY);
  ctx.rotate(armAngle);
  // Tiny reach adjustment is scaled outward from the shoulder pivot.
  ctx.scale(armReach,armReach);
  ctx.translate(-shoulderX,-shoulderY);
  ctx.drawImage(im,0,0);
  ctx.restore();
}
function render(){
  ctx.clearRect(0,0,1920,1080);
  if(state.visible){
    const desk=sprites.desk;
    if(desk&&desk.complete&&desk.naturalWidth)ctx.drawImage(desk,0,0);
    const left=sprites[state.left]||sprites.left_rest;
    if(left&&left.complete&&left.naturalWidth)ctx.drawImage(left,0,0);
    drawRightArm(state.right_click?"right_click":"right_idle");
  }
  requestAnimationFrame(render);
}
render();
const ws=new WebSocket("ws://127.0.0.1:8765/ws");
ws.onmessage=e=>{try{state=JSON.parse(e.data)}catch(_){}};
</script></body></html>'''

CONTROL_HTML = r'''<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>HandVTuber V4 — управление</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#17151e;color:#f4f1fa;font:15px Segoe UI,Arial,sans-serif;padding:24px}
main{max-width:620px;margin:auto}h1{font-size:25px;margin:0 0 6px}.sub{color:#aaa4b8;margin:0 0 24px}
.card{background:#24212e;border:1px solid #393445;border-radius:14px;padding:18px;margin:14px 0}
.row{display:flex;align-items:center;justify-content:space-between;gap:14px}.key{display:inline-block;background:#393445;border:1px solid #625a70;border-radius:7px;padding:5px 10px;font-weight:700;min-width:42px;text-align:center}
.status{color:#9fe0ad}.muted{color:#aaa4b8;font-size:13px;line-height:1.5}button{background:#7040c4;color:white;border:0;border-radius:9px;padding:10px 15px;font-weight:600;cursor:pointer}button.secondary{background:#393445}input{width:100%;accent-color:#9c6af0;margin:16px 0 5px}
</style></head><body><main>
<h1>HandVTuber V4</h1><p class="sub">Окно управления моделью</p>
<div class="card"><div class="row"><b>Подключение</b><span id="status" class="status">Подключение…</span></div><p class="muted">Оверлей для OBS: <b>http://127.0.0.1:8765/</b><br>Размер Browser Source: 1920 × 1080.</p></div>
<div class="card"><b>Управление руками</b><p><span class="key">W</span> Левая рука — спрайт №5</p><p><span class="key">Пробел</span> Левая рука — спрайт №4</p><p>Отпускание клавиш — обычное положение</p><p>Движение мыши — плавное следование правой руки с поворотом и небольшим вытяжением от плеча</p><p>ПКМ — положение клика правой руки</p></div>
<div class="card"><div class="row"><b>Чувствительность правой руки</b><span id="value">100%</span></div><input id="sensitivity" type="range" min="25" max="175" value="100"><p class="muted">Меняет амплитуду поворота. Точка крепления у плеча остаётся неподвижной. Движение сглажено по принципу V2/Bongo Cat.</p></div>
<div class="card"><div class="row"><b>Отображение модели</b><button id="toggle">Скрыть модель</button></div><p class="muted">Переключатель скрывает или показывает спрайты в OBS.</p></div>
<script>
const statusEl=document.getElementById('status'),slider=document.getElementById('sensitivity'),value=document.getElementById('value'),toggle=document.getElementById('toggle');
let state={visible:true,sensitivity:1},ws;
function send(obj){if(ws&&ws.readyState===1)ws.send(JSON.stringify(obj));}
function paint(){value.textContent=Math.round(state.sensitivity*100)+'%';toggle.textContent=state.visible?'Скрыть модель':'Показать модель';}
function connect(){ws=new WebSocket('ws://127.0.0.1:8765/ws');ws.onopen=()=>statusEl.textContent='Подключено';ws.onclose=()=>{statusEl.textContent='Нет соединения';setTimeout(connect,1200)};ws.onerror=()=>statusEl.textContent='Ошибка соединения';ws.onmessage=e=>{try{state=JSON.parse(e.data);slider.value=Math.round(state.sensitivity*100);paint()}catch(_){}};}
slider.addEventListener('input',()=>{state.sensitivity=Number(slider.value)/100;paint();send({sensitivity:state.sensitivity})});
toggle.addEventListener('click',()=>{state.visible=!state.visible;paint();send({visible:state.visible})});connect();
</script></main></body></html>'''


async def index(_request):
    return web.Response(text=OVERLAY_HTML, content_type="text/html")


async def control(_request):
    return web.Response(text=CONTROL_HTML, content_type="text/html")


async def asset(request):
    name = request.match_info["name"]
    allowed = {n + ".webp" for n in (
        "desk", "left_rest", "left_press_a", "left_press_b", "right_idle", "right_click"
    )}
    if name not in allowed:
        raise web.HTTPNotFound()
    path = ASSETS / name
    if not path.exists():
        raise web.HTTPNotFound()
    return web.FileResponse(path)


async def websocket(request):
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    clients.add(ws)
    await ws.send_str(json.dumps(state))
    async for msg in ws:
        if msg.type == web.WSMsgType.TEXT:
            try:
                command = json.loads(msg.data)
                if "visible" in command:
                    state["visible"] = bool(command["visible"])
                if "sensitivity" in command:
                    state["sensitivity"] = max(0.25, min(1.75, float(command["sensitivity"])))
                await broadcast()
            except (ValueError, TypeError, json.JSONDecodeError):
                pass
        elif msg.type in (web.WSMsgType.ERROR, web.WSMsgType.CLOSE):
            break
    clients.discard(ws)
    return ws


async def run():
    global loop
    loop = asyncio.get_running_loop()
    app = web.Application()
    app.router.add_get("/", index)
    app.router.add_get("/control", control)
    app.router.add_get("/ws", websocket)
    app.router.add_get("/assets/{name}", asset)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, HOST, PORT).start()

    print(f"HandVTuber V4 overlay: http://{HOST}:{PORT}/")
    print(f"Окно управления: http://{HOST}:{PORT}/control")
    print("OBS Browser Source: 1920x1080. W=спрайт 5, Space=спрайт 4, ПКМ=клик.")
    threading.Timer(1.0, lambda: webbrowser.open_new(f"http://{HOST}:{PORT}/control")).start()

    ml = mouse.Listener(on_move=mouse_move, on_click=mouse_click)
    kl = keyboard.Listener(on_press=key_press, on_release=key_release)
    ml.start()
    kl.start()
    try:
        while True:
            await asyncio.sleep(3600)
    finally:
        ml.stop()
        kl.stop()
        await runner.cleanup()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        print("Остановлено.")
