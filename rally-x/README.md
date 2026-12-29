# New Rally-X beater

Clears round after round of New Rally-X without losing a car. `planner.py` works out the button presses, and
`viewer.py` plays them in your copy of the game while you watch in the browser.

The moves were not written by hand: the algorithm in `planner.py` found them. The viewer plays them back, so it does not
decide anything live.

## You need

**The emulator and game are not included.** Install the emulator separately and use your own copy of the game.

- [RetroArch](https://www.retroarch.com/) with its FBNeo core
- Your own `nrallyx.zip` that works with that core
- Python with `numpy` and `Pillow`: `pip install numpy pillow`

To use a real machine instead, you would need your own hardware to press its buttons in time with the routes. That has
not been tried.

Tested on Windows only.

## Watch it

From this folder, with the paths to your own core and game:

    python viewer.py --core C:\RetroArch-Win64\cores\fbneo_libretro.dll --rom C:\path\to\nrallyx.zip

It opens in your browser, with buttons for speed and Restart. There is no sound. Ctrl+C stops it.

To avoid typing the paths each time, set `RALLYX_CORE` and `RALLYX_ROM` to them.

The rounds in `routes.jsonl` are already planned. They only fit the FBNeo version and game file they were made with. If
the viewer says a round starts differently, plan your own.

## Plan your own

These need the same `--core` and `--rom`:

    python planner.py --routes mine.jsonl       plan rounds 1 to 31 in a new file
    python viewer.py --routes mine.jsonl        watch them
    python planner.py --rounds 300              add more rounds to routes.jsonl
    python planner.py --check                   replay every saved round, to prove it works

A round takes 10 seconds to a minute to plan, depending on the PC.

## How it works

The same button presses always give the same game, red cars included. So a route that works in a copy of the game also
works in the real run.

1. Drive copies of the game down every road, to map the maze.
2. Read where the flags, rocks and red cars are from memory.
3. Find the shortest drive through all the flags.
4. Try each turn in copies of the game, drop the routes that crash, and keep the best 40 at every step (a beam search).

The run you watch only gets button presses. The game's code and memory are never changed.

New Rally-X has no known ending. From round 16 the mazes, rocks and number of red cars repeat every 16 rounds, so
clearing round 31 beats every combination seen.
