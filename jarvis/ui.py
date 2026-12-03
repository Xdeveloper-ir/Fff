"""Jarvis UI: lapis-night + saffron-gold theme with an animated 8-point Khatam star as the face of the assistant."""
import math, random, re, html, sys
from PySide6.QtCore import Qt, QTimer, QPointF, QRectF, Signal, QObject, QSize
from PySide6.QtGui import (QColor, QPainter, QPen, QBrush, QRadialGradient, QLinearGradient, QPolygonF, QFont,
                           QFontDatabase, QPainterPath, QCursor)
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QScrollArea,
                               QListWidget, QListWidgetItem, QFrame, QSizePolicy, QMenu, QApplication)
from .brain import _res
from .assistant import Assistant
from .memory import Memory
from .textfa import is_persian
from .voice import Ears, Mouth

C = dict(bg0="#070B18", bg1="#0E1730", panel="#121D3A", panel2="#17254A", gold="#F4B942", teal="#36D1C4",
         violet="#9B8CFF", text="#F3EFE6", muted="#8A93AD", rose="#E8647C", line="#24325C")
STATE_COL = {"idle": (C["gold"], C["teal"]), "listening": (C["teal"], "#7CF5E8"),
             "thinking": (C["violet"], C["gold"]), "speaking": ("#FFD27A", C["gold"])}


def star(cx, cy, r, rot):
    """8-pointed Khatam star = two squares rotated by 45 degrees."""
    polys = []
    for off in (0, math.pi / 4):
        pts = [QPointF(cx + r * math.cos(rot + off + k * math.pi / 2 + math.pi / 4),
                       cy + r * math.sin(rot + off + k * math.pi / 2 + math.pi / 4)) for k in range(4)]
        polys.append(QPolygonF(pts))
    return polys


