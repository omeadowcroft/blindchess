"""Unit tests for pure functions in blindchess.py — no browser needed."""
import unittest
import chess
from blindchess import san_list_to_board, square_to_coords, format_move_number

BOUNDS = {"x": 0, "y": 0, "width": 800, "height": 800}
SQ = 100  # 800/8


class TestSanListToBoard(unittest.TestCase):
    def test_empty(self):
        board = san_list_to_board([])
        self.assertEqual(board, chess.Board())

    def test_one_move(self):
        board = san_list_to_board(["e4"])
        self.assertEqual(board.fen().split()[0],
                         chess.Board("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1").fen().split()[0])

    def test_several_moves(self):
        moves = ["e4", "e5", "Nf3", "Nc6", "Bb5"]  # Ruy Lopez
        board = san_list_to_board(moves)
        self.assertEqual(board.fullmove_number, 3)
        self.assertEqual(board.turn, chess.BLACK)

    def test_stops_at_invalid(self):
        # Should not crash; stops before garbage
        board = san_list_to_board(["e4", "GARBAGE", "Nf3"])
        self.assertEqual(board.fullmove_number, 1)
        self.assertEqual(board.turn, chess.BLACK)

    def test_castling(self):
        moves = ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4", "Nf6", "O-O"]
        board = san_list_to_board(moves)
        self.assertFalse(board.has_castling_rights(chess.WHITE))


class TestSquareToCoords(unittest.TestCase):
    # White perspective: a1 is bottom-left → col=0, row=7
    def test_a1_white(self):
        x, y = square_to_coords(chess.A1, BOUNDS, chess.WHITE)
        self.assertAlmostEqual(x, 0.5 * SQ)   # col 0, centre
        self.assertAlmostEqual(y, 7.5 * SQ)   # row 7 (bottom), centre

    def test_h8_white(self):
        x, y = square_to_coords(chess.H8, BOUNDS, chess.WHITE)
        self.assertAlmostEqual(x, 7.5 * SQ)
        self.assertAlmostEqual(y, 0.5 * SQ)

    # Black perspective: board is flipped — a1 is top-right
    def test_a1_black(self):
        x, y = square_to_coords(chess.A1, BOUNDS, chess.BLACK)
        self.assertAlmostEqual(x, 7.5 * SQ)   # col 7 (right)
        self.assertAlmostEqual(y, 0.5 * SQ)   # row 0 (top)

    def test_h8_black(self):
        x, y = square_to_coords(chess.H8, BOUNDS, chess.BLACK)
        self.assertAlmostEqual(x, 0.5 * SQ)
        self.assertAlmostEqual(y, 7.5 * SQ)

    def test_e4_white(self):
        x, y = square_to_coords(chess.E4, BOUNDS, chess.WHITE)
        self.assertAlmostEqual(x, 4.5 * SQ)   # file e = index 4
        self.assertAlmostEqual(y, 4.5 * SQ)   # rank 4 → row 3 from top (7-3=4)


class TestFormatMoveNumber(unittest.TestCase):
    def test_white_first(self):
        self.assertEqual(format_move_number(0), "1.")

    def test_black_first(self):
        self.assertEqual(format_move_number(1), "1...")

    def test_white_second(self):
        self.assertEqual(format_move_number(2), "2.")

    def test_black_tenth(self):
        self.assertEqual(format_move_number(19), "10...")


if __name__ == "__main__":
    unittest.main(verbosity=2)
