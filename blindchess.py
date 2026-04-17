#!/home/oscar/code/blindChess/venv/bin/python3
"""
Blind Chess trainer for chess.com
- Reads live game moves from your Brave browser
- Lets you play moves from the terminal
- Notifies you of opponent responses

Usage:
  1. Launch Brave with debugging enabled:
       brave --remote-debugging-port=9222
  2. Navigate to a chess.com game
  3. Run this script:
       ./blindchess.py
"""

import asyncio
import sys
import chess
from playwright.async_api import async_playwright

CDP_URL = "http://localhost:9222"

CHESS_COM_PATTERNS = ("chess.com/game/live", "chess.com/game/computer", "chess.com/play/")


async def find_game_page(browser):
    for context in browser.contexts:
        for page in context.pages:
            if any(p in page.url for p in CHESS_COM_PATTERNS):
                return page
    return None


async def get_player_color(page):
    try:
        flipped = await page.evaluate("""() => {
            const board = document.querySelector('wc-chess-board, chess-board');
            if (!board) return null;
            return board.classList.contains('flipped') ||
                   board.getAttribute('flipped') !== null ||
                   board.getAttribute('board-orientation') === 'black';
        }""")
        if flipped is None:
            return chess.WHITE
        return chess.BLACK if flipped else chess.WHITE
    except Exception:
        return chess.WHITE


async def read_moves_from_page(page, debug=False):
    try:
        result = await page.evaluate("""() => {
            // Primary: span children of move-row divs inside wc-simple-move-list
            // Structure: wc-simple-move-list > div > div[n] > div[1|2] > span
            const ml = document.querySelector('wc-simple-move-list');
            if (ml) {
                const spans = Array.from(ml.querySelectorAll('div > div > div > span'));
                if (spans.length > 0) {
                    return {selector: 'wc-simple-move-list span', moves: spans.map(s => s.textContent.trim()).filter(t => t.length > 0)};
                }
            }
            // Fallback selectors
            const selectors = [
                '.main-line-ply',
                'wc-simple-move-list .node',
                '.move-list .move .node',
                '.nodes-list .node',
                '[data-ply]',
                '.move-text-component',
                'chess-move',
                '.move',
            ];
            for (const sel of selectors) {
                const nodes = Array.from(document.querySelectorAll(sel));
                if (nodes.length > 0) {
                    return {selector: sel, moves: nodes.map(n => n.textContent.trim()).filter(t => t.length > 0)};
                }
            }
            const area = document.querySelector('wc-simple-move-list, .move-list, .nodes-list, [class*="move-list"]');
            if (area) {
                return {selector: '(area fallback)', moves: [area.textContent.trim()]};
            }
            return {selector: null, moves: []};
        }""")
        if debug:
            print(f"  [debug] selector: {result['selector']}")
            print(f"  [debug] raw: {result['moves'][:10]}")
        moves = result['moves']
        return [m for m in moves if m and not m.replace('.', '').isdigit()]
    except Exception as e:
        print(f"[warn] Could not read move list: {e}")
        return []


def san_list_to_board(san_moves):
    board = chess.Board()
    for san in san_moves:
        move = try_parse_partial_san(board, san)
        if move is None:
            break
        board.push(move)
    return board


async def get_board_bounds(page):
    return await page.evaluate("""() => {
        const board = document.querySelector('wc-chess-board, chess-board, .board-layout-chessboard');
        if (!board) return null;
        const r = board.getBoundingClientRect();
        return {x: r.x, y: r.y, width: r.width, height: r.height};
    }""")


def square_to_coords(square, bounds, player_color):
    file_idx = chess.square_file(square)
    rank_idx = chess.square_rank(square)
    sq_w = bounds["width"] / 8
    sq_h = bounds["height"] / 8
    if player_color == chess.WHITE:
        col, row = file_idx, 7 - rank_idx
    else:
        col, row = 7 - file_idx, rank_idx
    return bounds["x"] + (col + 0.5) * sq_w, bounds["y"] + (row + 0.5) * sq_h


