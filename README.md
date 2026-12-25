# Chess Ngu Lon — Stockfish Click Assistant

Windows desktop app that observes a chessboard on a selected monitor, recognizes the position, asks Stockfish for **one best move**, then performs that move using **two separate mouse clicks**:

1. Move to the saved center of the source square and click.
2. Wait briefly.
3. Move to the saved center of the destination square and click.

It does **not** drag the mouse. All 64 square centers are calibrated by the user and saved locally.

## Controls

- **BẮT ĐẦU / DỪNG** in the window, or press **Tab** anywhere to toggle scanning and automatic clicking.
- Press **F8** anywhere to hide/show the control window. Hiding the window does not stop the app.
- **HIỆU CHỈNH 64 Ô** asks for each square in this order: a1, a2, …, a8, b1, …, h8. Click the center of the requested square once. Do not drag.
- The app waits until the selected side is to move. It recognizes the opponent's move before analyzing the next position.

## Install on Windows 10/11

1. Install **Python 3.12 (64-bit)** and enable the Python Launcher (py).
2. Download this repository with **Code → Download ZIP**, then extract it.
3. Double-click setup_windows.bat.
4. Double-click run_windows.bat.

Or use PowerShell in the project folder:

~~~powershell
py -3.12 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python app.py
~~~

The first run downloads the chess-image recognition model (about 170 MB) and the latest stable official Windows Stockfish build if they are not already installed. Both are cached locally; the engine executable is stored under engines/ and is not committed to GitHub.

## First-time setup

1. Open the chessboard on the monitor you intend to use.
2. Open the app and select that monitor.
3. Press **HIỆU CHỈNH 64 Ô**.
4. Follow the prompt from **a1** through **h8**. Click the center of each named square. The app saves all screen coordinates in settings.json.
5. Select your side (White or Black).
6. For a brand-new game, set the initial side to move and castling rights (normally KQkq). For a game already in progress, enter its **complete FEN** instead; a screenshot cannot reveal side-to-move, castling or en-passant history.
7. Press **BẮT ĐẦU** or **Tab**. The app scans the selected monitor and waits for your side's turn.

## Adaptive Stockfish thinking time

The app makes a short MultiPV probe to estimate how clear or ambiguous the position is, then spends more time where candidate moves are close and the position has more tactical/branching complexity. Easy or forced positions are returned quickly; very complex positions can use up to the configured cap (default **180 seconds**). The app returns one principal move only.

This is a heuristic allocation, not a promise that every human would rate a position's difficulty the same way. It does not read the chess website's clock.

## Important notes

- **Click-to-move only:** the app sends two left clicks (source, then destination) using the saved centers. It does not use mouse-down + drag.
- Calibrate while the board is at the same size, position, monitor and orientation you will use. Recalibrate after moving/resizing the board or changing displays.
- The 64 square names are algebraic chess coordinates. If the board is rotated, make sure each requested square is mapped to the correct algebraic square before clicking.
- The initial board state needs a correct side to move and castling rights. Use a full FEN when starting mid-game.
- If the recognizer is uncertain, the position becomes desynchronized, a click does not produce the expected move, or a promotion is required, the app stops rather than blindly repeating clicks. Promotions need a manual choice in the site's promotion UI.
- Test calibration and click behavior on a local/offline board first. Only use automatic assistance where it is permitted by the environment's rules.
- The app is designed for Windows because it uses global keyboard/mouse listeners.

## Project layout

~~~text
app.py
core/
  __init__.py
  engine.py
  hotkeys.py
  mouse_clicker.py
  recognition.py
  timing.py
requirements.txt
setup_windows.bat
run_windows.bat
settings.json       # created locally on first calibration; not committed
engines/            # downloaded locally; not committed
~~~

## Credits and licenses

- [Stockfish](https://github.com/official-stockfish/Stockfish) is distributed under GPL-3.0. This app downloads the official stable Windows binary at runtime instead of committing it to this repository.
- [chessimg2pos](https://pypi.org/project/chessimg2pos/) provides image-to-position recognition.
- [python-chess](https://python-chess.readthedocs.io/) handles legal moves and UCI engine communication.
- [pynput](https://pynput.readthedocs.io/) provides global input hooks and mouse control.
