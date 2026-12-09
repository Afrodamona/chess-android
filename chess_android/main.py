"""
Chess for Android (Kivy). Also runs on a PC:  pip install kivy  then  python main.py

Features: full chess rules, vs computer (4 levels) or two players, sliding piece
animation, selectable colour themes, undo, flip board.
"""
import os
import random
import threading
import time

from kivy.animation import Animation
from kivy.app import App
from kivy.clock import Clock
from kivy.core.text import LabelBase
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.spinner import Spinner
from kivy.uix.widget import Widget
from kivy.utils import get_color_from_hex as hexc

from chess_engine import Game, best_move, GLYPH, THEMES

HERE = os.path.dirname(os.path.abspath(__file__))
ANIM_S = 0.22                 # piece slide time (seconds)
AI_DELAY = (0.9, 2.0)         # computer "thinking" pause (seconds)
MODES = ["2 players", "Vs computer: I am White", "Vs computer: I am Black"]
LEVELS = ["Random", "Easy", "Medium", "Hard"]
END_TEXT = {"stalemate": "Stalemate - draw", "fifty": "Draw - fifty-move rule",
            "insufficient": "Draw - insufficient material",
            "repetition": "Draw - threefold repetition"}


class Board(Widget):
    def __init__(self, app, **kw):
        super().__init__(**kw)
        self.app = app
        self.labels = {}          # (row, col) -> piece Label
        self.animating = False
        self.bind(pos=lambda *_: self.redraw(), size=lambda *_: self.redraw())

    # ---- geometry ------------------------------------------------------
    def metrics(self):
        sq = min(self.width, self.height) / 8.0
        return sq, self.x + (self.width - 8 * sq) / 2, self.y + (self.height - 8 * sq) / 2

    def sq_pos(self, r, c):
        sq, ox, oy = self.metrics()
        if self.app.flipped:
            r, c = 7 - r, 7 - c
        return ox + c * sq, oy + (7 - r) * sq

    # ---- drawing -------------------------------------------------------
    def make_piece(self, p, sq, big=False):
        T = self.app.T
        white = p[0] == "w"
        edge = T["w_edge"] if white else T["b_edge"]
        kw = {}
        if edge:
            kw = dict(outline_width=max(1, int(sq * 0.035)), outline_color=hexc(edge))
        lab = Label(text=GLYPH[p[1]], font_name="Pieces",
                    font_size=sq * (0.82 if big else 0.72),
                    color=hexc(T["w_fill"] if white else T["b_fill"]),
                    size_hint=(None, None), size=(sq, sq),
                    halign="center", valign="middle", **kw)
        lab.text_size = lab.size
        return lab

    def redraw(self):
        if self.animating:
            return
        app, T = self.app, self.app.T
        g = app.g
        sq, ox, oy = self.metrics()
        self.canvas.before.clear()
        self.canvas.after.clear()
        self.clear_widgets()
        self.labels = {}
        check_sq = g.find_king(g.turn) if g.in_check() else None
        last = {(app.last[0], app.last[1]), (app.last[2], app.last[3])} if app.last else set()
        with self.canvas.before:
            Color(*hexc(T["bg"]))
            Rectangle(pos=self.pos, size=self.size)
            for r in range(8):
                for c in range(8):
                    light = (r + c) % 2 == 0
                    col = T["light"] if light else T["dark"]
                    if (r, c) in last:
                        col = T["last_l"] if light else T["last_d"]
                    if app.selected == (r, c):
                        col = T["sel"]
                    if (r, c) == check_sq:
                        col = T["check"]
                    Color(*hexc(col))
                    Rectangle(pos=self.sq_pos(r, c), size=(sq, sq))
        for r in range(8):
            for c in range(8):
                p = g.board[r][c]
                if p:
                    lab = self.make_piece(p, sq, big=app.selected == (r, c))
                    lab.pos = self.sq_pos(r, c)
                    self.add_widget(lab)
                    self.labels[(r, c)] = lab
        with self.canvas.after:
            hint = hexc(T["hint"])[:3]
            for (tr, tc), ms in app.targets.items():
                x, y = self.sq_pos(tr, tc)
                m = ms[0]
                capture = g.board[tr][tc] or (g.board[m[0]][m[1]][1] == "P" and m[1] != m[3])
                if capture:
                    Color(*hint, 0.9)
                    Line(ellipse=(x + sq * 0.07, y + sq * 0.07, sq * 0.86, sq * 0.86),
                         width=max(2, sq * 0.06))
                else:
                    Color(*hint, 0.85)
                    Ellipse(pos=(x + sq * 0.36, y + sq * 0.36), size=(sq * 0.28, sq * 0.28))

    # ---- animation -----------------------------------------------------
    def animate_move(self, m, castle, done):
        if not self.app.animate:
            done()
            return
        fr, fc, tr, tc, _ = m
        pairs = [((fr, fc), (tr, tc))]
        if castle:
            pairs.append(((fr, 7), (fr, 5)) if tc > fc else ((fr, 0), (fr, 3)))
        self.animating = True
        for src, dst in pairs:
            lab = self.labels.get(src)
            if lab is None:
                continue
            self.remove_widget(lab)
            self.add_widget(lab)                 # bring to front
            x, y = self.sq_pos(*dst)
            Animation(x=x, y=y, duration=ANIM_S, t="out_cubic").start(lab)

        def end(_dt):
            self.animating = False
            done()

        Clock.schedule_once(end, ANIM_S + 0.04)

    # ---- touch ---------------------------------------------------------
    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        sq, ox, oy = self.metrics()
        c = int((touch.x - ox) // sq)
        dr = 7 - int((touch.y - oy) // sq)
        if 0 <= c < 8 and 0 <= dr < 8:
            if self.app.flipped:
                dr, c = 7 - dr, 7 - c
            self.app.on_square(dr, c)
        return True


class ChessApp(App):
    def build(self):
        self.title = "Chess"
        LabelBase.register(name="Pieces", fn_regular=os.path.join(HERE, "DejaVuSans.ttf"))
        self.g = Game()
        self.flipped = False
        self.selected = None
        self.targets = {}
        self.last = None
        self.over = False
        self.busy = False
        self.gen = 0
        self.animate = True
        self.legal = []
        self.theme_name = "Classic Wood"
        self.T = THEMES[self.theme_name]
        Window.clearcolor = hexc(self.T["bg"])

        root = BoxLayout(orientation="vertical", padding=dp(6), spacing=dp(6))
        self.status = Label(text="", size_hint_y=None, height=dp(40), font_size="17sp", bold=True)
        self.board = Board(self)
        row1 = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        for text, cb in (("New", self.new_game), ("Undo", self.undo), ("Flip", self.flip)):
            row1.add_widget(Button(text=text, on_release=lambda *_, cb=cb: cb()))
        self.anim_btn = Button(text="Anim: On", on_release=lambda *_: self.toggle_anim())
        row1.add_widget(self.anim_btn)
        row2 = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        self.mode_sp = Spinner(text=MODES[1], values=MODES)
        self.level_sp = Spinner(text=LEVELS[2], values=LEVELS, size_hint_x=0.6)
        self.theme_sp = Spinner(text=self.theme_name, values=list(THEMES), size_hint_x=0.8)
        self.mode_sp.bind(text=lambda *_: self.new_game())
        self.level_sp.bind(text=lambda *_: self.maybe_ai())
        self.theme_sp.bind(text=lambda _sp, t: self.set_theme(t))
        for w in (self.mode_sp, self.level_sp, self.theme_sp):
            row2.add_widget(w)
        for w in (self.status, self.board, row1, row2):
            root.add_widget(w)
        Clock.schedule_once(lambda dt: self.new_game(), 0)
        return root

    # ---- helpers -------------------------------------------------------
    def mode(self):
        return MODES.index(self.mode_sp.text)

    def vs_computer(self):
        return self.mode() in (1, 2)

    def human_turn(self):
        return not self.vs_computer() or self.g.turn == ("b" if self.mode() == 2 else "w")

    def set_theme(self, name):
        self.theme_name, self.T = name, THEMES[name]
        Window.clearcolor = hexc(self.T["bg"])
        self.board.redraw()

    def toggle_anim(self):
        self.animate = not self.animate
        self.anim_btn.text = "Anim: On" if self.animate else "Anim: Off"

    def update_status(self):
        g = self.g
        if self.over:
            self.status.text = self.end_text(g.status())
            return
        who = "White" if g.turn == "w" else "Black"
        txt = who + " to move" + (" - CHECK!" if g.in_check() else "")
        if g.stack:
            txt += "   (last: %s)" % g.stack[-1][2]
        self.status.text = txt

    def end_text(self, res):
        if res == "checkmate":
            return "Checkmate - %s wins!" % ("White" if self.g.turn == "b" else "Black")
        return END_TEXT[res]

    # ---- game flow -----------------------------------------------------
    def new_game(self):
        self.gen += 1
        self.g.reset()
        self.selected, self.targets, self.last = None, {}, None
        self.over = self.busy = False
        self.board.animating = False
        self.flipped = self.mode() == 2
        self.legal = self.g.legal_moves()
        self.board.redraw()
        self.update_status()
        self.maybe_ai()

    def flip(self):
        if not self.board.animating:
            self.flipped = not self.flipped
            self.board.redraw()

    def undo(self):
        if self.busy or self.board.animating or not self.g.stack:
            return
        self.gen += 1
        self.g.undo()
        if self.vs_computer() and not self.human_turn() and self.g.stack:
            self.g.undo()
        self.over = False
        self.selected, self.targets = None, {}
        self.last = self.g.stack[-1][1] if self.g.stack else None
        self.legal = self.g.legal_moves()
        self.board.redraw()
        self.update_status()
        self.maybe_ai()

    def on_square(self, r, c):
        if self.over or self.busy or self.board.animating or not self.human_turn():
            return
        g = self.g
        if self.selected and (r, c) in self.targets:
            moves = self.targets[(r, c)]
            if len(moves) > 1:
                self.ask_promo(g.turn, moves)
            else:
                self.do_move(moves[0])
            return
        p = g.board[r][c]
        self.targets = {}
        if p and p[0] == g.turn:
            self.selected = (r, c)
            for m in self.legal:
                if (m[0], m[1]) == (r, c):
                    self.targets.setdefault((m[2], m[3]), []).append(m)
        else:
            self.selected = None
        self.board.redraw()

    def ask_promo(self, color, moves):
        box = BoxLayout(spacing=dp(8), padding=dp(8))
        pop = Popup(title="Promote to", content=box, size_hint=(0.9, 0.3), auto_dismiss=False)

        def pick(k):
            pop.dismiss()
            self.do_move(next(m for m in moves if m[4] == k))

        for k in "QRBN":
            b = Button(text=GLYPH[k], font_name="Pieces", font_size="42sp",
                       color=(1, 1, 1, 1) if color == "w" else (0, 0, 0, 1))
            b.bind(on_release=lambda _b, k=k: pick(k))
            box.add_widget(b)
        pop.open()

    def do_move(self, m):
        g = self.g
        piece = g.board[m[0]][m[1]]
        castle = piece[1] == "K" and abs(m[3] - m[1]) == 2
        g.play(m)
        self.last = m
        self.selected, self.targets = None, {}
        gen = self.gen

        def finish():
            if gen != self.gen:
                return
            self.legal = g.legal_moves()
            res = g.status()
            self.over = res is not None
            self.board.redraw()
            self.update_status()
            if self.over:
                Popup(title="Game over", content=Label(text=self.end_text(res), font_size="20sp"),
                      size_hint=(0.8, 0.25)).open()
            else:
                self.maybe_ai()

        self.board.animate_move(m, castle, finish)

    # ---- computer player (runs in a thread so the UI never freezes) ------
    def maybe_ai(self):
        if self.over or self.busy or self.board.animating or not self.vs_computer() or self.human_turn():
            return
        self.busy = True
        self.status.text = "Computer is thinking..."
        gen = self.gen
        level = LEVELS.index(self.level_sp.text)
        clone = Game()
        clone.restore(self.g.snapshot())
        pause = random.uniform(*AI_DELAY) if self.g.stack else 0.4

        def work():
            t0 = time.time()
            m = best_move(clone, level)
            time.sleep(max(0.0, pause - (time.time() - t0)))
            Clock.schedule_once(lambda dt: self.ai_done(gen, m), 0)

        threading.Thread(target=work, daemon=True).start()

    def ai_done(self, gen, m):
        if gen != self.gen:
            return
        self.busy = False
        self.do_move(m)


if __name__ == "__main__":
    ChessApp().run()
