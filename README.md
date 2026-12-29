# Arcade Beater

Algorithms that beat classic arcade games, such as Pac-Man and Rally-X.

| Game | Folder | Game file you need | Status |
| --- | --- | --- | --- |
| New Rally-X | `rally-x` | `nrallyx.zip` | Working |
| Pac-Man and others | | | Not made yet |

**No games or emulators are included.** You have to install an emulator separately and use your own copy of the game,
or use the real game. The scripts connect to an emulator. Playing on a real machine would need extra hardware to
press its buttons, which isn't included either.

## How to run one

Tested on Windows only.

1. Install [Python](https://www.python.org/), then run `pip install numpy pillow`.
2. Install [RetroArch](https://www.retroarch.com/). In it, open Online Updater, then Core Downloader, and download the
   arcade core called FinalBurn Neo.
3. Download this repo and open a terminal in the game's folder, such as `rally-x`.
4. Start it with the paths to your own core and game:

       python viewer.py --core C:\RetroArch-Win64\cores\fbneo_libretro.dll --rom C:\path\to\nrallyx.zip

The game opens in your browser and plays itself. Press Ctrl+C in the terminal to stop it.

## Work out the moves yourself

`routes.jsonl` holds moves the algorithm already found. They only fit the core and game versions they were made with.
If the viewer says a round starts differently, or you want to see the algorithm work, make your own. Add the same
`--core` and `--rom` to these:

    python planner.py --routes mine.jsonl
    python viewer.py --routes mine.jsonl

## How Rally-X is beaten

The same button presses always give the same game, red cars included. So the planner tests routes in copies of the game:

1. Drive down every road, to map the maze.
2. Read where the flags, rocks and red cars are from memory.
3. Find the shortest drive through all the flags.
4. Try each turn, drop the routes that crash, and keep the best 40 at every step (a beam search).

The viewer then plays the winning presses in one unbroken game. The game's code and memory are never changed.

All 254 rounds are cleared without losing a car. That is as far as the game goes: round 255 loads as garbage, and the
game crashes back to its title screen with 99 credits. This was seen in FBNeo, not checked on a real machine.

To add a game, follow [RULES.md](RULES.md).
