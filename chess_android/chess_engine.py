"""
chess_engine.py - rules + computer player, shared by the desktop (tkinter)
and Android (Kivy) versions. Pure Python, no dependencies.

A move is a tuple (from_row, from_col, to_row, to_col, promotion_or_None).
Board is 8x8, row 0 = rank 8, pieces are strings like "wN" / "bP".
"""
import random

FILES = "abcdefgh"
GLYPH = {"K": "\u265a", "Q": "\u265b", "R": "\u265c",
         "B": "\u265d", "N": "\u265e", "P": "\u265f"}
VALUE = {"P": 100, "N": 320, "B": 330, "R": 500, "Q": 900, "K": 0}
KNIGHT_D = [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)]
KING_D = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
ROOK_D = [(-1, 0), (1, 0), (0, -1), (0, 1)]
BISHOP_D = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
CASTLE_SQUARES = {(7, 0): "Q", (7, 7): "K", (0, 0): "q", (0, 7): "k"}
INF = 10 ** 9


def initial_board():
    back = "RNBQKBNR"
    b = [[None] * 8 for _ in range(8)]
    for c in range(8):
        b[0][c] = "b" + back[c]
        b[1][c] = "bP"
        b[6][c] = "wP"
        b[7][c] = "w" + back[c]
    return b


