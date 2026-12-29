"""Works out how to clear each round, and saves the button presses in routes/. See README.md."""
import argparse
import multiprocessing as mp
import os
import random
import threading
import time
import zlib

import numpy as np

from connect import (DOWN, LEFT, RIGHT, SMOKE, UP, HERE, Emulator, add_paths, boot, cars, cell, fingerprint, flags, lives, on_screen,
                     position, read_route, ready, rocks, route_path, use_paths,
                     write_route)

WAYS = {"U": (0, -1, UP), "D": (0, 1, DOWN), "L": (-1, 0, LEFT), "R": (1, 0, RIGHT)}
BACK = dict(U="D", D="U", L="R", R="L")
FAR = 9999
# Each try is wider and slower than the last: how many routes to keep, a seed to shuffle ties, and whether to avoid parked cars.
TRIES = ((40, 0, False), (120, 0, False), (120, 1, True), (300, 2, False), (300, 3, True), (600, 4, False))


def beside(p, way): return p[0] + WAYS[way][0], p[1] + WAYS[way][1]
def ways_from(road, p): return [way for way in WAYS if beside(p, way) in road]


# ---- Workers: each has its own copy of the game ----
game = None


def start_worker():
    def leave_with_parent():
        while mp.parent_process().is_alive():
            time.sleep(1)
        os._exit(0)
    threading.Thread(target=leave_with_parent, daemon=True).start()
    global game
    game = Emulator()
    for _ in range(5):
        game.run()


def drive(job):
    """Drives one square `way`, already holding `turn` for the next. None if it crashes or gets nowhere."""
    packed, way, turn, smoke = job
    state = zlib.decompress(packed)
    game.load(state)
    from_cell, from_lives, last, moved, presses = cell(state), lives(state), position(state), 0, []
    while len(presses) < 1500:
        # A turn is only taken if it's held before the junction, so change over early.
        keys = [WAYS[way if len(presses) < 4 else turn][2]]
        if smoke and len(presses) < 3:
            keys.append(SMOKE)
        game.run(keys)
        presses.append(sum(1 << k for k in keys))
        state = game.save()
        # A crash in a challenging stage also clears the flags, so check for one before calling it a win.
        if lives(state) < from_lives or not on_screen(state):
            return None
        if not flags(state) or cell(state) != from_cell:
            return zlib.compress(state, 1), bytes(presses), cell(state), flags(state), cars(state)
        # The Lucky flag freezes the game for several seconds. Only count frames where the car moves.
        moved += position(state) != last
        last = position(state)
        if moved > 40:
            return None
    return None


def look_around(packed):
    """The squares reached by driving each way from here."""
    start, found = zlib.decompress(packed), []
    for way in WAYS:
        game.load(start)
        last, moved = position(start), 0
        for _ in range(1500):
            game.run([WAYS[way][2]])
            state = game.save()
            if not on_screen(state):
                break
            if cell(state) != cell(start):
                found.append((cell(state), way, zlib.compress(state, 1)))
                break
            moved += position(state) != last
            last = position(state)
            if moved > 24:
                break
    return found


# ---- Planning ----
def map_maze(pool, state):
    """Every square of road, found by driving down all of it."""
    road, seen, edge = {cell(state)} | rocks(state), set(), [zlib.compress(state, 1)]
    while edge:
        reached = pool.map(look_around, edge, chunksize=2)
        edge = []
        for where, way, packed in (item for found in reached for item in found):
            road.add(where)
            if (where, way) not in seen:
                seen.add((where, way))
                edge.append(packed)
    return road


def distances(road, start):
    steps, queue = {start: 0}, [start]
    for p in queue:
        for way in ways_from(road, p):
            q = beside(p, way)
            if q not in steps:
                steps[q] = steps[p] + 1
                queue.append(q)
    return steps


def tour(road, targets):
    """A function giving the shortest drive from a square through a set of flags, ignoring the red cars."""
    n, steps = len(targets), [distances(road, f) for f in targets]
    between = np.array([[steps[j].get(targets[i], FAR) for j in range(n)] for i in range(n)])
    best = np.full((1 << n, n), FAR, np.int32)  # best[left, i]: standing on flag i, with the flags in `left` to get
    best[0] = 0
    for left in range(1, 1 << n):
        best[left] = np.min([between[:, j] + best[left ^ 1 << j, j] for j in range(n) if left >> j & 1], 0)
    number = {f: i for i, f in enumerate(targets)}

    def length(p, remaining):
        left = sum(1 << number[f] for f in remaining)
        return min(steps[number[f]].get(p, FAR) + int(best[left ^ 1 << number[f], number[f]]) for f in remaining)
    return length


