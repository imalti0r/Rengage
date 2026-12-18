"""The launcher's left rail: the brand, one row per page, the interface language and the build number.

The launcher hands it four pages plus Setup / Update; the setup wizard hands it three stages whose
command is None, and those draw as circled numbers 01-03 instead of an icon. A row is a real
tk.Button beside a gold marker strip, so Tab, Space, Return and screen readers keep working.

Pixel sizes come from `scale` (the monitor's factor); text sizes stay in points because Tk already
scales those, so rows and rules line up at 100 % and 200 % alike.
"""
import glob
import math
import os
import tkinter as tk
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageFont, ImageTk

from .launcher_typography import UI_FONT

RAIL = '#0b192c'
FILL = '#152b46'
HOVER = '#132238'
GOLD = '#ecc254'
INK = '#eee9dd'
LABEL = '#ded9cd'
RULE = '#3a4a5e'
ICON_IDLE = '#d8d4c6'
ICON_OFF = '#6b7280'
RING = '#8b8f96'

WIDTH = 208        # the rail's design width, before the monitor's factor
ROW = 46           # a row's design height
MARKER = 4
ICON = 23
GAP = 16           # between an icon and its label
PAD = 12           # between the row's edge and the icon
EDGE = 11          # between the rail's left edge and the marker

# The wordmark's face is a display serif; these are the ones Windows ships, best first.
SERIFS = {'Georgia': 'georgiab', 'Times New Roman': 'timesbd', 'Constantia': 'constanb',
          'Cambria': 'cambriab', 'DejaVu Serif': 'DejaVuSerif-Bold'}


def rgb(color):
    """'#0b192c' -> (11, 25, 44)."""
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def draw_icon(draw, name, size, color, width):
    """One line icon on a `size`-pixel square, in fractions of that square so it scales with the row.

    The names are the launcher's row keys; an unknown key falls back to a plain diamond.
    """
    def point(x, y):
        return (x * size, y * size)

    def line(points, thickness=None):
        draw.line([point(x, y) for x, y in points], fill=color, width=thickness or width, joint='curve')

    if name == 'play':
        line([(0.10, 0.46), (0.50, 0.14), (0.90, 0.46)])
        line([(0.20, 0.44), (0.20, 0.86), (0.80, 0.86), (0.80, 0.44)])
        line([(0.40, 0.86), (0.40, 0.62), (0.60, 0.62), (0.60, 0.86)])
    elif name == 'mods':
        line([(0.10, 0.34), (0.50, 0.12), (0.90, 0.34), (0.50, 0.56), (0.10, 0.34)])
        line([(0.10, 0.52), (0.50, 0.74), (0.90, 0.52)])
        line([(0.10, 0.70), (0.50, 0.92), (0.90, 0.70)])
    elif name == 'saves':
        line([(0.16, 0.14), (0.70, 0.14), (0.86, 0.30), (0.86, 0.86), (0.14, 0.86), (0.14, 0.14)])
        line([(0.32, 0.14), (0.32, 0.36), (0.66, 0.36), (0.66, 0.14)])
        line([(0.30, 0.58), (0.70, 0.58), (0.70, 0.86)])
    elif name == 'settings':
        center = 0.5
        for step in range(8):
            angle = step * math.tau / 8
            line([(center + math.cos(angle) * 0.30, center + math.sin(angle) * 0.30),
                  (center + math.cos(angle) * 0.46, center + math.sin(angle) * 0.46)],
                 thickness=max(1, round(width * 1.7)))
        draw.ellipse((0.20 * size, 0.20 * size, 0.80 * size, 0.80 * size), outline=color, width=width)
        draw.ellipse((0.38 * size, 0.38 * size, 0.62 * size, 0.62 * size), outline=color, width=width)
    elif name == 'setup':
        line([(0.50, 0.12), (0.50, 0.62)])
        line([(0.30, 0.42), (0.50, 0.62), (0.70, 0.42)])
        line([(0.16, 0.66), (0.16, 0.86), (0.84, 0.86), (0.84, 0.66)])
    elif name == 'globe':
        draw.ellipse((0.06 * size, 0.06 * size, 0.94 * size, 0.94 * size), outline=color, width=width)
        draw.ellipse((0.30 * size, 0.06 * size, 0.70 * size, 0.94 * size), outline=color, width=width)
        line([(0.06, 0.50), (0.94, 0.50)])
    else:
        line([(0.50, 0.14), (0.86, 0.50), (0.50, 0.86), (0.14, 0.50), (0.50, 0.14)])