class Orb(QWidget):
    def __init__(self, size=200, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.state, self.level, self.smooth, self.t = "idle", 0.0, 0.0, random.random() * 6
        self.tm = QTimer(self); self.tm.setInterval(40); self.tm.timeout.connect(self._tick)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def showEvent(self, e):
        self.tm.start(); super().showEvent(e)

    def hideEvent(self, e):
        self.tm.stop(); super().hideEvent(e)

    def set_state(self, s):
        self.state = s

    def set_level(self, v):
        self.level = v

    def _tick(self):
        speed = {"idle": 0.4, "listening": 0.9, "thinking": 2.4, "speaking": 1.2}[self.state]
        self.t += 0.04 * speed
        self.smooth += (self.level - self.smooth) * 0.35
        self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w = self.width(); cx = cy = w / 2; R = w * 0.30
        a, b = (QColor(x) for x in STATE_COL[self.state])
        breath = 1 + 0.04 * math.sin(self.t * 2) + self.smooth * 0.18
        g = QRadialGradient(cx, cy, w * 0.5)
        glow = QColor(a); glow.setAlpha(int(70 + 90 * self.smooth)); g.setColorAt(0, glow)
        glow2 = QColor(b); glow2.setAlpha(0); g.setColorAt(1, glow2)
        p.setPen(Qt.NoPen); p.setBrush(QBrush(g)); p.drawEllipse(QPointF(cx, cy), w * 0.5, w * 0.5)
        # reactive tick ring
        n = 72
        for i in range(n):
            ang = i / n * 2 * math.pi
            amp = 0.25 + 0.75 * abs(math.sin(ang * 3 + self.t * 3)) * (0.15 + self.smooth * 1.6 + (0.25 if self.state == "thinking" else 0.08))
            r0, r1 = R * 1.45, R * (1.45 + 0.42 * amp)
            col = QColor(b if i % 2 else a); col.setAlpha(int(90 + 140 * amp))
            p.setPen(QPen(col, max(1.2, w * 0.008), Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(cx + r0 * math.cos(ang), cy + r0 * math.sin(ang)),
                       QPointF(cx + r1 * math.cos(ang), cy + r1 * math.sin(ang)))
        # three counter-rotating stars
        for k, (rad, rot, col, wd) in enumerate([(R * 1.25, self.t * 0.6, a, 1.6), (R * 0.95, -self.t * 0.9, b, 1.4),
                                                (R * 0.62, self.t * 1.3, a, 1.8)]):
            c = QColor(col); c.setAlpha(230 - k * 40)
            p.setPen(QPen(c, wd)); fill = QColor(col); fill.setAlpha(18 + k * 10); p.setBrush(QBrush(fill))
            for poly in star(cx, cy, rad * breath, rot):
                p.drawPolygon(poly)
        # core
        cg = QRadialGradient(cx, cy, R * 0.34 * breath)
        cg.setColorAt(0, QColor("#FFFFFF")); cg.setColorAt(0.4, QColor(a)); cg.setColorAt(1, QColor(b).darker(160))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(cg)); p.drawEllipse(QPointF(cx, cy), R * 0.30 * breath, R * 0.30 * breath)


def fmt(text):
    parts = re.split(r"```\n?(.*?)```", text, flags=re.S)
    out = []
    for i, seg in enumerate(parts):
        if i % 2:
            out.append("<pre style='background:#070B18;color:#7CF5E8;padding:8px;border-radius:8px;font-family:Consolas,monospace;"
                       "direction:ltr;text-align:left;margin:4px 0'>" + html.escape(seg.strip("\n")) + "</pre>")
        else:
            out.append(html.escape(seg).replace("\n", "<br>"))
    d = "rtl" if is_persian(text) else "ltr"
    return f"<div dir='{d}' style='line-height:150%'>{''.join(out)}</div>"


class Bubble(QFrame):
    def __init__(self, text, mine, maxw):
        super().__init__()
        self.full, self.mine = text, mine
        self.lab = QLabel(); self.lab.setWordWrap(True); self.lab.setTextFormat(Qt.RichText)
        self.lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        fm = self.lab.fontMetrics()
        longest = max((fm.horizontalAdvance(l) for l in text.replace("```", "").split("\n")), default=60)
        self.lab.setFixedWidth(int(min(maxw, max(70, longest * 1.45 + 12))))
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Minimum)
        lay = QVBoxLayout(self); lay.setContentsMargins(16, 10, 16, 10); lay.addWidget(self.lab)
        if mine:
            self.setStyleSheet(f"Bubble{{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #2A3F8F,stop:1 #1F8F9E);"
                               f"border-radius:18px;border-top-right-radius:4px}} QLabel{{color:{C['text']};font-size:14px}}")
        else:
            self.setStyleSheet(f"Bubble{{background:{C['panel']};border:1px solid {C['line']};border-radius:18px;"
                               f"border-top-left-radius:4px}} QLabel{{color:{C['text']};font-size:14px}}")
        self.i = 0
        if mine or len(text) > 350:
            self.lab.setText(fmt(text))
        else:
            self.tm = QTimer(self); self.tm.timeout.connect(self._type); self.tm.start(14)

    def _type(self):
        self.i += 3
        self.lab.setText(fmt(self.full[:self.i]))
        if self.i >= len(self.full):
            self.tm.stop()


class Bridge(QObject):
    err = Signal(str)
    say = Signal(str); state = Signal(str); level = Signal(float); heard = Signal(str); partial = Signal(str)