def solve(pool, state, road, width, seed):
    """Beam search: drive every promising route one square at a time in the real game, and keep the best `width`."""
    road = road | set(flags(state)) | {cell(state)}
    length, shuffle = tour(road, flags(state)), random.Random(seed)
    # A route so far: packed state, way it's committed to, square, flags left, red cars, presses, and the route it came from
    beam = [(zlib.compress(state, 1), way, cell(state), flags(state), cars(state), b"", None) for way in ways_from(road, cell(state))]
    for _ in range(380):
        jobs, parents = [], []
        for route in beam:
            packed, way, p, left, reds, _, _ = route
            ahead = beside(p, way)
            turns = [t for t in ways_from(road, ahead) if t != BACK[way]]
            if not turns or ahead in left:
                turns.append(BACK[way])  # only turn round at a dead end or after a flag
            chased = any(0 < abs(x - p[0]) + abs(y - p[1]) <= 3 for x, y in reds)
            for turn in turns:
                for smoke in (False, True) if chased else (False,):
                    jobs.append((packed, way, turn, smoke))
                    parents.append((route, turn, smoke))
        options = []
        for (parent, turn, smoke), result in zip(parents, pool.map(drive, jobs, chunksize=max(1, len(jobs) // 40))):
            if result is None:
                continue
            packed, presses, p, left, reds = result
            if not left:
                parts, route = [presses], parent
                while route:
                    parts.append(route[5])
                    route = route[6]
                return b"".join(reversed(parts)), zlib.decompress(packed)
            open_ways = ways_from(road, p)
            if not open_ways:
                continue
            if turn not in open_ways:  # it missed the turn
                turn = min(open_ways, key=lambda way: length(beside(p, way), left))
            ahead = beside(p, turn)
            danger = sum(max(0, 4 - abs(x - ahead[0]) - abs(y - ahead[1])) for x, y in reds) * 1.2
            score = length(ahead, left) + danger + 2 * smoke + (2 * seed * shuffle.random() if seed else 0)
            options.append((score, len(options), (packed, turn, p, left, reds, presses, parent)))
        options.sort(key=lambda option: option[:2])
        beam, copies = [], {}
        for _, _, route in options:  # keep at most two in the same place, so the routes stay different
            place = route[2], route[1]
            copies[place] = copies.get(place, 0) + 1
            if copies[place] <= 2:
                beam.append(route)
            if len(beam) == width:
                break
        if not beam:
            return None
    return None


def next_round(emulator, state):
    """Waits, with nothing pressed, for the next round to start."""
    emulator.load(state)
    counted = False
    for frames in range(1, 3001):
        emulator.run()
        state = emulator.save()
        if len(flags(state)) == 10:
            counted |= not ready(state)
            if counted and ready(state) and on_screen(state):
                return bytes(frames), state
    return None


def replay(emulator, folder, number, state):
    """Plays a saved round from `state`. Gives the state after it, or stops if it isn't a clean clear."""
    route = read_route(folder, number)
    if fingerprint(state) != route["start"]:
        raise SystemExit(f"Round {number}: the game is not in the state this route starts from. Is it a different FBNeo or ROM?")
    cars_left, won = lives(state), None
    for keys in route["frames"]:
        emulator.run(keys)
        state = emulator.save()
        if lives(state) < cars_left:
            raise SystemExit(f"Round {number}: lost a car")
        cars_left = lives(state)
        if won is None and not flags(state):
            won = on_screen(state)
    if not won or fingerprint(state) != route["end"]:
        raise SystemExit(f"Round {number}: did not finish as planned")
    return state


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--rounds", type=int, default=31, help="plan up to this round (default 31)")
    options.add_argument("--routes", default=str(HERE / "routes"), help="folder for the routes. An empty one starts again from round 1")
    options.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 4) - 4), help="copies of the game to test routes in")
    options.add_argument("--check", action="store_true", help="only replay the saved rounds, to prove they still work")
    add_paths(options)
    args = options.parse_args()
    use_paths(options, args)

    emulator = Emulator()
    state, number = boot(emulator), 1
    while route_path(args.routes, number).exists() and (args.check or number <= args.rounds):
        state = replay(emulator, args.routes, number, state)
        number += 1
    if number > 1:
        print(f"{number - 1} saved rounds replayed: all cleared without losing a car", flush=True)
    if args.check or number > args.rounds:
        return

    mazes = {}
    with mp.Pool(args.workers, start_worker) as pool:
        while number <= args.rounds:
            began = time.time()
            look = fingerprint(bytes(b & 0x3F for b in state[5140:6140]))  # what the start of this maze looks like
            if look not in mazes:
                print("Mapping a new maze", flush=True)
                mazes[look] = map_maze(pool, state)
            for width, seed, avoid_parked in TRIES:
                blocked = rocks(state) | (set(cars(state)) if avoid_parked else set())
                solution = solve(pool, state, mazes[look] - blocked, width, seed)
                if solution:
                    break
            else:
                raise SystemExit(f"Round {number}: no route found")
            after = next_round(emulator, solution[1])
            if not after:
                raise SystemExit(f"Round {number}: cleared, but the next round never started")
            write_route(args.routes, number, state, solution[0] + after[0], after[1])
            state = after[1]
            print(f"Round {number} cleared in {len(solution[0]) / 60.6:.0f}s of play, planned in {time.time() - began:.0f}s. Cars: {lives(state)}", flush=True)
            number += 1


if __name__ == "__main__":
    main()
