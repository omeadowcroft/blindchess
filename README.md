# blindchess

A terminal trainer for playing chess.com without looking at the board. You type your moves, it clicks them for you, and it tells you what your opponent played.

The idea is to practice visualisation. If you have to picture the board in your head rather than staring at it, you get better at calculating.

## how it works

It connects to a running Chrome/Brave browser through the Chrome DevTools Protocol, reads the move list from the chess.com page, and uses Playwright to click the pieces on your behalf. You never touch the board with your mouse.

## setup

You need Python 3 and pip.

```
pip install playwright chess
playwright install chromium
```

That's it for dependencies.

## running it

The non-obvious part: you have to launch your browser with a debug port open. Chess.com needs to already be open in that browser window with a game going.

**Brave:**
```
brave --remote-debugging-port=9222
```

**Chrome:**
```
google-chrome --remote-debugging-port=9222
```

Then go to chess.com, start a game, and run:

```
python blindchess.py
```

It'll find the chess.com tab automatically and show you the current position as a move list.

## playing

At the `>` prompt, type your move and press enter. You can use standard chess notation or UCI:

```
> e4
> Nf3
> O-O
> e2e4
```

Other commands:

| command | what it does |
|---------|-------------|
| `board` | prints the board so you can check your visualisation |
| `moves` | shows the full move history |
| `debug` | dumps raw DOM data, useful if moves aren't being read |
| `quit`  | exits |

The script polls the page every 1.5 seconds and prints your opponent's move as soon as it appears.

## notes

- Only works with Chromium-based browsers (Chrome, Brave). Firefox and Safari don't support CDP.
- The shebang at the top of the script is hardcoded to a local venv path. On Windows or a different machine just run it with `python blindchess.py` directly.
- If it can't find your game, make sure the tab URL contains `chess.com/game/live`, `chess.com/game/computer`, or `chess.com/play/`.
