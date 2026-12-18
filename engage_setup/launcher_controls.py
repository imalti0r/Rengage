"""Image-backed native controls: the approved finish with normal Tk focus and input.

The launcher paints its own surfaces so the artwork, the navy panels and the buttons share one
palette at every scale. Every control here is a real Tk widget, so Tab, Space, Return and the
screen reader keep working exactly as they do for a plain button.
"""
import math
import tkinter as tk
from tkinter import font as tkfont
from PIL import Image, ImageDraw, ImageTk
from .i18n import tr
from .launcher_typography import UI_FONT

BG = '#091426'
PANEL = '#101f35'
SLATE = '#29384a'
GOLD = '#ecc254'
INK = '#eee9dd'
MUTED = '#a4afc0'
HOVER = '#16273c'
ACTIVE = '#132238'


def rgb(color):
    """'#091426' -> (9, 20, 38)."""
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


class Button(tk.Button):
    """A painted button. `base` is the surface behind it, so its rounded corners blend in."""

    def __init__(self, parent, *, text, command, width=120, height=36, gold=False, icon=None, plain=False, base=BG):
        self.gold, self.icon, self.size, self.plain = gold, icon, (width, height), plain
        self.base, self.base_rgb = base, rgb(base)
        self.min_width = width
        super().__init__(parent, text=text, command=command, compound='center', relief='flat',
                         borderwidth=0, highlightthickness=1, highlightbackground=base,
                         highlightcolor='#ecc254', bg=base, activebackground=base,
                         fg=BG if gold else INK, activeforeground=BG if gold else '#fff',
                         disabledforeground='#798395', font=('Georgia', 20, 'bold') if gold else (UI_FONT, 11))
        self.fit_text()
        self.make_images()
        self.bind('<Enter>', lambda _: self.paint(True))
        self.bind('<Leave>', lambda _: self.paint(False))
        self.bind('<Return>', lambda _: self.invoke() if self['state'] != 'disabled' else None)

    def fit_text(self):
        """Widen the button when its wording does not fit. The widths are tuned for English; a translated label
        (Chinese is set in a wider face at the same size) would otherwise be cut off."""
        measured = tkfont.Font(font=self['font']).measure(self['text'])
        room = self.min_width - (58 if self.icon else 34)
        self.size = (max(self.min_width, measured + (58 if self.icon else 34)), self.size[1])
        return room

    def make_images(self):
        w, h = self.size
        self.images = {}
        scale = 3
        label = tkfont.Font(font=self['font']).measure(self['text'])
        for state in ('normal', 'hover', 'disabled'):
            image = Image.new('RGB', (w * scale, h * scale), self.base)
            fill = Image.new('RGB', image.size)
            draw = ImageDraw.Draw(fill)
            if self.gold and state != 'disabled':
                top, bottom = ((255, 225, 143), (230, 180, 69)) if state == 'hover' else ((245, 214, 125), (219, 170, 61))
            elif self.plain:
                shade = tuple(min(255, c + 16) for c in self.base_rgb) if state == 'hover' else self.base_rgb
                top = bottom = shade
            else:
                top = bottom = (23, 39, 60) if state == 'hover' else (10, 22, 39)
            for y in range(h * scale):
                a = y / max(1, h * scale - 1)
                draw.line((0, y, w * scale, y), fill=tuple(round(t * (1 - a) + b * a) for t, b in zip(top, bottom)))
            mask = Image.new('L', image.size)
            ImageDraw.Draw(mask).rounded_rectangle((1, 1, w * scale - 2, h * scale - 2), radius=5 * scale, fill=255)
            image.paste(fill, (0, 0), mask)
            draw = ImageDraw.Draw(image)
            border = '#edd296' if self.gold and state != 'disabled' else '#adbac9' if state == 'hover' else '#8391a3' if state != 'disabled' else '#344156'
            if not self.plain:
                draw.rounded_rectangle((1, 1, w * scale - 2, h * scale - 2), radius=5 * scale, outline=border, width=scale)
            if self.gold and state != 'disabled':
                # a darker inner rule: the CTA reads as a struck medal rather than a flat rectangle
                draw.rounded_rectangle((5 * scale, 5 * scale, w * scale - 5 * scale, h * scale - 5 * scale),
                                       radius=3 * scale, outline='#c9a24a', width=max(1, scale // 2))
            if self.icon:
                x, y = (w - label) / 2 - 25, h / 2
                color = BG if self.gold and state != 'disabled' else '#eee9dd' if state != 'disabled' else '#798395'
                def line(points):
                    draw.line([(int((x + a) * scale), int((y + b) * scale)) for a, b in points], fill=color, width=scale + 1, joint='curve')
                if self.icon == 'play':
                    draw.polygon([(x * scale, (y - 10) * scale), ((x + 15) * scale, y * scale), (x * scale, (y + 10) * scale)], fill=color)
                elif self.icon == 'folder':
                    line([(0, 7), (0, -7), (6, -7), (9, -4), (18, -4), (18, 7), (0, 7)])
                elif self.icon == 'backup':
                    line([(0, -6), (18, -6), (18, 6), (0, 6), (0, -6), (9, -9), (18, -6)])
                    line([(0, -2), (9, 1), (18, -2)])
                    line([(9, 1), (9, 9), (0, 6)])
                    line([(9, 9), (18, 6)])
                elif self.icon == 'settings':
                    points = []
                    for i in range(32):
                        angle = i * math.tau / 32
                        radius = 9 if i % 4 in (0, 1) else 7
                        points.append((9 + math.cos(angle) * radius, math.sin(angle) * radius))
                    line(points + points[:1])
                    draw.ellipse(((x + 6) * scale, (y - 3) * scale, (x + 12) * scale, (y + 3) * scale), outline=color, width=scale)
                elif self.icon == 'download':
                    draw.ellipse((x * scale, (y - 9) * scale, (x + 18) * scale, (y + 9) * scale), outline=color, width=scale)
                    line([(9, -6), (9, 5), (4, 0)])
                    line([(9, 5), (14, 0)])
            self.images[state] = ImageTk.PhotoImage(image.resize((w, h), Image.Resampling.LANCZOS))
        self.built = self.size
        self.paint()

    def paint(self, hover=False):
        state = 'disabled' if self['state'] == 'disabled' else 'hover' if hover else 'normal'
        super().configure(image=self.images[state])

    def configure(self, cnf=None, **kw):
        rebuild = 'text' in kw or 'icon' in kw
        if 'icon' in kw:
            self.icon = kw.pop('icon')
        result = super().configure(cnf, **kw)
        if hasattr(self, 'images'):
            if rebuild:
                self.fit_text()
                self.make_images()
            elif 'state' in kw:
                self.paint()
        return result

    def set_size(self, width, height):
        # the caller's width is the minimum; longer wording still has room
        self.min_width = width
        self.fit_text()
        if getattr(self, 'built', None) != self.size:
            self.size = (self.size[0], height)
            self.make_images()


class Card(tk.Frame):
    """A whole-card shortcut: a gold line icon beside a heading, with one line of current state under both.

    The card itself is the button. Clicking anywhere on it, or pressing Return or Space while it holds
    focus, runs `command`. The state line shares its row with `trailing`, a strip for a second, smaller
    action, so that action sits beside the state instead of competing with the heading for the same
    width: a card is about 212 logical pixels wide at the window's minimum size and a heading plus a
    button on one row does not fit there.
    """

    BORDER, FOCUS = '#33445c', GOLD

    def __init__(self, parent, *, title, icon, command, variable=None, detail='', height=100, pad=12, scale=1.0):
        super().__init__(parent, bg=PANEL, highlightthickness=1, highlightbackground=self.BORDER,
                         highlightcolor=self.FOCUS, borderwidth=0, height=height, takefocus=1,
                         cursor='hand2')
        self.command, self.scale, self.enabled = command, scale, True
        self.pack_propagate(False)
        self.grid_propagate(False)
        self.columnconfigure(1, weight=1)
        # the gold hairline along the top edge, as on the prototype's cards
        tk.Frame(self, bg=GOLD, height=max(1, self.px(2))).grid(row=0, column=0, columnspan=2, sticky='ew')
        # rows 1 and 4 stay empty and take the spare height, so the icon, heading and state are centred
        # as one block however tall the caller makes the card
        self.rowconfigure(1, weight=1)
        self.rowconfigure(4, weight=1)
        self.icon = tk.Label(self, bg=PANEL, image=self.icon_image(icon, scale), borderwidth=0)
        self.icon.grid(row=2, column=0, sticky='w', padx=(pad, 0))
        self.heading = tk.Label(self, text=tr(title), bg=PANEL, fg=INK, anchor='w', borderwidth=0,
                                font=(UI_FONT, 14, 'bold'))
        self.heading.grid(row=2, column=1, sticky='w', padx=(self.px(10), pad))
        self.sub = tk.Frame(self, bg=PANEL)
        self.sub.grid(row=3, column=0, columnspan=2, sticky='ew', padx=(pad, pad), pady=(self.px(4), 0))
        state = {'textvariable': variable} if variable is not None else {'text': detail}
        self.detail = tk.Label(self.sub, bg=PANEL, fg=MUTED, anchor='w', justify='left', borderwidth=0,
                               font=(UI_FONT, 10), **state)
        self.trailing = tk.Frame(self.sub, bg=PANEL)
        # the second action is packed first, against the right edge of the state row, so a long state line
        # can never push it out of a narrow card; it sits beside the state rather than beside the heading
        self.trailing.pack(side='right', padx=(self.px(10), 0))
        self.detail.pack(side='left')
        # Tk sends a click to the widget under the pointer, not to its parents, so the small button inside
        # `trailing` keeps its own command while the rest of the card runs the card's.
        for widget in (self, self.icon, self.heading, self.sub, self.detail, self.trailing):
            widget.bind('<Button-1>', lambda _: self.invoke())
            widget.bind('<Enter>', lambda _: self.hover(True))
            widget.bind('<Leave>', lambda _: self.hover(False))
        self.bind('<Return>', lambda _: self.invoke())
        self.bind('<space>', lambda _: self.invoke())
        self.bind('<FocusIn>', lambda _: self.focus(True))
        self.bind('<FocusOut>', lambda _: self.focus(False))

    def px(self, value):
        return max(1, int(round(value * self.scale)))

    def icon_image(self, name, scale):
        """A gold line icon, drawn large and reduced so the strokes stay smooth at any DPI."""
        side, unit = max(18, int(round(30 * scale))), 3
        image = Image.new('RGBA', (side * unit, side * unit), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        s = side * unit / 24.0
        # the stroke is measured on the 24-unit grid, not in screen pixels: the prototype's icons read as
        # drawn lines, and a fixed pixel width shrinks to a hairline once the image is reduced
        weight = max(2, int(round(1.7 * s)))

        def stroke(points, closed=False):
            draw.line([(x * s, y * s) for x, y in (points + points[:1] if closed else points)],
                      fill=GOLD, width=weight, joint='curve')

        if name == 'display':
            draw.rounded_rectangle((3 * s, 5 * s, 21 * s, 17 * s), radius=1.6 * s, outline=GOLD, width=weight)
            stroke([(9, 20), (15, 20)])
            stroke([(12, 17), (12, 20)])
        elif name == 'layers':
            stroke([(12, 3), (21, 8), (12, 13), (3, 8)], closed=True)
            stroke([(3, 12), (12, 17), (21, 12)])
            stroke([(3, 16), (12, 21), (21, 16)])
        elif name == 'archive':
            draw.rounded_rectangle((3 * s, 6 * s, 21 * s, 20 * s), radius=1.6 * s, outline=GOLD, width=weight)
            stroke([(3, 10), (21, 10)])
            stroke([(10, 6), (10, 10)])
            stroke([(10, 14), (14, 14)])
        elif name == 'folder':
            stroke([(3, 18), (3, 6), (9, 6), (11, 9), (21, 9), (21, 18)], closed=True)
        self.icon_source = ImageTk.PhotoImage(image.resize((side, side), Image.Resampling.LANCZOS))
        return self.icon_source

    def invoke(self):
        if self.enabled:
            self.command()

    def hover(self, on):
        if self.enabled and self.focus_get() is not self:
            super().configure(highlightbackground=self.FOCUS if on else self.BORDER)

    def focus(self, on):
        super().configure(highlightbackground=self.FOCUS if on else self.BORDER)

    def configure(self, cnf=None, **kw):
        """`state` is the card's own: a disabled card dims and stops running its command.

        Tk frames have no state option, so the flag is kept here and only the colours change.
        """
        if 'state' in kw:
            self.enabled = str(kw.pop('state')) != 'disabled'
            self.heading.configure(fg=INK if self.enabled else '#798395')
            self.detail.configure(fg=MUTED if self.enabled else '#798395')
            kw['cursor'] = 'hand2' if self.enabled else 'arrow'
            kw['highlightbackground'] = self.BORDER
            kw['takefocus'] = 1 if self.enabled else 0
        return super().configure(cnf, **kw)