async def play_move_on_board(page, move, bounds, player_color):
    fx, fy = square_to_coords(move.from_square, bounds, player_color)
    tx, ty = square_to_coords(move.to_square, bounds, player_color)
    await page.mouse.click(fx, fy)
    await asyncio.sleep(0.15)
    await page.mouse.click(tx, ty)
    await asyncio.sleep(0.3)
    if move.promotion:
        piece_char = {chess.QUEEN: "q", chess.ROOK: "r", chess.BISHOP: "b", chess.KNIGHT: "n"}.get(move.promotion, "q")
        await page.evaluate(f"""() => {{
            for (const s of ['.promotion-piece.{piece_char}', '[data-piece="{piece_char}"]', '.promotion-selector [data-type="{piece_char}"]']) {{
                const el = document.querySelector(s);
                if (el) {{ el.click(); return; }}
            }}
        }}""")
        await asyncio.sleep(0.3)


def format_move_number(ply):
    n = ply // 2 + 1
    return f"{n}." if ply % 2 == 0 else f"{n}..."


PIECE_SYMBOLS = str.maketrans("♔♕♖♗♘♚♛♜♝♞", "KQRBNKQRBN")

def replace_piece_symbols(s):
    return s.translate(PIECE_SYMBOLS)


def normalise_san(s):
    """Fix common case mistakes: nf3->Nf3, o-o->O-O, 0-0->O-O."""
    low = s.lower()
    if low in ("o-o-o", "0-0-0"):
        return "O-O-O"
    if low in ("o-o", "0-0"):
        return "O-O"
    if s and s[0].lower() in "nbrqk":
        return s[0].upper() + s[1:]
    return s


def try_parse_partial_san(board, raw):
    """Parse a move that may be missing the piece letter (chess.com omits them).

    Returns a move if exactly one legal interpretation exists, else None.
    """
    s = replace_piece_symbols(raw.strip())
    valid = set()
    for candidate in dict.fromkeys([s, normalise_san(s), *("NBRQK"[i] + s for i in range(5)), *("NBRQK"[i] + "x" + s for i in range(5))]):
        try:
            valid.add(board.parse_san(candidate))
        except Exception:
            pass
    if len(valid) == 1:
        return next(iter(valid))
    return None


async def read_board_from_dom(page):
    """Read piece positions from chess.com board DOM.

    Returns dict like {'e1': 'wk', 'e8': 'bk', 'g1': 'wn', ...} or None.
    Chess.com positions pieces with classes like 'piece wn square-71'.
    """
    return await page.evaluate("""() => {
        const board = document.querySelector('wc-chess-board, chess-board');
        if (!board) return null;
        const result = {};
        for (const el of board.querySelectorAll('[class]')) {
            const cls = typeof el.className === 'string' ? el.className : '';
            const pieceMatch = cls.match(/\\b([wb][pnbrqk])\\b/);
            if (!pieceMatch) continue;
            const sqMatch = cls.match(/\\bsquare-([1-8])([1-8])\\b/);
            if (!sqMatch) continue;
            const sq = String.fromCharCode(96 + parseInt(sqMatch[1])) + sqMatch[2];
            result[sq] = pieceMatch[1];
        }
        return Object.keys(result).length >= 16 ? result : null;
    }""")


_PIECE_TYPE_CHAR = {
    chess.PAWN: 'p', chess.KNIGHT: 'n', chess.BISHOP: 'b',
    chess.ROOK: 'r', chess.QUEEN: 'q', chess.KING: 'k',
}


def find_move_from_dom(board, dom_pieces):
    """Find the legal move that results in the position shown in the DOM."""
    if not dom_pieces:
        return None
    for move in board.legal_moves:
        test = board.copy()
        test.push(move)
        expected = {
            chess.square_name(sq): ('w' if p.color == chess.WHITE else 'b') + _PIECE_TYPE_CHAR[p.piece_type]
            for sq, p in test.piece_map().items()
        }
        if expected == dom_pieces:
            return move
    return None


