"""Plays the saved routes in a fresh game, live in the browser. See README.md."""
import argparse
import io
import json
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image

from connect import FPS, HERE, Emulator, add_paths, boot, fingerprint, flags, frames, lives, read_routes, use_paths

SPEEDS = (1, 2, 4, 8, 16)
status = dict(speed=1, round=1, flags=10, cars=0, crashes=0, state="Starting")
picture, changed, restart = [b"", 0], threading.Condition(), threading.Event()

PAGE = """<!doctype html><meta charset=utf-8><title>New Rally-X</title><style>
body{margin:0;background:#101014;color:#eee;font:16px system-ui;display:flex;flex-direction:column;align-items:center;gap:12px;padding:12px;box-sizing:border-box;height:100vh}
img{image-rendering:pixelated;flex:1;min-height:0;max-width:100%;aspect-ratio:9/7;object-fit:contain}
button{font:inherit;padding:6px 14px;margin:2px;border:0;border-radius:6px;background:#333;color:#eee;cursor:pointer}button.on{background:#c11}
</style><img src=/video alt="New Rally-X"><div id=text></div><div><span id=speeds></span><button onclick="send('/restart')">Restart</button></div><script>
const send=path=>fetch(path,{method:'POST'}),all=SPEEDS;
speeds.innerHTML=all.map(x=>`<button onclick="send('/speed/${x}')">${x}x</button>`).join('');
setInterval(async()=>{const s=await(await fetch('/status')).json();
text.textContent=`Round ${s.round} | ${s.flags} flags left | ${s.crashes} crashes | ${s.state}`;
[...speeds.children].forEach((b,i)=>b.className=all[i]==s.speed?'on':'')},400)</script>""".replace("SPEEDS", json.dumps(SPEEDS))


class Page(BaseHTTPRequestHandler):
    def log_message(self, *_): pass

    def answer(self, kind, body):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path == "/restart":
            restart.set()
        elif self.path.startswith("/speed/") and self.path[7:] in map(str, SPEEDS):
            status["speed"] = int(self.path[7:])
        self.answer("text/plain", b"ok")

    def do_GET(self):
        if self.path == "/status":
            return self.answer("application/json", json.dumps(status).encode())
        if self.path != "/video":
            return self.answer("text/html", PAGE.encode())
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.end_headers()
        shown = 0
        try:
            while True:
                with changed:
                    changed.wait_for(lambda: picture[1] != shown, 5)
                    data, shown = picture
                self.wfile.write(b"--frame\r\nContent-Type: image/png\r\nContent-Length: %d\r\n\r\n" % len(data) + data + b"\r\n")
        except OSError:
            pass  # the page was closed


class Restart(Exception):
    pass


class Player:
    def __init__(self, routes):
        self.emulator, self.routes, self.count, self.due = Emulator(), routes, 0, time.perf_counter()
        self.emulator.draw = True
        self.power_on = self.emulator.save()

    def after_frame(self):
        """Shows the frame, and waits so the game runs at the chosen speed. Faster speeds skip pictures, never game frames."""
        if restart.is_set():
            raise Restart
        self.count += 1
        if self.count % status["speed"]:
            return
        data = io.BytesIO()
        Image.fromarray(self.emulator.frame).save(data, "PNG", compress_level=1)
        with changed:
            picture[0], picture[1] = data.getvalue(), picture[1] + 1
            changed.notify_all()
        self.due = max(self.due + 1 / FPS, time.perf_counter() - 0.25)
        time.sleep(max(0, self.due - time.perf_counter()))

    def wait(self):
        time.sleep(0.2)
        if restart.is_set():
            raise Restart

    def play(self):
        status.update(round=1, flags=10, crashes=0, state="Starting")
        self.emulator.load(self.power_on)
        routes = read_routes(self.routes)
        state, number = boot(self.emulator, self.after_frame), 1
        while True:
            status.update(round=number, flags=len(flags(state)), cars=lives(state))
            while len(routes) < number:
                status["state"] = f"All {number - 1} planned rounds cleared. Run planner.py for more"
                self.wait()
                routes = read_routes(self.routes)
            route = routes[number - 1]
            if fingerprint(state) != route["start"]:
                return f"Round {number} starts differently here. Is it a different FBNeo or ROM?"
            status["state"] = "Playing"
            for keys in frames(route):
                self.emulator.run(keys)
                state = self.emulator.save()
                status["crashes"] += lives(state) < status["cars"]
                status.update(flags=len(flags(state)), cars=lives(state))
                self.after_frame()
            if fingerprint(state) != route["end"]:
                return f"Round {number} did not go as planned"
            number += 1


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--routes", default=str(HERE / "routes.jsonl"), help="file of routes to play")
    options.add_argument("--port", type=int, default=8770)
    options.add_argument("--speed", type=int, choices=SPEEDS, default=1)
    options.add_argument("--no-open", action="store_true", help="don't open the browser")
    add_paths(options)
    args = options.parse_args()
    use_paths(options, args)
    status["speed"] = args.speed
    player = Player(args.routes)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Page)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{args.port}/"
    print(f"Playing at {address}  Press Ctrl+C to stop.", flush=True)
    if not args.no_open:
        webbrowser.open(address)
    while True:
        try:
            status["state"] = player.play()  # only comes back if something went wrong
            print(status["state"], flush=True)
            while True:
                player.wait()
        except Restart:
            restart.clear()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
