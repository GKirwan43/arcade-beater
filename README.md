# Arcade Beater

Algorithms that beat classic arcade games, such as Pac-Man and Rally-X.

| Game | Status |
| --- | --- |
| [New Rally-X](rally-x/) | Working |
| Pac-Man and others | Not made yet |

**No games or emulators are included.** You have to install an emulator separately and use your own copy of the game,
or use the real game. The scripts connect to an emulator. Playing on a real machine would need extra hardware to
press its buttons, which isn't included either.

## How to run one

1. Install [Python](https://www.python.org/), then run `pip install numpy pillow`.
2. Install [RetroArch](https://www.retroarch.com/). In it, open Online Updater, then Core Downloader, and download the
   arcade core called FinalBurn Neo.
3. Download this repo and open a terminal in the game's folder, such as `rally-x`.
4. Start it with the paths to your own core and game:

       python viewer.py --core C:\RetroArch-Win64\cores\fbneo_libretro.dll --rom C:\path\to\nrallyx.zip

The game opens in your browser and plays itself. Press Ctrl+C in the terminal to stop it.

Each game's README says which game file it needs. To add a game, follow [RULES.md](RULES.md).