def icon_image(name, box, color, width, gap=0):
    """A line icon as a transparent image, with `gap` pixels of room on its right.

    Drawing at four times the final size and shrinking gives the thin lines clean edges.
    """
    over = 4
    art = Image.new('RGBA', (box * over, box * over), (0, 0, 0, 0))
    draw_icon(ImageDraw.Draw(art), name, box * over, rgb(color) + (255,), max(1, round(width * over)))
    art = art.resize((box, box), Image.Resampling.LANCZOS)
    image = Image.new('RGBA', (box + gap, box), (0, 0, 0, 0))
    image.paste(art, (0, 0))
    return image


def serif(size, weight='bold'):
    """A display serif from the first family this Windows install has."""
    families = set(tkfont.families())
    for family in SERIFS:
        if family in families:
            return tkfont.Font(family=family, size=size, weight=weight)
    return tkfont.Font(family='TkDefaultFont', size=size, weight=weight)


def serif_file():
    """The file behind `serif()`, so PIL renders the same face Tk measures."""
    folder = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'Fonts')
    families = set(tkfont.families())
    for family, stem in SERIFS.items():
        if family in families:
            found = sorted(glob.glob(os.path.join(folder, stem + '.*')))
            if found:
                return found[0]
    return os.path.join(folder, 'georgia.ttf')


