"""Connects to New Rally-X in an emulator core you already have: presses its buttons and reads its memory.

No emulator or game is included. You give the paths to your own with --core and --rom."""
import ctypes as C
import hashlib
import json
import os
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
FPS = 60.6

# libretro's button numbers
SMOKE, SELECT, START, UP, DOWN, LEFT, RIGHT = 0, 2, 3, 4, 5, 6, 7

ENVIRONMENT = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
AUDIO = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
AUDIO_BATCH = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
POLL = C.CFUNCTYPE(None)
INPUT = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)


def add_paths(options):
    """The two settings that say where the player's own emulator and game are."""
    options.add_argument("--core", default=os.environ.get("RALLYX_CORE"), help="your FBNeo libretro core, or set RALLYX_CORE")
    options.add_argument("--rom", default=os.environ.get("RALLYX_ROM"), help="your nrallyx.zip, or set RALLYX_ROM")


def use_paths(options, args):
    if not args.core or not args.rom:
        options.error("no emulator or game is included: give the paths to your own with --core and --rom")
    # Through the environment, so the planner's other processes get them too.
    os.environ["RALLYX_CORE"], os.environ["RALLYX_ROM"] = (os.path.abspath(path) for path in (args.core, args.rom))


class GameInfo(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p), ("size", C.c_size_t), ("meta", C.c_char_p)]


class Emulator:
    """One copy of the game. Only one fits in a process, because the core keeps its state in globals."""

    def __init__(self):
        core, rom = os.environ["RALLYX_CORE"], os.environ["RALLYX_ROM"]
        for path, what in ((core, "FBNeo core"), (rom, "New Rally-X game file")):
            if not os.path.exists(path):
                raise SystemExit(f"Can't find the {what}: {path}")
        work = HERE / "work"
        for folder in ("system", "save"):
            (work / folder).mkdir(parents=True, exist_ok=True)
        system, save = (C.c_char_p(str(work / folder).encode()) for folder in ("system", "save"))
        self.keys, self.frame, self.draw = set(), None, False

        def environment(command, data):
            command &= 0xFFFF
            if command in (9, 31):  # the system and save folders
                C.cast(data, C.POINTER(C.c_char_p))[0] = (system if command == 9 else save).value
                return True
            if command == 10:  # pixel format: 1 is 32-bit, 2 is 16-bit
                self.format = C.cast(data, C.POINTER(C.c_int))[0]
                return True
            return False

        def video(data, width, height, pitch):
            if not data or not self.draw:
                return
            raw = np.frombuffer(C.string_at(data, pitch * height), np.uint8).reshape(height, pitch)
            if self.format == 1:
                self.frame = raw[:, : width * 4].reshape(height, width, 4)[:, :, 2::-1].copy()
            else:
                v = raw[:, : width * 2].copy().view(np.uint16)
                self.frame = np.stack([(v >> 11) << 3, ((v >> 5) & 63) << 2, (v & 31) << 3], 2).astype(np.uint8)

        def pressed(port, device, _index, button):
            if port or device & 255 != 1:
                return 0
            return sum(1 << k for k in self.keys) if button == 256 else int(button in self.keys)

        self.format = 0
        if hasattr(os, "add_dll_directory"):  # Windows: RetroArch keeps the files a core needs in the folder above it
            os.add_dll_directory(str(Path(core).parent.parent))
        lib = self.lib = C.CDLL(core)
        # Kept on self, so Python doesn't free them while the core still calls them.
        self.callbacks = dict(
            environment=ENVIRONMENT(environment), video_refresh=VIDEO(video), audio_sample=AUDIO(lambda a, b: None),
            audio_sample_batch=AUDIO_BATCH(lambda data, frames: frames), input_poll=POLL(lambda: None), input_state=INPUT(pressed),
        )
        for name, callback in self.callbacks.items():
            getattr(lib, f"retro_set_{name}")(callback)
        lib.retro_load_game.restype = C.c_bool
        lib.retro_serialize_size.restype = C.c_size_t
        for function in (lib.retro_serialize, lib.retro_unserialize):
            function.argtypes, function.restype = [C.c_void_p, C.c_size_t], C.c_bool
        lib.retro_init()
        if not lib.retro_load_game(C.byref(GameInfo(rom.encode(), None, 0, None))):
            raise SystemExit(f"FBNeo could not load {rom}")

    def run(self, keys=()):
        """Plays one frame with these buttons held."""
        self.keys = set(keys)
        self.lib.retro_run()

    def save(self):
        size = self.lib.retro_serialize_size()
        state = C.create_string_buffer(size)
        if not self.lib.retro_serialize(state, size):
            raise RuntimeError("The core would not save its state")
        return state.raw

    def load(self, state):
        if not self.lib.retro_unserialize(C.create_string_buffer(state, len(state)), len(state)):
            raise RuntimeError("The core would not load that state")


# What the bytes of a saved state mean. Found by experiment with one FBNeo build: another build may move them.
def cell(s): return s[2164], s[2166]                    # the player's square in the maze
def position(s): return s[2160:2164]                    # its exact position, which stops while the game is frozen
def on_screen(s): return s[2072] != 0xEC                # false after a crash, and between rounds
def ready(s): return s[2703] == 1                       # the round has started
def lives(s): return s[2067]
def _squares(s, start, count): return [(s[i], s[i + 1]) for i in range(start, start + 2 * count, 2) if s[i] != 255]
def flags(s): return tuple(_squares(s, 2540, 10))
def rocks(s): return set(_squares(s, 2604, 12))
def cars(s): return [(s[i], s[i + 2]) for i in range(2196, 2452, 32) if s[i + 2] < 60]  # those waiting to appear are at 100


def boot_presses():
    """Power on, insert a coin, press Start."""
    yield from [()] * 1200
    yield from [(SELECT,)] * 8
    yield from [()] * 60
    yield from [(START,)] * 8


def boot(emulator, after_frame=lambda: None):
    for keys in boot_presses():
        emulator.run(keys)
        after_frame()
    for _ in range(600):
        emulator.run()
        after_frame()
        state = emulator.save()
        if ready(state):
            return state
    raise SystemExit("The game did not start")


# Routes: one JSON file for each round, holding its button presses and a fingerprint of the game before and after.
def fingerprint(state): return hashlib.sha1(state).hexdigest()
def route_path(folder, number): return Path(folder) / f"{number:03d}.json"


def pack(presses):
    """[button mask, frames] pairs from one mask per frame."""
    runs = []
    for mask in presses:
        if runs and runs[-1][0] == mask:
            runs[-1][1] += 1
        else:
            runs.append([mask, 1])
    return runs


def write_route(folder, number, start, presses, end):
    path = route_path(folder, number)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(dict(round=number, start=fingerprint(start), end=fingerprint(end), lives=lives(end), presses=pack(presses))))
    os.replace(temporary, path)


def read_route(folder, number):
    route = json.loads(route_path(folder, number).read_text())
    route["frames"] = [[k for k in range(16) if mask >> k & 1] for mask, count in route["presses"] for _ in range(count)]
    return route