def parse_move(board, cmd):
    cmd = replace_piece_symbols(cmd)
    for candidate in dict.fromkeys([cmd, normalise_san(cmd)]):
        try:
            return board.parse_san(candidate)
        except Exception:
            pass
    try:
        move = chess.Move.from_uci(cmd)
        if move in board.legal_moves:
            return move
    except Exception:
        pass
    return None


async def watch_and_play(page, player_color):
    print(f"\nPlaying as {'WHITE' if player_color == chess.WHITE else 'BLACK'}")
    print("Commands: SAN (e4, nf3, o-o) or UCI (e2e4) | board | moves | debug | quit\n")

    known_moves = await read_moves_from_page(page)
    board = san_list_to_board(known_moves)

    if known_moves:
        print("Current game:")
        for i, m in enumerate(known_moves):
            print(f"  {format_move_number(i)} {m}")
        print()

    stop_event = asyncio.Event()
    input_queue = asyncio.Queue()

    async def poll_opponent():
        nonlocal known_moves, board
        while not stop_event.is_set():
            await asyncio.sleep(1.5)
            try:
                current = await read_moves_from_page(page)
            except Exception:
                continue
            if len(current) > len(known_moves):
                for i in range(len(known_moves), len(current)):
                    move = try_parse_partial_san(board, current[i])
                    if move is None:
                        # Text is ambiguous — read actual piece positions from DOM
                        try:
                            dom_pieces = await read_board_from_dom(page)
                            move = find_move_from_dom(board, dom_pieces)
                        except Exception:
                            move = None
                    if move is None:
                        break
                    canonical = board.san(move)
                    board.push(move)
                    known_moves.append(canonical)
                    color = "White" if i % 2 == 0 else "Black"
                    print(f"\n  {format_move_number(i)} {canonical}  [{color}]")
                print("> ", end="", flush=True)

    async def read_stdin():
        loop = asyncio.get_event_loop()
        while not stop_event.is_set():
            line = await loop.run_in_executor(None, sys.stdin.readline)
            await input_queue.put(line.strip())

    poll_task = asyncio.create_task(poll_opponent())
    stdin_task = asyncio.create_task(read_stdin())

    try:
        while True:
            print("> ", end="", flush=True)
            cmd = await input_queue.get()

            if not cmd:
                continue

            if cmd.lower() in ("quit", "exit", "q"):
                break

            if cmd.lower() in ("board", "b", "show"):
                print(board)
                print(f"  Turn: {'White' if board.turn == chess.WHITE else 'Black'}")
                continue

            if cmd.lower() in ("moves", "history"):
                current = await read_moves_from_page(page)
                for i, m in enumerate(current):
                    print(f"  {format_move_number(i)} {m}")
                continue

            if cmd.lower() in ("debug", "d"):
                await read_moves_from_page(page, debug=True)
                continue

            move = parse_move(board, cmd)
            if move is None:
                print(f"  [!] Illegal or unrecognised move: {cmd}")
                continue

            if board.turn != player_color:
                print("  [!] It's not your turn.")
                continue

            bounds = await get_board_bounds(page)
            if not bounds:
                print("  [!] Could not find the chess board on the page.")
                continue

            san = board.san(move)
            board.push(move)
            known_moves.append(san)
            print(f"  Playing: {format_move_number(len(known_moves) - 1)} {san}")
            await play_move_on_board(page, move, bounds, player_color)

    finally:
        stop_event.set()
        poll_task.cancel()
        stdin_task.cancel()


async def main():
    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.connect_over_cdp(CDP_URL)
        except Exception as e:
            print(f"Could not connect to Brave on {CDP_URL}.")
            print("Make sure Brave is running with:  brave --remote-debugging-port=9222")
            print(f"Error: {e}")
            sys.exit(1)

        page = await find_game_page(browser)
        if page is None:
            print("No chess.com game tab found. Open a live game on chess.com and try again.")
            print("\nOpen tabs:")
            for ctx in browser.contexts:
                for p in ctx.pages:
                    print(f"  {p.url}")
            sys.exit(1)

        print(f"Found game: {page.url}")
        await watch_and_play(page, await get_player_color(page))


if __name__ == "__main__":
    asyncio.run(main())