def wordmark_image(text, color, box, tracking):
    """The RENGAGE wordmark as an image, set in a display serif and scaled to `box`.

    The artwork's face is taller and narrower than any stock serif, so the text is rendered large
    and scaled to the design's width and height: it keeps its thick and thin strokes and fills the
    same space as the prototype instead of being clipped or pushing the rule below it down.
    """
    width, height = box
    try:
        face = ImageFont.truetype(serif_file(), 200)
    except OSError:
        return None
    spacing = round(tracking * 200 / max(1, height))
    widths = [face.getlength(character) for character in text]
    total = sum(widths) + spacing * (len(text) - 1)
    art = Image.new('RGBA', (max(1, round(total)) + 8, 400), (0, 0, 0, 0))
    draw, left = ImageDraw.Draw(art), 0
    for character, advance in zip(text, widths):
        draw.text((left, 0), character, font=face, fill=rgb(color) + (255,))
        left += advance + spacing
    art = art.crop(art.getbbox()).resize((max(1, width), max(1, height)), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(art)


class RailRow(tk.Frame):
    """One rail row: a gold marker, an icon or a circled stage number, and the label.

    `command` is the page the row opens. When it is None the row is a passive wizard stage: it draws
    its number, stays focusable, and opens nothing.
    """

    def __init__(self, parent, *, key, text, command, scale, number=None, room=None):
        self.scale = float(scale or 1.0)
        self.height = self.px(ROW)
        super().__init__(parent, bg=RAIL, height=self.height)
        self.pack_propagate(False)
        self.key, self.command, self.number = key, command, number
        self.active = False
        self.marker = tk.Frame(self, bg=RAIL, width=self.px(MARKER))
        self.marker.pack(side='left', fill='y')
        self.art = None
        if number is None:
            box = self.px(ICON)
            self.images = {state: ImageTk.PhotoImage(icon_image(key, box, color, self.px(1.6), self.px(GAP)))
                           for state, color in (('idle', ICON_IDLE), ('active', GOLD), ('disabled', ICON_OFF))}
            self.button = self.make_button(text, image=self.images['idle'], room=room)
        else:
            # the ring takes an icon's slot, so every label in the rail starts at the same x
            self.art = tk.Canvas(self, width=self.px(ICON + GAP), height=self.height, bg=RAIL,
                                 highlightthickness=0, takefocus=0)
            self.art.pack(side='left')
            self.button = self.make_button(text, room=room)
        self.button.pack(side='left', fill='both', expand=True)
        self.button.bind('<Enter>', lambda _: self.hover(True))
        self.button.bind('<Leave>', lambda _: self.hover(False))
        self.button.bind('<Return>', lambda _: self.invoke())
        self.draw_stage()

    def px(self, value):
        return max(1, round(value * self.scale))

    def make_button(self, text, image=None, room=None):
        """The real button inside the row: focusable, clickable and readable by a screen reader.

        A long wording in a wider interface language steps the point size down until it fits the
        row, so "Setup / Update" is not cut off in English while the rail keeps its design width.
        """
        size = 12
        if room:
            while size > 9 and tkfont.Font(font=(UI_FONT, size)).measure(text) > room:
                size -= 1
        self.font_size = size
        return tk.Button(self, text=text, image=image, compound='left', command=self.invoke, anchor='w',
                         relief='flat', borderwidth=0, highlightthickness=self.px(1),
                         highlightbackground=RAIL, highlightcolor=GOLD, bg=RAIL, activebackground=HOVER,
                         fg=LABEL, activeforeground=INK, disabledforeground=ICON_OFF,
                         font=(UI_FONT, size), padx=self.px(PAD), cursor='hand2')

    def draw_stage(self):
        """The circled number of a passive stage: gold for the stage on screen, grey otherwise."""
        if self.art is None:
            return
        art = self.art
        art.delete('all')
        size = self.px(22)
        left, top = self.px(1), (self.height - size) // 2
        art.create_oval(left, top, left + size, top + size,
                        outline=GOLD if self.active else RING, width=self.px(1.5))
        art.create_text(left + size / 2, top + size / 2, text=self.number, fill=INK, font=(UI_FONT, 10))

    def set_active(self, active):
        """Mark this row as the page on screen: gold marker, filled row, gold icon."""
        self.active = bool(active)
        self.marker.configure(bg=GOLD if self.active else RAIL)
        self.button.configure(bg=FILL if self.active else RAIL,
                              activebackground=FILL if self.active else HOVER,
                              fg=INK if self.active else LABEL,
                              font=(UI_FONT, self.font_size, 'bold') if self.active
                              else (UI_FONT, self.font_size))
        if self.art is not None:
            self.art.configure(bg=FILL if self.active else RAIL)
            self.draw_stage()
        else:
            self.paint()

    def paint(self):
        """Show the icon for the current state: idle, active or disabled."""
        if self.art is not None:
            return
        state = 'disabled' if str(self.button['state']) == 'disabled' else 'active' if self.active else 'idle'
        self.button.configure(image=self.images[state])

    def hover(self, on):
        if self.active:
            return
        self.button.configure(bg=HOVER if on else RAIL)
        if self.art is not None:
            self.art.configure(bg=HOVER if on else RAIL)

    def invoke(self):
        """Open this row's page; a passive stage opens nothing."""
        if str(self.button['state']) == 'disabled' or not callable(self.command):
            return
        self.command()

    def configure(self, cnf=None, **kw):
        # callers address the row like a button: text and state belong to the inner button
        if 'text' in kw:
            self.button.configure(text=kw.pop('text'))
        state = kw.pop('state', None)
        result = super().configure(cnf, **kw)
        if state is not None:
            self.button.configure(state=state)
            self.marker.configure(bg=GOLD if self.active else RAIL)
            self.paint()
        return result


class Rail(tk.Frame):
    """The narrow left column, packed against the window's left edge with its own divider.

    rows: (key, localized label, command or None). A None command marks a passive wizard stage,
    numbered 01, 02, 03 by its place in the list.
    """

    def __init__(self, parent, scale, version, language, on_language, rows):
        self.scale = float(scale or 1.0)
        super().__init__(parent, bg=RAIL, width=self.px(WIDTH))
        self.pack_propagate(False)
        self.pack(side='left', fill='y')
        tk.Frame(self, bg=RULE, width=self.px(1)).pack(side='right', fill='y')
        body = tk.Frame(self, bg=RAIL)
        body.pack(side='left', fill='both', expand=True)
        self.brand = tk.Canvas(body, bg=RAIL, height=self.px(120), highlightthickness=0, takefocus=0)
        self.brand.pack(fill='x', pady=(self.px(8), 0))
        self.brand.bind('<Configure>', self.draw_brand)
        self.items = {}
        group = tk.Frame(body, bg=RAIL)
        group.pack(fill='x', pady=(self.px(10), 0))
        # the room a label has: the rail's width less the marker, the icon slot, the button's padding
        # and its focus ring, so the longest label in either language still fits the row
        room = self.px(WIDTH - EDGE - 9 - 2 * PAD - ICON - GAP - 4)
        for index, (key, label, command) in enumerate(rows):
            row = RailRow(group, key=key, text=label, command=command, scale=self.scale,
                          number='%02d' % (index + 1) if command is None else None, room=room)
            row.pack(fill='x', padx=(self.px(EDGE), self.px(9)), pady=(0, self.px(6)))
            self.items[key] = row
        foot = tk.Frame(body, bg=RAIL)
        foot.pack(side='bottom', fill='x', padx=(self.px(EDGE), self.px(13)), pady=(0, self.px(14)))
        tk.Frame(foot, bg=RULE, height=self.px(1)).pack(fill='x', pady=(0, self.px(12)))
        self.language_button = tk.Button(
            foot, image=self.globe(), text=language, compound='left', command=on_language, anchor='w',
            relief='flat', borderwidth=0, highlightthickness=self.px(1), highlightbackground=RAIL,
            highlightcolor=GOLD, bg=RAIL, activebackground=RAIL, fg=LABEL, activeforeground=INK,
            font=(UI_FONT, 11), padx=0, cursor='hand2')
        self.language_button.pack(anchor='w')
        self.version = self.pill(foot, version)
        self.version.pack(anchor='w', pady=(self.px(9), 0))

    def px(self, value):
        return max(1, round(value * self.scale))

    def globe(self):
        """The small globe before the interface language's name."""
        box = self.px(17)
        self.globe_image = ImageTk.PhotoImage(icon_image('globe', box, LABEL, self.px(1.4), self.px(9)))
        return self.globe_image

    def pill(self, parent, text):
        """The build number in a thin outlined tag, sized from the text this language shows."""
        font = tkfont.Font(font=(UI_FONT, 9))
        width, height = font.measure(text) + self.px(22), self.px(28)
        over = 3
        image = Image.new('RGB', (width * over, height * over), rgb(RAIL))
        ImageDraw.Draw(image).rounded_rectangle(
            (1, 1, width * over - 2, height * over - 2), radius=5 * over, fill='#1d2c40',
            outline='#526075', width=max(1, over))
        tag = ImageTk.PhotoImage(image.resize((width, height), Image.Resampling.LANCZOS))
        label = tk.Label(parent, text=text, image=tag, compound='center', font=(UI_FONT, 9),
                         bg=RAIL, fg='#d1d7e0', borderwidth=0)
        label.image = tag
        return label

    def draw_brand(self, event=None):
        """The ornamental diamond, the RENGAGE wordmark and the flanked PC RECOMP line, centred."""
        width = event.width if event is not None else self.brand.winfo_width()
        if width < self.px(60):
            return
        art, center = self.brand, width / 2
        art.delete('all')
        # the diamond: an outlined rhombus with a smaller one inside and a gold point at its centre
        top, half = self.px(9), self.px(15)
        middle = top + half
        art.create_polygon(center, top, center + half, middle, center, top + 2 * half,
                           center - half, middle, outline=GOLD, fill=RAIL, width=self.px(1.5))
        inner = self.px(5)
        art.create_polygon(center, middle - inner, center + inner, middle, center, middle + inner,
                           center - inner, middle, outline=GOLD, fill=RAIL, width=self.px(1))
        art.create_oval(center - self.px(1), middle - self.px(1), center + self.px(1), middle + self.px(1),
                        fill=GOLD, outline='')
        # RENGAGE fills the wordmark's own width and height, so the rule below it never moves
        self.wordmark = wordmark_image('RENGAGE', INK, (width - self.px(56), self.px(24)), self.px(1))
        if self.wordmark is not None:
            art.create_image(center, middle + self.px(40), image=self.wordmark, anchor='center')
        self.tracked(center, middle + self.px(66), 'PC RECOMP', serif(9), '#ddd8c6', self.px(4),
                     flank=(self.px(18), self.px(11)))

    def tracked(self, center, y, text, font, color, tracking, flank=None, flank_color=RULE):
        """Letters spaced apart around `center`; `flank` adds a rule of that (length, gap) either side."""
        widths = [font.measure(character) for character in text]
        total = sum(widths) + tracking * (len(text) - 1)
        left = center - total / 2
        for character, width in zip(text, widths):
            self.brand.create_text(left, y, text=character, font=font, fill=color, anchor='w')
            left += width + tracking
        if flank:
            length, gap = flank
            for direction in (-1, 1):
                start = center + direction * (total / 2 + gap)
                self.brand.create_line(start, y, start + direction * length, y, fill=flank_color,
                                       width=self.px(1))
