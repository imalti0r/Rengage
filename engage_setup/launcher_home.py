"""The launcher home: the cathedral hero, one strong action, and three card shortcuts.

The page is drawn on one canvas so the artwork can carry the layout, with real Tk widgets laid over
it for the button: keyboard focus, Tab order and screen readers keep working. The three cards below
the picture are whole-card actions with their own focus ring, Return and Space handling.
"""
from pathlib import Path
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageOps, ImageTk
from . import launcher as ops
from .i18n import tr
from .launcher_controls import BG, GOLD, INK, MUTED, PANEL, Button, Card, rgb
from .launcher_typography import UI_FONT


def card_title(short, full):
    """The card heading: the short English word, or the fuller wording where a translation supplies it.

    "Display settings" at the heading size does not fit a card that is about 212 logical pixels wide at the
    window's minimum size, so English uses one word. A language whose table translates the fuller phrase
    keeps its own shorter equivalent (Chinese 画面设置, 模组管理, 存档备份), which does fit.
    """
    translated = tr(full)
    return short if translated == full else translated


class Home(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app, self.pending = app, None
        self.scale = float(getattr(app, 'scale', 1.0) or 1.0)
        art = Path(__file__).with_name('art')
        with Image.open(art / 'cathedral.jpg') as image:
            self.scene = image.convert('RGB')
        with Image.open(art / 'title.webp') as image:
            self.wordmark = image.convert('RGBA')
            self.wordmark = self.wordmark.crop(self.wordmark.getbbox())
        self.state = None
        self.display = tk.StringVar()
        self.mod_count = tk.StringVar()
        self.saves = tk.StringVar(value=tr('No saves found yet. Save once in-game to create them.'))
        self.location_text = ''
        self._hero_key, self._hero = None, None
        # The canvas is created first so the primary action is the first stop in the Tab order, but the
        # card row is packed before it: pack hands out space in call order, and a full-bleed canvas first
        # would leave the cards nothing.
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0)
        self.play_button = Button(self.canvas, text=tr('Play Engage'), command=app.play, gold=True,
                                  icon='play', width=self.px(330), height=self.px(58))
        self.card_row = tk.Frame(self, bg=BG)
        self.build_cards()
        self.card_row.pack(side='bottom', fill='x', padx=self.px(30), pady=(0, self.px(20)))
        self.canvas.pack(fill='both', expand=True)
        self.canvas.bind('<Configure>', self.schedule)
        self.bind('<Destroy>', self.on_destroy)

    def px(self, value):
        return max(1, int(round(value * self.scale)))

    # -- the three cards ----------------------------------------------------------------------

    def build_cards(self):
        """Display, mods and saves as three whole-card shortcuts, each with its own action.

        The card carries the action: clicking anywhere on it runs the same command as Return or
        Space while it has focus, so a mouse and the keyboard reach the same page.
        """
        for column in range(3):
            self.card_row.columnconfigure(column, weight=1, uniform='cards')
        self.card_row.rowconfigure(0, weight=1)
        height, pad = self.px(92), self.px(12)

        self.display_card = Card(self.card_row, title=card_title('Display', 'Display settings'), icon='display',
                                 command=lambda: self.app.show('settings'), variable=self.display,
                                 height=height, pad=pad, scale=self.scale)
        self.display_card.grid(row=0, column=0, sticky='nsew', padx=(0, self.px(14)))

        self.mods_card = Card(self.card_row, title=card_title('Mods', 'Mod management'), icon='layers',
                              command=lambda: self.app.show('mods'), variable=self.mod_count,
                              height=height, pad=pad, scale=self.scale)
        self.mods_card.grid(row=0, column=1, sticky='nsew', padx=(0, self.px(14)))

        self.saves_card = Card(self.card_row, title=card_title('Saves', 'Saves and backups'), icon='archive',
                               command=lambda: self.app.open_folder('profile/save'),
                               detail=tr('Open folder'), height=height, pad=pad, scale=self.scale)
        self.saves_card.grid(row=0, column=2, sticky='nsew')
        # The card opens the save folder; backing up stays a separate, equally reachable control. It sits at the
        # end of the card's state row, beside Open folder, because a heading plus a button does not fit the
        # card's width at the window's minimum size.
        self.open_saves = self.saves_card
        self.backup = Button(self.saves_card.trailing, text=tr('Back up'),
                             width=self.px(72), height=self.px(24), plain=True, base=PANEL,
                             command=self.app.backup)
        # a smaller face than the card's own buttons, so the second action reads as a link; the painted
        # surface is measured from the font, so it is rebuilt after the change
        self.backup.configure(fg=GOLD, font=(UI_FONT, 10))
        self.backup.fit_text()
        self.backup.make_images()
        self.backup.pack(side='right')

    # -- hero ---------------------------------------------------------------------------------

    def on_destroy(self, event):
        if event.widget == self and self.pending:
            self.after_cancel(self.pending)
            self.pending = None

    def schedule(self, _=None):
        if self.pending:
            self.after_cancel(self.pending)
        self.pending = self.after(35, self.draw)

    def hero_image(self, w, h):
        """The cathedral, fitted to the canvas and darkened on the left so the text sits on its own surface."""
        key = (w, h)
        if self._hero_key == key:
            return self._hero
        scene = ImageOps.fit(self.scene, (w, h), Image.Resampling.LANCZOS, centering=(.62, .38)).convert('RGBA')
        # the picture stays visible from about a third of the width on, as in the prototype
        band = max(2, int(w * .48))
        alpha = Image.new('L', (band, h))
        column = Image.new('L', (band, 1))
        pixels = column.load()
        for x in range(band):
            pixels[x, 0] = int(255 * max(0.0, 1.0 - x / (band - 1)) ** 1.8)
        alpha.paste(column.resize((band, h), Image.Resampling.BILINEAR), (0, 0))
        mask = Image.new('L', (w, h), 0)
        mask.paste(alpha, (0, 0))
        shade = Image.new('RGBA', (w, h), rgb(BG) + (255,))
        self._hero, self._hero_key = Image.composite(shade, scene, mask), key
        return self._hero

    def draw(self):
        self.pending = None
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w < 2 or h < 2:
            return
        self.canvas.delete('all')
        self.background = ImageTk.PhotoImage(self.hero_image(w, h))
        self.canvas.create_image(0, 0, image=self.background, anchor='nw')
        left = self.px(34)
        title = self.wordmark.copy()
        title.thumbnail((int(w * .465), int(h * .30)), Image.Resampling.LANCZOS)
        self.title = ImageTk.PhotoImage(title)
        # The wordmark carries a transparent glow: about a tenth of its width sits left of the first letter.
        # Placing the image at the button's edge would therefore indent the words; the glow is subtracted so the
        # visible wordmark starts on the same line as the button below it.
        self.canvas.create_image(left - int(title.width * .09), int(h * .13), image=self.title, anchor='nw')
        y = int(h * .62)
        radius = self.px(4)
        self.dot = self.canvas.create_oval(left, y - radius, left + radius * 2, y + radius,
                                           fill='#80c973', outline='')
        self.status = self.canvas.create_text(left + self.px(18), y, text='', fill=INK, anchor='w',
                                              font=(UI_FONT, 11, 'bold'))
        # The status word changes length ("Ready to play", "Setup needed", "Working…"), so the separator and the
        # version that follow it are placed from the text's measured width instead of a fixed offset.
        self.dot_sep = self.canvas.create_text(0, y, text='·', fill='#465266', anchor='w', font=(UI_FONT, 11))
        self.version = self.canvas.create_text(0, y, text=tr('Game 2.0.0'), fill=MUTED, anchor='w',
                                               font=(UI_FONT, 11))
        self.place_version()
        self.play_button.set_size(self.px(330), self.px(58))
        # a translated label can need more room than the design width: the canvas window takes the button's own
        # requested size, otherwise the wider picture is cut off and a dark strip shows beside it
        button_w, button_h = self.play_button.size
        self.canvas.create_window(left, int(h * .70), window=self.play_button, anchor='nw',
                                  width=button_w, height=button_h)
        if self.state:
            self.set_state(*self.state)

    def place_version(self):
        """Put the separator and the version just after the status word, whatever its width."""
        y = int(self.canvas.winfo_height() * .62)
        box = self.canvas.bbox(self.status)
        end = (box[2] if box else self.px(34) + self.px(18)) + self.px(12)
        self.canvas.coords(self.dot_sep, end, y)
        sep = self.canvas.bbox(self.dot_sep)
        self.canvas.coords(self.version, (sep[2] if sep else end) + self.px(8), y)

    def set_location(self, text):
        """Remember which folder the launcher will start.

        The hero keeps the install path off the picture; the Settings page shows it and carries the
        control that changes it.
        """
        self.location_text = text

    def set_saves(self, text):
        # The saves card offers the action, so the full sentence is kept here rather than printed on it.
        self.saves.set(text)

    def set_state(self, ready, running, busy):
        self.state = ready, running, busy
        if hasattr(self, 'status'):
            self.canvas.itemconfigure(self.status, text=tr('Game running') if running else tr('Working…') if busy
                                      else tr('Ready to play') if ready else tr('Setup needed'))
            self.canvas.itemconfigure(self.dot, fill='#80c973' if ready else GOLD)
            self.place_version()
        self.backup.configure(state='normal' if ready and not running and not busy else 'disabled')
        self.saves_card.configure(state='normal' if ready else 'disabled')

    def set_summary(self, values, mods):
        # Engage: the window size is the game resolution; DLSS or FSR then produces that picture
        rate = values.get('fps_limit', '60')
        rate_text = ops.SETTINGS['fps_limit'][3].get(rate, rate + ' FPS')
        self.display.set(f"{values.get('window_size', '1920x1080').replace('x', ' × ')}   ·   {tr(rate_text)}")
        enabled = [m for m in mods if m.enabled and not m.problem]
        self.mod_count.set(tr('{count} enabled').format(count=len(enabled)))
