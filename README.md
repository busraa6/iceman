# Iceman

A 2D maze game written in Python with Tkinter. Iceman has to collect the three ingredients of an ice cream in each level and reach the golden door before the time runs out, while two enemies patrol the maze.

![Gameplay](docs/screenshots/gameplay.gif)

**Tech:** Python, Tkinter, Pillow, PyInstaller

## Features

- Three maze levels with their own layouts, items and enemy routes (time limits of 50, 60 and 60 seconds)
- Two patrolling enemies per level, one moving vertically and one horizontally; touching an enemy ends the level
- Scoring: 20 points per collected ingredient plus a time bonus of up to 40 points; one star per ingredient
- Player login and a persistent leaderboard that keeps the best score of each player
- Background music and sound effects, which can be turned on and off
- Standalone Windows executable built with PyInstaller

## Screenshots

| Start menu | Level 1 |
|---|---|
| ![Start menu](docs/screenshots/01_menu.png) | ![Level 1](docs/screenshots/02_level1.png) |

| Level 2 | Level 3 |
|---|---|
| ![Level 2](docs/screenshots/03_level2.png) | ![Level 3](docs/screenshots/04_level3.png) |

| Level completed | Game over |
|---|---|
| ![Level completed](docs/screenshots/05_level_complete.png) | ![Game over](docs/screenshots/06_game_over.png) |

| Leaderboard | Final screen |
|---|---|
| ![Leaderboard](docs/screenshots/07_leaderboard.png) | ![Final screen](docs/screenshots/08_final_screen.png) |

## How to play

1. Click **PLAY** and enter a username.
2. Move Iceman with the arrow keys.
3. Collect the three ingredients (strawberries, bananas, cocoa) and reach the golden door at the right side of the maze.
4. Avoid the enemies and finish before the timer reaches zero. The faster you finish, the higher the time bonus.

## Running the game

### Windows executable

Download `Iceman.exe` from the [Releases](../../releases) page and run it. No Python installation is needed.

### From source

Requires Python 3.8 or newer (tested with Python 3.14 on Windows 11).

```bash
git clone https://github.com/busraa6/iceman.git
cd iceman
python -m venv .venv
.venv\Scripts\activate        # on macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python iceman.py
```

Sound uses the `winsound` module, which exists only on Windows. On other platforms the game runs without sound.

### Building the executable

```bash
pip install pyinstaller
pyinstaller iceman.spec
```

The executable is written to `dist/Iceman.exe`. All images and sounds are bundled into it.

## Implementation notes

- **Game loop.** The game runs on Tkinter's event loop: player movement is updated every 13 ms, the enemies every 3 ms and the timer every second, all through `after()` callbacks.
- **Restarting.** Every level start increases a session counter, and scheduled callbacks check it before running. Callbacks that belong to a restarted level stop, so restarting does not speed up the enemies.
- **Input.** Arrow keys are tracked with `<KeyPress>` and `<KeyRelease>` bindings, so several keys can be held at the same time (diagonal movement).
- **Collisions.** Items and enemies use a Euclidean distance threshold to Iceman's position. Maze walls are defined per level as the coordinates where movement in each direction is blocked.
- **Level data.** Time limits, item and enemy positions, enemy routes and time bonus thresholds are kept in a single `LEVELS` table.
- **Leaderboard.** Scores are stored in `%APPDATA%\Iceman\leaderboard.txt` (or `~/Iceman` on other systems), so they persist when the game is run as an executable.

## Project structure

```
iceman/
├── iceman.py              # game code
├── assets/
│   ├── images/            # backgrounds, characters, items, UI images
│   ├── sounds/            # music and sound effects (.wav)
│   └── iceman.ico         # window and executable icon
├── docs/screenshots/      # images used in this README
├── iceman.spec            # PyInstaller build configuration
└── requirements.txt
```

## Author

Büşra Şahin: game design, level design, artwork and code.
First version written in May 2023; cleaned up and documented in December 2026.

Music and sound effects are third-party files taken from free online sources.

## License

The source code and the artwork are released under the [MIT License](LICENSE). The music and sound effects in `assets/sounds/` are third-party files; they are included only for this non-commercial project and are not covered by the license.