class Chip(QPushButton):
    def __init__(self, text):
        super().__init__(text); self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setStyleSheet(f"QPushButton{{background:{C['panel']};color:{C['text']};border:1px solid {C['line']};"
                           f"border-radius:16px;padding:8px 16px;font-size:13px}} QPushButton:hover{{border-color:{C['gold']};color:{C['gold']}}}")


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window); self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(1120, 680); self.setMinimumSize(880, 560); self.setWindowTitle("Jarvis")
        self.setLayoutDirection(Qt.RightToLeft)
        self.mem = Memory(); self.cid = None; self.voice_on = False; self.speaking = False
        self.br = Bridge()
        self.ai = Assistant(lambda t: self.br.say.emit(t), lambda s: self.br.state.emit(s))
        self.ai.mem = self.mem; self.ai.model = self.ai.model
        self.ears = Ears(lambda t: self.br.heard.emit(t), lambda v: self.br.level.emit(v), lambda t: self.br.partial.emit(t), lambda m: self.br.err.emit(m))
        self.mouth = Mouth(lambda v: self.br.level.emit(v), lambda m: self.br.err.emit(m))
        self.br.err.connect(self.on_err)
        self.br.say.connect(self.on_say); self.br.state.connect(self.on_state); self.br.level.connect(self.on_level)
        self.br.heard.connect(self.on_heard); self.br.partial.connect(self.on_partial)
        self._build()
        self.reload_convs()
        cs = self.mem.convs()
        self.open_conv(cs[0][0] if cs else self.mem.new_conv()); self.reload_convs()

    # ---------- layout ----------
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        g = QLinearGradient(0, 0, self.width(), self.height()); g.setColorAt(0, QColor(C["bg1"])); g.setColorAt(1, QColor(C["bg0"]))
        path = QPainterPath(); path.addRoundedRect(QRectF(self.rect()), 22, 22)
        p.fillPath(path, QBrush(g)); p.setPen(QPen(QColor(C["line"]), 1)); p.drawPath(path)

    def _build(self):
        root = QHBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        # sidebar (right side in RTL)
        side = QFrame(); side.setFixedWidth(250)
        side.setStyleSheet(f"QFrame{{background:rgba(18,29,58,0.55);border-top-right-radius:22px;border-bottom-right-radius:22px}}")
        sl = QVBoxLayout(side); sl.setContentsMargins(16, 18, 16, 16); sl.setSpacing(12)
        brand = QLabel("جارویس"); brand.setStyleSheet(f"color:{C['gold']};font-size:26px;font-weight:bold;background:transparent")
        sub = QLabel("دستیار شخصی روی سیستم تو"); sub.setStyleSheet(f"color:{C['muted']};font-size:12px;background:transparent")
        new = QPushButton("＋  گفتگوی جدید"); new.setCursor(QCursor(Qt.PointingHandCursor)); new.clicked.connect(self.new_chat)
        new.setStyleSheet(f"QPushButton{{background:{C['gold']};color:#1A1405;border:none;border-radius:14px;padding:11px;"
                          f"font-size:14px;font-weight:bold}} QPushButton:hover{{background:#FFD27A}}")
        self.search = QLineEdit(); self.search.setPlaceholderText("جستجو در گفتگوها…"); self.search.textChanged.connect(self.reload_convs)
        self.search.setStyleSheet(f"QLineEdit{{background:{C['bg0']};color:{C['text']};border:1px solid {C['line']};border-radius:12px;padding:8px 12px}}")
        self.lst = QListWidget(); self.lst.setFrameShape(QFrame.NoFrame); self.lst.itemClicked.connect(lambda it: self.open_conv(it.data(Qt.UserRole)))
        self.lst.setContextMenuPolicy(Qt.CustomContextMenu); self.lst.customContextMenuRequested.connect(self.conv_menu)
        self.lst.setStyleSheet(f"QListWidget{{background:transparent;outline:0}} QListWidget::item{{color:{C['text']};padding:10px 12px;"
                               f"border-radius:12px;margin:2px 0}} QListWidget::item:selected{{background:{C['panel2']};color:{C['gold']}}}"
                               f"QListWidget::item:hover{{background:{C['panel']}}}")
        self.status = QLabel(); self.status.setWordWrap(True); self.status.setStyleSheet(f"color:{C['muted']};font-size:11px;background:transparent")
        for w in (brand, sub, new, self.search, self.lst, self.status):
            sl.addWidget(w)
        sl.setStretchFactor(self.lst, 1)
        root.addWidget(side)
        # main column
        col = QVBoxLayout(); col.setContentsMargins(22, 10, 22, 18); col.setSpacing(8)
        top = QHBoxLayout(); self.mini = Orb(64); self.title = QLabel("گفتگو"); self.title.setStyleSheet(f"color:{C['text']};font-size:17px;font-weight:bold")
        top.addWidget(self.mini); top.addWidget(self.title); top.addStretch()
        for txt, fn in (("—", self.showMinimized), ("▢", self._max), ("✕", self.close)):
            b = QPushButton(txt); b.setFixedSize(32, 32); b.clicked.connect(fn); b.setCursor(QCursor(Qt.PointingHandCursor))
            b.setStyleSheet(f"QPushButton{{background:transparent;color:{C['muted']};border:none;font-size:15px;border-radius:16px}}"
                            f"QPushButton:hover{{background:{C['panel2']};color:{C['rose'] if txt == '✕' else C['gold']}}}")
            top.addWidget(b)
        col.addLayout(top)
        # chat area
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setStyleSheet("QScrollArea{background:transparent} QScrollBar:vertical{width:8px;background:transparent}"
                                  f"QScrollBar::handle:vertical{{background:{C['line']};border-radius:4px}} QScrollBar::add-line,QScrollBar::sub-line{{height:0}}")
        self.box = QWidget(); self.box.setLayoutDirection(Qt.LeftToRight); self.box.setStyleSheet("background:transparent")
        self.bl = QVBoxLayout(self.box); self.bl.setContentsMargins(6, 6, 6, 6); self.bl.setSpacing(10); self.bl.addStretch()
        self.scroll.setWidget(self.box)
        self.welcome = QWidget(); wl = QVBoxLayout(self.welcome); wl.setAlignment(Qt.AlignCenter)
        self.big = Orb(230); wl.addWidget(self.big, 0, Qt.AlignCenter)
        h = QLabel("سلام! من جارویسم"); h.setAlignment(Qt.AlignCenter); h.setStyleSheet(f"color:{C['text']};font-size:26px;font-weight:bold")
        s = QLabel("بگو یا بنویس چه کاری برات انجام بدم؛ ویندوز رو برات کنترل می‌کنم."); s.setAlignment(Qt.AlignCenter)
        s.setStyleSheet(f"color:{C['muted']};font-size:14px")
        wl.addWidget(h); wl.addWidget(s)
        chips = QHBoxLayout(); chips.setAlignment(Qt.AlignCenter)
        for t in ("سیستم رو سبک کن", "تسک منیجر رو باز کن", "فولدر دانلودها رو مرتب کن", "چه کارهایی بلدی؟"):
            c = Chip(t); c.clicked.connect(lambda _=False, t=t: self.send(t)); chips.addWidget(c)
        wl.addLayout(chips)
        col.addWidget(self.welcome, 1); col.addWidget(self.scroll, 1)
        # input bar
        bar = QFrame(); bar.setStyleSheet(f"QFrame{{background:{C['panel']};border:1px solid {C['line']};border-radius:26px}}")
        bl = QHBoxLayout(bar); bl.setContentsMargins(8, 6, 8, 6)
        self.mic = QPushButton("🎙"); self.mic.setFixedSize(44, 44); self.mic.setCursor(QCursor(Qt.PointingHandCursor)); self.mic.clicked.connect(self.toggle_voice)
        self.mic.setStyleSheet(f"QPushButton{{background:{C['teal']};color:#04201D;border:none;border-radius:22px;font-size:19px}}QPushButton:hover{{background:#7CF5E8}}")
        self.inp = QLineEdit(); self.inp.setPlaceholderText("هر چی میخوای بنویس…"); self.inp.returnPressed.connect(lambda: self.send(self.inp.text()))
        self.inp.setStyleSheet(f"QLineEdit{{background:transparent;border:none;color:{C['text']};font-size:15px;padding:6px 10px}}")
        sd = QPushButton("➤"); sd.setFixedSize(44, 44); sd.setCursor(QCursor(Qt.PointingHandCursor)); sd.clicked.connect(lambda: self.send(self.inp.text()))
        sd.setStyleSheet(f"QPushButton{{background:{C['gold']};color:#1A1405;border:none;border-radius:22px;font-size:17px}}QPushButton:hover{{background:#FFD27A}}")
        bl.addWidget(self.mic); bl.addWidget(self.inp, 1); bl.addWidget(sd)
        col.addWidget(bar)
        root.addLayout(col, 1)
        # voice overlay
        self.ov = QFrame(self); self.ov.hide()
        self.ov.setStyleSheet("QFrame{background:rgba(7,11,24,0.94);border-radius:22px}")
        ol = QVBoxLayout(self.ov); ol.setAlignment(Qt.AlignCenter)
        self.vorb = Orb(320); ol.addWidget(self.vorb, 0, Qt.AlignCenter)
        self.vst = QLabel("در حال گوش دادن…"); self.vst.setAlignment(Qt.AlignCenter); self.vst.setStyleSheet(f"color:{C['teal']};font-size:20px;background:transparent")
        self.vcap = QLabel(""); self.vcap.setWordWrap(True); self.vcap.setAlignment(Qt.AlignCenter)
        self.vcap.setStyleSheet(f"color:{C['text']};font-size:17px;background:transparent;padding:0 80px")
        end = Chip("پایان مکالمه صوتی"); end.clicked.connect(self.toggle_voice)
        self.modeb = Chip("حالت: دستور (دقیق‌تر)"); self.modeb.clicked.connect(self.toggle_mode)
        ol.addWidget(self.vst); ol.addWidget(self.vcap); ol.addWidget(self.modeb, 0, Qt.AlignCenter); ol.addWidget(end, 0, Qt.AlignCenter)
        self.orbs = [self.mini, self.big, self.vorb]
        self.refresh_status()

    def refresh_status(self):
        bits = [("🎙 شنیدن: " + ("آماده" if self.ears.available else "مدل صوتی نصب نیست")),
                ("🔊 صدا: " + ("آماده" if self.mouth.available else "نصب نیست")),
                ("💬 چت: " + ("فعال" if self.ai.chat.available else "پایه"))]
        self.status.setText("\n".join(bits))

    def resizeEvent(self, e):
        self.ov.setGeometry(self.rect()); super().resizeEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and e.position().y() < 70 and self.windowHandle():
            self.windowHandle().startSystemMove()

    def _max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    # ---------- conversations ----------
    def reload_convs(self):
        q = self.search.text().strip() if hasattr(self, "search") else ""
        self.lst.clear()
        for cid, title, _ in self.mem.convs():
            if q and q not in title:
                continue
            it = QListWidgetItem("💬  " + title); it.setData(Qt.UserRole, cid); self.lst.addItem(it)
            if cid == self.cid:
                self.lst.setCurrentItem(it)

    def conv_menu(self, pos):
        it = self.lst.itemAt(pos)
        if not it:
            return
        m = QMenu(self); a = m.addAction("حذف گفتگو")
        if m.exec(self.lst.mapToGlobal(pos)) == a:
            cid = it.data(Qt.UserRole); self.mem.delete_conv(cid)
            if cid == self.cid:
                cs = self.mem.convs(); self.open_conv(cs[0][0] if cs else self.mem.new_conv())
            self.reload_convs()

    def new_chat(self):
        self.open_conv(self.mem.new_conv()); self.reload_convs()

    def open_conv(self, cid):
        self.cid = cid
        while self.bl.count() > 1:
            w = self.bl.takeAt(0).widget()
            if w:
                w.deleteLater()
        ms = self.mem.msgs(cid)
        for role, text in ms:
            self.add_bubble(text, role == "user", animate=False)
        t = next((c[1] for c in self.mem.convs() if c[0] == cid), "گفتگو")
        self.title.setText(t)
        self.welcome.setVisible(not ms); self.scroll.setVisible(bool(ms))

    def add_bubble(self, text, mine, animate=True):
        mw = max(320, int(self.width() * 0.5))
        b = Bubble(text, mine, mw)
        if not animate:
            b.lab.setText(fmt(text))
            if hasattr(b, "tm"):
                b.tm.stop()
        row = QHBoxLayout()
        if mine:
            row.addStretch(); row.addWidget(b)
        else:
            row.addWidget(b); row.addStretch()
        w = QWidget(); w.setLayout(row); w.setStyleSheet("background:transparent")
        self.bl.insertWidget(self.bl.count() - 1, w)
        QTimer.singleShot(60, lambda: self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum()))

    # ---------- chat flow ----------
    def send(self, text):
        text = (text or "").strip()
        if not text:
            return
        self.inp.clear()
        first = not self.mem.msgs(self.cid)
        self.mem.add_msg(self.cid, "user", text)
        if first:
            self.mem.rename_conv(self.cid, text[:32]); self.title.setText(text[:32]); self.reload_convs()
        self.welcome.hide(); self.scroll.show()
        self.add_bubble(text, True)
        self.ai.submit(text, self.cid)

    def on_err(self, msg):
        self.add_bubble("🔇 " + msg, False)
        if self.voice_on and not self.ears.running:
            self.voice_on = False; self.ov.hide(); self.on_state("idle")

    def on_say(self, text):
        self.mem.add_msg(self.cid, "jarvis", text)
        self.welcome.hide(); self.scroll.show()
        self.add_bubble(text, False)
        if self.voice_on:
            self.vcap.setText(text[:200])
        if self.voice_on or self.mouth.available and self.mouth.enabled and len(text) < 400:
            self.speaking = True; self.on_state("speaking")
            self.mouth.speak(text, lambda: self.br.state.emit("idle_after_speech"))

    def on_state(self, s):
        if s == "idle_after_speech":
            self.speaking = False; s = "listening" if self.voice_on else "idle"
        if self.speaking and s == "idle":
            return
        for o in self.orbs:
            o.set_state(s)
        self.vst.setText({"listening": "در حال گوش دادن…", "thinking": "دارم فکر می‌کنم…", "speaking": "دارم جواب می‌دم…"}.get(s, "آماده‌ام"))

    def on_level(self, v):
        for o in self.orbs:
            o.set_level(v)

    # ---------- voice ----------
    def toggle_voice(self):
        if not self.voice_on:
            if not self.ears.available:
                self.on_say("مدل شنیدن فارسی نصب نیست. فایل‌های پوشه models را در راهنما ببین.")
                return
            self.voice_on = True; self.ears.start(); self.ov.setGeometry(self.rect()); self.ov.show(); self.ov.raise_(); self.on_state("listening")
        else:
            self.voice_on = False; self.ears.stop(); self.ov.hide(); self.on_state("idle"); self.on_level(0)

    def toggle_mode(self):
        self.ears.mode = "free" if self.ears.mode == "command" else "command"
        self.modeb.setText("حالت: دستور (دقیق‌تر)" if self.ears.mode == "command" else "حالت: گفتگوی آزاد")
        self.ears.stop(); QTimer.singleShot(700, self.ears.start)

    def on_partial(self, t):
        if not self.speaking:
            self.vcap.setText(t)

    def on_heard(self, t):
        if self.speaking:
            return
        self.vcap.setText(t); self.send(t)

    def closeEvent(self, e):
        self.ears.stop(); self.ai.chat.stop(); super().closeEvent(e)


def load_font(app):
    f = _res("fonts") / "Vazirmatn-Regular.ttf"
    fam = "Tahoma"
    if f.exists():
        i = QFontDatabase.addApplicationFont(str(f))
        if i >= 0:
            fam = QFontDatabase.applicationFontFamilies(i)[0]
    app.setFont(QFont(fam, 10))


def run():
    app = QApplication(sys.argv)
    load_font(app)
    w = MainWindow(); w.show()
    sys.exit(app.exec())