# --------------------------------------------------------------------------
# Game logic.  Board is 8x8, row 0 = rank 8, pieces are strings like "wN".
# A move is a tuple (from_row, from_col, to_row, to_col, promotion_or_None).
# --------------------------------------------------------------------------
class Game:
    def __init__(self):
        self.reset()

    def reset(self):
        self.board = initial_board()
        self.turn = "w"
        self.castling = {"K", "Q", "k", "q"}
        self.ep = None              # en-passant target square
        self.halfmove = 0
        self.fullmove = 1
        self.stack = []             # (snapshot_before, move, san)
        self.keys = [self.key()]    # position keys for repetition

    # ---- state helpers --------------------------------------------------
    def key(self):
        return (tuple(tuple(r) for r in self.board), self.turn,
                frozenset(self.castling), self.ep)

    def snapshot(self):
        return ([r[:] for r in self.board], self.turn, set(self.castling),
                self.ep, self.halfmove, self.fullmove)

    def restore(self, s):
        self.board = [r[:] for r in s[0]]
        self.turn, self.castling, self.ep = s[1], set(s[2]), s[3]
        self.halfmove, self.fullmove = s[4], s[5]

    def find_king(self, color):
        for r in range(8):
            for c in range(8):
                if self.board[r][c] == color + "K":
                    return (r, c)
        return None

    def in_check(self, color=None):
        color = color or self.turn
        r, c = self.find_king(color)
        return self.is_attacked(r, c, "b" if color == "w" else "w")

    # ---- attack detection ----------------------------------------------
    def is_attacked(self, r, c, by):
        b = self.board
        d = -1 if by == "w" else 1
        pr = r - d
        if 0 <= pr < 8:
            for dc in (-1, 1):
                cc = c + dc
                if 0 <= cc < 8 and b[pr][cc] == by + "P":
                    return True
        for dr, dc in KNIGHT_D:
            rr, cc = r + dr, c + dc
            if 0 <= rr < 8 and 0 <= cc < 8 and b[rr][cc] == by + "N":
                return True
        for dr, dc in KING_D:
            rr, cc = r + dr, c + dc
            if 0 <= rr < 8 and 0 <= cc < 8 and b[rr][cc] == by + "K":
                return True
        for dirs, kinds in ((ROOK_D, "RQ"), (BISHOP_D, "BQ")):
            for dr, dc in dirs:
                rr, cc = r + dr, c + dc
                while 0 <= rr < 8 and 0 <= cc < 8:
                    p = b[rr][cc]
                    if p:
                        if p[0] == by and p[1] in kinds:
                            return True
                        break
                    rr += dr
                    cc += dc
        return False

    # ---- move generation -----------------------------------------------
    def pseudo_moves(self, color):
        moves = []
        b = self.board
        enemy = "b" if color == "w" else "w"
        for r in range(8):
            for c in range(8):
                p = b[r][c]
                if not p or p[0] != color:
                    continue
                k = p[1]
                if k == "P":
                    d = -1 if color == "w" else 1
                    start = 6 if color == "w" else 1
                    last = 0 if color == "w" else 7
                    nr = r + d
                    if 0 <= nr < 8:
                        if b[nr][c] is None:
                            self._add_pawn(moves, r, c, nr, c, nr == last)
                            if r == start and b[r + 2 * d][c] is None:
                                moves.append((r, c, r + 2 * d, c, None))
                        for dc in (-1, 1):
                            nc = c + dc
                            if 0 <= nc < 8:
                                t = b[nr][nc]
                                if (t and t[0] == enemy) or ((nr, nc) == self.ep and t is None):
                                    self._add_pawn(moves, r, c, nr, nc, nr == last)
                elif k in "NK":
                    for dr, dc in (KNIGHT_D if k == "N" else KING_D):
                        rr, cc = r + dr, c + dc
                        if 0 <= rr < 8 and 0 <= cc < 8:
                            t = b[rr][cc]
                            if t is None or t[0] == enemy:
                                moves.append((r, c, rr, cc, None))
                    if k == "K":
                        self._castle_moves(moves, color, enemy, r, c)
                else:
                    dirs = ROOK_D if k == "R" else BISHOP_D if k == "B" else ROOK_D + BISHOP_D
                    for dr, dc in dirs:
                        rr, cc = r + dr, c + dc
                        while 0 <= rr < 8 and 0 <= cc < 8:
                            t = b[rr][cc]
                            if t is None:
                                moves.append((r, c, rr, cc, None))
                            else:
                                if t[0] == enemy:
                                    moves.append((r, c, rr, cc, None))
                                break
                            rr += dr
                            cc += dc
        return moves

    @staticmethod
    def _add_pawn(moves, r, c, nr, nc, promo):
        if promo:
            for x in "QRBN":
                moves.append((r, c, nr, nc, x))
        else:
            moves.append((r, c, nr, nc, None))

    def _castle_moves(self, moves, color, enemy, r, c):
        home = 7 if color == "w" else 0
        if (r, c) != (home, 4) or self.is_attacked(home, 4, enemy):
            return
        b = self.board
        ks, qs = ("K", "Q") if color == "w" else ("k", "q")
        if (ks in self.castling and b[home][5] is None and b[home][6] is None
                and b[home][7] == color + "R"
                and not self.is_attacked(home, 5, enemy)
                and not self.is_attacked(home, 6, enemy)):
            moves.append((home, 4, home, 6, None))
        if (qs in self.castling and b[home][1] is None and b[home][2] is None
                and b[home][3] is None and b[home][0] == color + "R"
                and not self.is_attacked(home, 3, enemy)
                and not self.is_attacked(home, 2, enemy)):
            moves.append((home, 4, home, 2, None))

    def legal_moves(self, color=None):
        color = color or self.turn
        enemy = "b" if color == "w" else "w"
        out = []
        for m in self.pseudo_moves(color):
            snap = self.snapshot()
            self.apply(m)
            kr, kc = self.find_king(color)
            if not self.is_attacked(kr, kc, enemy):
                out.append(m)
            self.restore(snap)
        return out

    # ---- making moves --------------------------------------------------
    def apply(self, m):
        fr, fc, tr, tc, promo = m
        b = self.board
        piece = b[fr][fc]
        color, kind = piece[0], piece[1]
        captured = b[tr][tc]
        if kind == "P" and fc != tc and captured is None:      # en passant
            b[fr][tc] = None
            captured = "x"
        b[tr][tc] = piece
        b[fr][fc] = None
        if promo:
            b[tr][tc] = color + promo
        if kind == "K" and abs(tc - fc) == 2:                  # castling
            if tc > fc:
                b[tr][5], b[tr][7] = b[tr][7], None
            else:
                b[tr][3], b[tr][0] = b[tr][0], None
        if kind == "K":
            self.castling -= {"K", "Q"} if color == "w" else {"k", "q"}
        for sq in ((fr, fc), (tr, tc)):
            if sq in CASTLE_SQUARES:
                self.castling.discard(CASTLE_SQUARES[sq])
        self.ep = ((fr + tr) // 2, fc) if kind == "P" and abs(tr - fr) == 2 else None
        self.halfmove = 0 if (kind == "P" or captured) else self.halfmove + 1
        if color == "b":
            self.fullmove += 1
        self.turn = "b" if color == "w" else "w"

    def play(self, m):
        """Play a move for real (records history). Returns its SAN text."""
        snap = self.snapshot()
        san = self.san(m)
        self.apply(m)
        self.keys.append(self.key())
        st = self.status()
        san += "#" if st == "checkmate" else "+" if self.in_check() else ""
        self.stack.append((snap, m, san))
        return san

    def undo(self):
        if self.stack:
            snap, _, _ = self.stack.pop()
            self.restore(snap)
            self.keys.pop()

    # ---- notation ------------------------------------------------------
    def san(self, m):
        fr, fc, tr, tc, promo = m
        b = self.board
        p = b[fr][fc]
        k = p[1]
        if k == "K" and abs(tc - fc) == 2:
            return "O-O" if tc > fc else "O-O-O"
        cap = b[tr][tc] is not None or (k == "P" and fc != tc)
        dest = FILES[tc] + str(8 - tr)
        if k == "P":
            s = (FILES[fc] + "x" if cap else "") + dest
            return s + ("=" + promo if promo else "")
        s = k
        others = [o for o in self.legal_moves()
                  if o != m and (o[2], o[3]) == (tr, tc) and b[o[0]][o[1]] == p]
        if others:
            if all(o[1] != fc for o in others):
                s += FILES[fc]
            elif all(o[0] != fr for o in others):
                s += str(8 - fr)
            else:
                s += FILES[fc] + str(8 - fr)
        return s + ("x" if cap else "") + dest

    # ---- game end ------------------------------------------------------
    def insufficient(self):
        minors = []
        for r in range(8):
            for c in range(8):
                p = self.board[r][c]
                if p and p[1] != "K":
                    if p[1] in "NB":
                        minors.append((p[1], (r + c) % 2))
                    else:
                        return False
        if len(minors) <= 1:
            return True
        return all(k == "B" for k, _ in minors) and len({s for _, s in minors}) == 1

    def status(self):
        if not self.legal_moves():
            return "checkmate" if self.in_check() else "stalemate"
        if self.halfmove >= 100:
            return "fifty"
        if self.insufficient():
            return "insufficient"
        if self.keys.count(self.key()) >= 3:
            return "repetition"
        return None

    # ---- evaluation (side to move's point of view) ----------------------
    def evaluate(self):
        score = 0
        for r in range(8):
            for c in range(8):
                p = self.board[r][c]
                if not p:
                    continue
                kind = p[1]
                v = VALUE[kind]
                center = 3.5 - max(abs(r - 3.5), abs(c - 3.5))   # 0 .. 3
                if kind in "NB":
                    v += 8 * center
                elif kind == "Q":
                    v += 2 * center
                elif kind == "P":
                    steps = (6 - r) if p[0] == "w" else (r - 1)
                    v += 4 * center + 6 * steps
                score += v if p[0] == self.turn else -v
        return score


# --------------------------------------------------------------------------
# Tiny computer player: negamax + alpha-beta
# --------------------------------------------------------------------------
def search(g, depth, alpha, beta, ply=0):
    if depth == 0:
        return g.evaluate()
    moves = g.legal_moves()
    if not moves:
        return -100000 + ply if g.in_check() else 0
    moves.sort(key=lambda m: -(VALUE[g.board[m[2]][m[3]][1]] if g.board[m[2]][m[3]] else 0))
    best = -INF
    for m in moves:
        snap = g.snapshot()
        g.apply(m)
        s = -search(g, depth - 1, -beta, -alpha, ply + 1)
        g.restore(snap)
        if s > best:
            best = s
        if best > alpha:
            alpha = best
        if alpha >= beta:
            break
    return best


def best_move(g, level):
    """level 0 = random, 1..3 = search depth."""
    moves = g.legal_moves()
    if level == 0:
        return random.choice(moves)
    random.shuffle(moves)
    best, best_s = [], -INF
    for m in moves:
        snap = g.snapshot()
        g.apply(m)
        s = -search(g, level - 1, -INF, -(best_s - 1) if best_s > -INF else INF, 1)
        g.restore(snap)
        if s > best_s:
            best, best_s = [m], s
        elif s == best_s:
            best.append(m)
    return random.choice(best)


# --------------------------------------------------------------------------
# Colour themes (shared by both front-ends)
# --------------------------------------------------------------------------
THEMES = {
    "Classic Wood": dict(light="#f0d9b5", dark="#b58863", last_l="#f7ec8a", last_d="#dac34b",
                         sel="#7fc97f", check="#ff6b6b", hint="#4a8f4a",
                         w_fill="#ffffff", w_edge="#1a1a1a", b_fill="#111111", b_edge=None,
                         bg="#2b2b2b"),
    "Forest Green": dict(light="#eeeed2", dark="#769656", last_l="#f6f669", last_d="#baca2b",
                         sel="#8ec5ff", check="#ff6b6b", hint="#2f5d2f",
                         w_fill="#ffffff", w_edge="#1a1a1a", b_fill="#161616", b_edge=None,
                         bg="#262421"),
    "Ocean Blue": dict(light="#dee3e6", dark="#8ca2ad", last_l="#cdd26a", last_d="#aaa23a",
                       sel="#7fd1b9", check="#ff6b6b", hint="#2c6e91",
                       w_fill="#ffffff", w_edge="#16303d", b_fill="#102027", b_edge=None,
                       bg="#1c2a33"),
    "Midnight": dict(light="#8a8fa3", dark="#4a4e69", last_l="#b9b45a", last_d="#8f8a3a",
                     sel="#6fbf73", check="#e0564f", hint="#d0d4ff",
                     w_fill="#f4f4f8", w_edge="#000000", b_fill="#0b0b10", b_edge="#d6d8f0",
                     bg="#14141c"),
    "Rose": dict(light="#fbe4ec", dark="#d48ba5", last_l="#fff2a8", last_d="#e8cf5a",
                 sel="#a5d6a7", check="#e53935", hint="#8e3b5a",
                 w_fill="#ffffff", w_edge="#4a1c2e", b_fill="#2a0f1b", b_edge=None,
                 bg="#3b1f2b"),
    "Marble": dict(light="#ececec", dark="#9b9b9b", last_l="#f1e58a", last_d="#c2b34a",
                   sel="#7fc97f", check="#ff6b6b", hint="#555555",
                   w_fill="#ffffff", w_edge="#222222", b_fill="#1c1c1c", b_edge=None,
                   bg="#303030"),
}


if __name__ == "__main__":      # quick self-test: expect [20, 400, 8902]
    def perft(g, d):
        if d == 0:
            return 1
        n = 0
        for m in g.legal_moves():
            s = g.snapshot()
            g.apply(m)
            n += perft(g, d - 1)
            g.restore(s)
        return n
    print([perft(Game(), d) for d in (1, 2, 3)])
