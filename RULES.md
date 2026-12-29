# Rules for every beater

Keep it light. If a file, setting or dependency isn't needed to beat the game or watch it, leave it out.

## Files

One folder per game, named after it in lower case, like `rally-x`. It holds these files and nothing else:

| File | What it does |
| --- | --- |
| `README.md` | What you need, how to run it, how it works. One page |
| `connect.py` | Runs the player's own emulator, presses buttons, and says where things are in memory |
| `planner.py` | The algorithm. Writes `routes.jsonl` |
| `viewer.py` | Plays the routes live in the browser |
| `routes.jsonl` | The button presses that win, one line per round |

- Leave out a file the game doesn't need. A beater that reacts live has no routes.
- No logs, saves, screenshots, test scripts or generated files. Temporary files go in the system's temp folder.
- Copy what you need from another beater. Only share code between folders once three games use the same thing.
- Python, with `numpy` and `Pillow`. Ask before adding anything else.

## Never include

- Games, emulators, or links to download games. The player gives the paths with `--core` and `--rom`.
- Paths, names or emails from your own computer.

## Playing fair

- The run people watch only gets button presses. Read the game's memory if needed, but never change it.
- It must be one unbroken run from power-on: no rewinding, cheats or edited games.
- Looking ahead in copies of the game is fine. Say so in the README.

## Before publishing

- `python planner.py --check` replays every saved round, and stops if one loses a life or ends differently.
- Check that a win is a real win. In Rally-X, a crash in a bonus stage also clears the flags.
- Watch it in `viewer.py`, started from the game's own folder.
- Say what "beaten" means if the game has no ending, and what was not tested.
- Add the game to the table in the main `README.md`.
