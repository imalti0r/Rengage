"""Engage's setup window: a midnight-navy and antique-gold wizard on the inherited installer process.

Decisions stay in installer/guilogic.py and engage_setup/model.py; this file only draws. The shared left rail
(engage_setup/rail.py) carries the three stages and the interface language, the right column opens with a compact
strip of the cathedral artwork, and the form below it asks for one source of game files at a time: the merged XCI,
or the base game and the 2.0.0 update given separately. Setup runs the Engage pipeline as a subprocess and shows
its events.

Wording that the upstream catalog does not carry lives in TEXT below (English and Chinese). Every ttk
style is prefixed with "Setup" so a wizard opened from the launcher never restyles the launcher itself.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from installer.gui import App as BaseApp, fix_tcl_paths
from installer.guilogic import (DONE, FAILED, PENDING, RUNNING, SKIPPED, Model,
                                amount, default_game_language, load_texts)
from .i18n import LANGUAGES, load_language
from .model import Catalog as EngageCatalog, FIELDS, TEXT_ZH, Form, layout

try:
    from PIL import Image, ImageOps, ImageTk
except ImportError:   # without the launcher's picture library the banner keeps its wording on a plain surface
    Image = None

# The launcher's palette, so the setup window reads as the same product.
BG = '#091426'
PANEL = '#101f35'
FIELD = '#0d1a2c'
INK = '#eee9dd'
MUTED = '#a4afc0'
GOLD = '#ecc254'
GOLD_SOFT = '#c9a04a'
LINE = '#29384a'
ACTIVE = '#132238'
DANGER = '#e8a0a0'
GOOD = '#8ec07c'
WARN = '#e0b25c'
NOTICE_BG = '#2a2413'
NOTICE_FG = '#e8cf9a'

# Window wording the installer catalog does not carry. Keys are the English text ids used below.
TEXT = {
    'en': {
        'stage_files': 'Choose files',
        'install': 'Install',
        'ready': 'Done',
        'files': 'Game files',
        'merged': 'Merged XCI',
        'separate': 'Individual files',
        'destination': 'Install location',
        'extras': 'Optional extras (DLC)',
        'banner_title': 'Install Engage',
        'banner_note': 'First install: 20–60 min · 40 GiB free',
    },
    'zh-Hans': {
        'stage_files': '选择文件',
        'install': '安装',
        'ready': '完成',
        'files': '游戏文件',
        'merged': '合并 XCI',
        'separate': '分开提供',
        'destination': '安装位置',
        'extras': '可选内容（DLC）',
        'banner_title': '安装 Engage',
        'banner_note': '首次安装约需 20–60 分钟，请预留 40 GiB 空间。',
    },
}

# The three wizard stages, in the order the left rail numbers them.
RAIL_ROWS = (('form', 'stage_files'), ('run', 'install'), ('finish', 'ready'))

# Chinese for the catalog ids this window shows. model.py keeps only Engage-specific overrides over the
# English catalog, so the shared installer wording is filled in here instead of inheriting TotK's text.
ZH = {
    'ui.browse': '浏览…',
    'ui.dest': '安装文件夹',
    'ui.game_language': '游戏语言',
    'ui.pick_game': '选择本体游戏文件',
    'ui.pick_update': '选择 2.0.0 更新文件',
    'ui.pick_keys': '选择 prod.keys',
    'ui.pick_dest': '选择安装文件夹',
    'ui.type_game': '游戏文件（NSP、XCI）',
    'ui.type_nsp': 'NSP 文件',
    'ui.type_keys': '密钥文件（*.keys）',
    'ui.type_all': '所有文件',
    'ui.cancel': '取消',
    'ui.cancelling': '正在取消…',
    'ui.show_log': '显示日志',
    'ui.hide_log': '隐藏日志',
    'ui.close': '关闭',
    'ui.back': '返回',
    'ui.open_folder': '打开文件夹',
    'ui.running_install': '正在安装',
    'ui.running_resume': '正在继续之前的安装',
    'ui.running_update': '正在更新安装',
    'ui.state_started': '已开始',
    'ui.state_done': '完成',
    'ui.state_skipped': '跳过',
    'ui.state_pending': '等待中',
    'ui.state_running': '进行中',
    'ui.state_failed': '失败',
    'ui.result_ok': '游戏已就绪',
    'ui.result_failed': '安装失败',
    'ui.result_cancelled': '安装已取消',
    'ui.cancelled_text': '已完成的步骤会保留。用同一个文件夹重新运行安装器即可继续。',
    'ui.log_file': '日志文件：{path}',
    'ui.process_died': '安装意外停止（返回码 {code}）。',
    'ui.space_one': '{path} 需要 {need} GB 可用空间（当前 {free} GB）。',
    'ui.space_two': '{path} 需要 {need} GB 可用空间（当前 {free} GB）；{temp} 需要 {temp_need} GB（当前 {temp_free} GB）。',
    'ui.amount_bytes': '{done} / {total} GB',
    'ui.amount_chunks': '{done} / {total} 个分块',
    'ui.amount_objects': '{done} / {total} 个文件',
    'ui.amount_shaders': '{done} / {total} 个着色器',
    'ui.amount_other': '{done} / {total} {unit}',
    'ui.seconds': '{n} 秒',
    'step.check': '检查计算机与游戏文件',
    'step.extract': '提取游戏',
    'step.lift': '把游戏代码翻译为 C',
    'step.compile': '编译 Engage',
    'step.prepare': '检查并完成',
    'step.cleanup': '清理',
    'phase.check.host': '检查处理器和显卡',
    'phase.check.verify': '检查已安装的文件',
    'phase.check.verify_romfs': '检查已安装的游戏数据',
    'phase.check.inputs': '用密钥打开游戏文件',
    'phase.check.versions': '检查游戏版本',
    'phase.extract.copy': '复制游戏数据',
    'phase.extract.exefs': '提取游戏代码',
    'phase.extract.index': '校验游戏数据',
    'phase.extract.diagnose': '查找损坏的游戏文件',
    'phase.lift.discover': '查找函数',
    'phase.lift.emit': '写入 C 代码',
    'phase.cleanup.temp': '删除临时文件',
    'phase.cleanup.ini': '写入 engage.ini',
    'cleanup.ini_failed': '无法写入 engage.ini：{detail}',
    'check.inputs_needed': '需要游戏文件：请选择本体、2.0.0 更新和 prod.keys。',
    'check.update_is_base': '更新文件里是本体游戏。请选择 2.0.0 更新 NSP。',
}

# The shared English catalog carries the same TotK wording in the few messages this window shows.
EN = {
    'phase.cleanup.ini': 'Writing engage.ini',
    'cleanup.ini_failed': 'engage.ini cannot be written: {detail}',
    'check.inputs_needed': 'The game files are needed: choose the base game, the 2.0.0 update and prod.keys.',
    'check.update_is_base': 'The update file holds a base game. Choose the 2.0.0 update NSP.',
}


# The shared catalog's Chinese is the inherited TotK text. It is used as a fallback for the common messages this
# window shows, minus the entries that name the other game, so no TotK wording reaches an Engage window.
TOTK_WORDING = ('王国之泪', '塞尔达', 'Tears of the Kingdom', 'TotK', 'totk')


def chinese_fallback():
    """The shared installer's Chinese text without the entries that speak about TotK."""
    return {id: text for id, text in load_texts('zh-Hans').items()
            if not any(name in text for name in TOTK_WORDING)}


class Catalog(EngageCatalog):
    """The Engage catalog plus the shared installer wording this window shows in Chinese."""

    def set_language(self, lang):
        super().set_language(lang)
        self.texts.update(EN)
        if lang == 'zh-Hans':
            # model.py merges its own Chinese over the English catalog only, so the common messages would stay
            # English. The filtered shared Chinese fills them; English remains the last resort for anything it
            # lacks, and the ids this window owns win over both.
            self.texts = {**self.texts, **chinese_fallback(), **TEXT_ZH, **ZH}


class App(BaseApp):
    catalog_type = Catalog
    ui_languages = ()
    icon_name = 'engage-setup.ico'
    STAGES = tuple(key for key, _ in RAIL_ROWS)
    RUN_GLYPH = {PENDING: '\u25cb', RUNNING: '\u25b6', DONE: '\u2714', SKIPPED: '\u2013', FAILED: '\u2716'}
    RUN_COLOR = {PENDING: MUTED, RUNNING: GOLD, DONE: GOOD, SKIPPED: '#6b7a8c', FAILED: DANGER}

    def __init__(self, root, ui_lang, layout, run_args=None):
        self.root, self.layout = root, layout
        self.ui_lang = ui_lang if ui_lang in TEXT else 'en'
        self.cat = self.catalog_type(ui_lang)
        self.model = Model()
        self.process = None
        self.closing = False
        self.run_args = run_args or {}   # extra CLI options for tests: temp, verify
        self.log_entries = []            # events and raw lines of the run, rendered by render_log
        self.bound = []                  # (widget, option, id, params) retranslated on a language switch
        self.chrome = []                 # (widget, key) wording from TEXT above
        self.card_heads = []
        self.extras_open = False
        self.log_open = False
        self.screen = None
        self.fitted = None               # the (width, height) fit last gave the window
        self.scroll_shown = True
        self.source_mode = 'merged'      # which file route the form shows: the merged XCI, or separate files
        # The wizard is often a Toplevel of the launcher, whose DPI factor is not inherited.
        from .dpi import dpi as monitor_dpi
        factor = getattr(root, '_engage_dpi_factor', None) or monitor_dpi() / 96.0
        self.dpi = factor or 1.0
        self.wrap = self.px(660)         # text wraps at the design width scaled for this display
        self.vars = {n: tk.StringVar() for n in ('base', 'update', 'keys', 'dest')}
        self.vars['lang'] = tk.StringVar()
        self.ui_var = tk.StringVar(value=self.cat.lang)
        self.lang_code = default_game_language(ui_lang)
        self.lang_touched = False

        root.title(self.cat('ui.title'))
        root.configure(bg=BG)
        icon = layout.runtime / self.icon_name
        png = layout.runtime / 'totk.png'   # Tk loads no .ico off Windows
        if os.name == 'nt' and icon.is_file():
            root.iconbitmap(default=str(icon))
        elif png.is_file():
            self.icon = tk.PhotoImage(file=str(png))
            root.iconphoto(True, self.icon)
        root.protocol('WM_DELETE_WINDOW', self.on_close)
        self.ui_font = self.load_font()
        self.mono_font = 'Consolas' if os.name == 'nt' else 'DejaVu Sans Mono'
        self.configure_styles()
        # The rail comes before the footer and the scroller: pack gives the fixed rows their height first, so the
        # scrolling body absorbs whatever the display leaves.
        self.build_rail()
        self.main = ttk.Frame(self.root, style='SetupBg.TFrame')
        self.main.pack(side='left', fill='both', expand=True)
        self.build_banner()
        self.build_footer()
        self.build_scroller()
        self.frames = {'form': self.build_form(), 'run': self.build_run(), 'finish': self.build_finish()}
        self.vars['lang'].set(self.lang_label(self.lang_code))
        self.vars['dest'].trace_add('write', lambda *_: self.refresh_form())
        self.show('form')


    # ---- drawing helpers ------------------------------------------------------------------------------------------

    def px(self, value):
        """A design pixel size scaled for this monitor, so a 150 % display keeps the layout."""
        return int(round(value * self.dpi))

    def t(self, key):
        return TEXT.get(self.ui_lang, TEXT['en']).get(key) or TEXT['en'].get(key, key)

    def load_font(self):
        try:
            from .launcher_typography import load_ui_font
            return load_ui_font(self.layout.runtime)
        except (ImportError, OSError, RuntimeError):
            return 'Segoe UI' if os.name == 'nt' else 'DejaVu Sans'

    def configure_styles(self):
        """Prefixed styles only: the launcher shares this Tk style database."""
        style = ttk.Style(self.root)
        try:
            if style.theme_use() != 'clam':
                style.theme_use('clam')
        except tk.TclError:
            pass
        f, p = self.ui_font, self.px
        style.configure('SetupBg.TFrame', background=BG)
        style.configure('SetupFooter.TFrame', background=BG)
        style.configure('SetupLabel.TLabel', background=BG, foreground=INK, font=(f, 11))
        style.configure('SetupMuted.TLabel', background=BG, foreground=MUTED, font=(f, 10))
        style.configure('SetupRunHeading.TLabel', background=BG, foreground=INK, font=(f, 15, 'bold'))
        style.configure('SetupFinishTitle.TLabel', background=BG, foreground=GOLD, font=(f, 20, 'bold'))
        style.configure('SetupCardLabel.TLabel', background=PANEL, foreground=INK, font=(f, 10))
        style.configure('SetupCardMuted.TLabel', background=PANEL, foreground=MUTED, font=(f, 10))
        style.configure('SetupSection.TLabel', background=PANEL, foreground=GOLD, font=(f, 12, 'bold'))
        style.configure('SetupHint.TLabel', background=PANEL, foreground=GOLD_SOFT, font=(f, 10))
        style.configure('SetupNotice.TLabel', background=NOTICE_BG, foreground=NOTICE_FG,
                        font=(f, 10), padding=p(10))
        style.configure('SetupError.TLabel', background=BG, foreground=DANGER, font=(f, 10))
        style.configure('SetupWarn.TLabel', background=BG, foreground=WARN, font=(f, 10))
        style.configure('Setup.TEntry', fieldbackground=FIELD, foreground=INK, insertcolor=INK,
                        bordercolor=LINE, lightcolor=LINE, darkcolor=LINE, padding=p(6), font=(f, 10))
        style.map('Setup.TEntry',
                  bordercolor=[('focus', GOLD_SOFT)], lightcolor=[('focus', GOLD_SOFT)],
                  darkcolor=[('focus', GOLD_SOFT)])
        style.configure('Setup.TCombobox', fieldbackground=FIELD, background=PANEL, foreground=INK,
                        arrowcolor=MUTED, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE,
                        padding=p(4), font=(f, 10))
        style.map('Setup.TCombobox', fieldbackground=[('readonly', FIELD)],
                  foreground=[('readonly', INK), ('disabled', MUTED)])
        style.configure('Setup.TButton', background=PANEL, foreground=INK, bordercolor=LINE,
                        lightcolor=PANEL, darkcolor=PANEL, padding=(p(14), p(8)), font=(f, 10))
        style.map('Setup.TButton', background=[('active', '#1b2f4a')],
                  foreground=[('disabled', '#5d6879')])
        style.configure('SetupCardButton.TButton', background=PANEL, foreground=INK, bordercolor='#31415a',
                        lightcolor=PANEL, darkcolor=PANEL, padding=(p(12), p(6)), font=(f, 10))
        style.map('SetupCardButton.TButton', background=[('active', '#1b2f4a')],
                  foreground=[('disabled', '#5d6879')])
        style.configure('SetupPrimary.TButton', background=GOLD, foreground='#10131a', bordercolor=GOLD_SOFT,
                        lightcolor=GOLD, darkcolor=GOLD_SOFT, padding=(p(22), p(10)), font=(f, 11, 'bold'))
        style.map('SetupPrimary.TButton', background=[('active', '#f6d97e'), ('disabled', '#3a4252')],
                  foreground=[('disabled', '#7c8494')])
        style.configure('SetupGhost.TButton', background=BG, foreground=MUTED, bordercolor=LINE,
                        lightcolor=BG, darkcolor=BG, padding=(p(12), p(7)), font=(f, 10))
        style.map('SetupGhost.TButton', background=[('active', PANEL)], foreground=[('active', INK)])
        style.configure('SetupLink.TButton', background=PANEL, foreground=GOLD, borderwidth=0,
                        padding=(0, p(4)), font=(f, 10), lightcolor=PANEL, darkcolor=PANEL)
        style.map('SetupLink.TButton', background=[('active', PANEL)], foreground=[('active', '#ffe09a')])
        style.configure('Setup.Horizontal.TProgressbar', troughcolor=FIELD, background=GOLD,
                        bordercolor=LINE, lightcolor=GOLD, darkcolor=GOLD_SOFT, thickness=p(10))
        style.configure('Setup.Vertical.TScrollbar', background=PANEL, troughcolor=BG, bordercolor=BG,
                        arrowcolor=MUTED, lightcolor=PANEL, darkcolor=PANEL, width=p(10))
        style.map('Setup.Vertical.TScrollbar', background=[('active', '#1b2f4a')])

    # ---- rail, banner, footer and scrolling body -------------------------------------------------------------------

    def rail_rows(self):
        """The three stage rows the rail numbers: (key, label, badge)."""
        return [(key, self.t(label), None) for key, label in RAIL_ROWS]

    def make_rail(self):
        """The shared rail from engage_setup/rail.py; it is part of the window, not an optional extra."""
        from .rail import Rail
        return Rail(self.root, self.dpi, str(self.layout.release), LANGUAGES.get(self.ui_lang, 'English'),
                    self.pick_language, self.rail_rows())

    def build_rail(self):
        """The full-height left rail. It is packed before the footer and the body, so it keeps the whole window."""
        self.rail = self.make_rail()
        self.mount_rail()

    def mount_rail(self, before=None):
        """Keep the rail first: whatever it packed itself, it takes the left edge before the main column."""
        if self.rail.winfo_manager() == 'pack':
            if before is not None:
                self.rail.pack_configure(before=before)
            return
        options = {'side': 'left', 'fill': 'y'}
        if before is not None:
            options['before'] = before
        self.rail.pack(**options)

    def rebuild_rail(self):
        """A new interface language is written into the rail's own rows, so the rail is drawn again in it."""
        self.rail.destroy()
        self.rail = self.make_rail()
        # The rail packs itself; a language switch must still leave it left of the main column.
        self.mount_rail(self.main)
        self.update_stage()

    def pick_language(self, code=None):
        """The rail's language row: the wizard's own wording, separate from the game language in the form.

        A rail that passes a language code switches straight to it; a rail that calls this with no argument opens
        the small menu of interface languages.
        """
        if code in LANGUAGES:
            return self.change_language(code)
        menu = tk.Menu(self.root, tearoff=False, bg=PANEL, fg=INK, activebackground=ACTIVE,
                       activeforeground=INK, borderwidth=0)
        for name, label in LANGUAGES.items():
            menu.add_command(label=label, command=lambda c=name: self.change_language(c))
        button = getattr(self.rail, 'language_button', None) or self.rail
        x, y = button.winfo_rootx(), button.winfo_rooty() + button.winfo_height()
        menu.tk_popup(x, y)

    def change_language(self, wanted):
        """Switch the wizard's wording and draw the rail again in it."""
        if wanted == self.ui_lang:
            return
        self.ui_var.set(wanted)
        self.switch_language()

    def build_banner(self):
        """A compact strip of the cathedral above the form: the title and the time and space it needs."""
        self.banner = Banner(self.main, self)
        self.banner.pack(side='top', fill='x')

    def build_footer(self):
        self.footer = ttk.Frame(self.main, style='SetupFooter.TFrame', padding=(self.px(24), self.px(10)))
        self.footer.pack(side='bottom', fill='x')
        tk.Frame(self.main, bg=LINE, height=1).pack(side='bottom', fill='x')
        self.footer_left = ttk.Frame(self.footer, style='SetupFooter.TFrame')
        self.footer_left.pack(side='left')
        self.footer_right = ttk.Frame(self.footer, style='SetupFooter.TFrame')
        self.footer_right.pack(side='right')
        self.start_button = self.button(self.footer_right, 'ui.start', self.start, style='SetupPrimary.TButton')
        self.cancel_button = self.button(self.footer_right, 'ui.cancel', self.cancel, style='Setup.TButton')
        self.log_toggle = self.button(self.footer_right, 'ui.show_log', self.toggle_log, style='SetupGhost.TButton')
        self.back_button = self.button(self.footer_left, 'ui.back', self.go_back, style='Setup.TButton')
        self.open_button = self.button(self.footer_right, 'ui.open_folder', self.open_folder, style='Setup.TButton')
        self.close_button = self.button(self.footer_right, 'ui.close', self.on_close, style='SetupGhost.TButton')
        self.play_button = self.button(self.footer_right, 'ui.play', self.play, style='SetupPrimary.TButton')

    def go_back(self):
        if self.screen == 'form':
            self.on_close()
        else:
            self.show('form')

    def build_scroller(self):
        """The body scrolls when the display is shorter than the content."""
        self.scroller = ttk.Frame(self.main, style='SetupBg.TFrame')
        self.scroller.pack(fill='both', expand=True)
        self.canvas = tk.Canvas(self.scroller, bg=BG, highlightthickness=0, bd=0,
                                width=self.px(600), height=self.px(300))
        self.canvas.pack(side='left', fill='both', expand=True)
        self.scrollbar = ttk.Scrollbar(self.scroller, orient='vertical', command=self.canvas.yview,
                                       style='Setup.Vertical.TScrollbar')
        self.scrollbar.pack(side='right', fill='y')
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.body = ttk.Frame(self.canvas, style='SetupBg.TFrame',
                              padding=(self.px(24), self.px(14), self.px(24), self.px(14)))
        self.body_window = self.canvas.create_window((0, 0), window=self.body, anchor='nw')
        self.body.bind('<Configure>', self.sync_scroll)
        self.canvas.bind('<Configure>', self.on_canvas_resize)
        self.root.bind('<MouseWheel>', self.on_wheel)

    def on_canvas_resize(self, event):
        self.canvas.itemconfigure(self.body_window, width=event.width)
        self.sync_scroll()

    def sync_scroll(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox('all'))
        needed = self.body.winfo_reqheight() > self.canvas.winfo_height() + 1
        if needed != bool(self.scrollbar.winfo_manager()):
            self.scroll_shown = needed
            if needed:
                self.scrollbar.pack(side='right', fill='y')
            else:
                self.scrollbar.pack_forget()

    def on_wheel(self, event):
        widget = event.widget
        while widget is not None:   # the log has its own scrolling
            if widget is self.log or widget is self.log_frame:
                return
            widget = getattr(widget, 'master', None)
        if self.body.winfo_reqheight() <= self.canvas.winfo_height():
            return
        self.canvas.yview_scroll(-1 if event.delta > 0 else 1, 'units')

    # ---- cards and rows -------------------------------------------------------------------------------------------

    def card(self, parent, key):
        """A bordered panel with a gold-barred heading; returns its inner frame."""
        outer = tk.Frame(parent, bg=LINE)
        outer.pack(fill='x', pady=(0, self.px(12)))
        inner = tk.Frame(outer, bg=PANEL, padx=self.px(16), pady=self.px(12))
        inner.pack(fill='both', expand=True, padx=1, pady=1)
        head_row = tk.Frame(inner, bg=PANEL)
        head_row.pack(fill='x', pady=(0, self.px(8)))
        tk.Frame(head_row, bg=GOLD, width=self.px(3)).pack(side='left', fill='y')
        head = ttk.Label(head_row, text=self.t(key), style='SetupSection.TLabel')
        head.pack(side='left', padx=(self.px(8), 0))
        self.card_heads.append((head, key))
        return inner

    def card_grid(self, parent):
        grid = tk.Frame(parent, bg=PANEL)
        grid.pack(fill='x')
        grid.columnconfigure(1, weight=1)
        return grid

    def card_row(self, grid, row, label_id, name, pick_id):
        """One labelled row: the name, its field and a Browse button, all aligned in the same grid columns."""
        label = self.label(grid, label_id, style='SetupCardLabel.TLabel')
        label.grid(row=row, column=0, sticky='w', padx=(0, self.px(12)), pady=self.px(3))
        entry = ttk.Entry(grid, textvariable=self.vars[name], style='Setup.TEntry', font=(self.ui_font, 10))
        entry.grid(row=row, column=1, sticky='ew', pady=self.px(3))
        browse = self.button(grid, 'ui.browse', lambda n=name, p=pick_id: self.pick_file(n, p),
                             style='SetupCardButton.TButton')
        browse.grid(row=row, column=2, padx=(self.px(8), 0), pady=self.px(3))
        self.form_rows[name] = label
        return label, entry, browse

    def divider(self, parent, top=10, bottom=10):
        tk.Frame(parent, bg=LINE, height=1).pack(fill='x', pady=(self.px(top), self.px(bottom)))

    def notice(self, parent):
        widget = ttk.Label(parent, style='SetupNotice.TLabel', wraplength=self.wrap, justify='left')
        self.bind_text(widget, 'text', 'ui.notice')
        return widget

    # ---- screens --------------------------------------------------------------------------------------------------

    def show(self, name):
        for frame in self.frames.values():
            frame.pack_forget()
        self.frames[name].pack(fill='both', expand=True)
        self.screen = name
        self.canvas.yview_moveto(0)
        self.update_actions()
        self.update_stage()
        self.fit()

    def update_actions(self):
        """The footer's actions per screen: Back on the left, the strong action on the right."""
        for widget in (self.start_button, self.cancel_button, self.log_toggle, self.back_button,
                       self.open_button, self.close_button, self.play_button):
            widget.pack_forget()
        left, right = {
            'form': ([self.back_button], [self.start_button]),
            'run': ([self.log_toggle], [self.cancel_button]),
            'finish': ([self.back_button], [self.close_button, self.open_button, self.play_button]),
        }[self.screen]
        for widget in left:
            widget.pack(side='left')
        for widget in right:
            widget.pack(side='right', padx=(self.px(8), 0))

    def update_stage(self):
        """Light the rail row of the screen on show; the rail marks every earlier row as done itself."""
        index = {'form': 0, 'run': 1, 'finish': 2}.get(self.screen, 0)
        items = getattr(getattr(self, 'rail', None), 'items', None) or {}
        for position, (key, _label) in enumerate(RAIL_ROWS):
            item = items.get(key)
            if item is not None:
                item.set_active(position == index)

    def fit(self):
        """The prototype's 1120x710 window, clamped to the display; the body scrolls only when it is too short."""
        self.root.update_idletasks()
        width = min(self.px(1120), int(self.root.winfo_screenwidth() * 0.92))
        height = min(self.px(710), int(self.root.winfo_screenheight() * 0.88))
        if (width, height) == self.fitted:   # refresh_run calls it on every poll: leave the window alone
            return
        self.fitted = (width, height)
        self.root.minsize(min(self.px(980), width), min(self.px(650), height))
        self.root.geometry(f'{width}x{height}')
        self.sync_scroll()

    def switch_language(self):
        previous = self.ui_lang
        self.ui_lang = self.ui_var.get() if self.ui_var.get() in TEXT else 'en'
        super().switch_language()
        if self.ui_lang != previous:
            self.rebuild_rail()

    def retext(self):
        super().retext()
        for widget, key in self.chrome + self.card_heads:
            widget.configure(text=self.t(key))
        if hasattr(self, 'extras_toggle'):
            self.extras_toggle.configure(text=self.extras_label())
        if hasattr(self, 'banner'):
            self.banner.retext()
        if self.screen:
            self.update_actions()

    # ---- form -----------------------------------------------------------------------------------------------------

    def show_error(self, text):
        """Show a problem above the fields; an empty message takes no room at all."""
        self.form_error.configure(text=text)
        if text.strip():
            if not self.form_error.winfo_manager():
                self.form_error.pack(anchor='w', pady=(0, self.px(8)), before=self.form_card_outer)
        elif self.form_error.winfo_manager():
            self.form_error.pack_forget()

    def build_form(self):
        for name in FIELDS[3:]:
            self.vars[name] = tk.StringVar()
        self.form_rows = {}
        frame = ttk.Frame(self.body, style='SetupBg.TFrame')
        # First in the body: a problem is read before the fields and never sits below the fold.
        self.form_error = ttk.Label(frame, style='SetupError.TLabel', wraplength=self.wrap, justify='left')

        self.form_card = files = self.card(frame, 'files')
        self.form_card_outer = files.master
        self.build_segments(files)
        # One column of aligned rows. The merged XCI and the separate base game and update share the same grid, so
        # switching between the two routes neither moves the rows below them nor loses what was typed.
        grid = self.card_grid(files)
        self.source_rows = {
            'xci': self.card_row(grid, 0, 'ui.xci', 'xci', 'ui.pick_xci'),
            'base': self.card_row(grid, 1, 'ui.base', 'base', 'ui.pick_game'),
            'update': self.card_row(grid, 2, 'ui.update', 'update', 'ui.pick_update'),
        }
        self.card_row(grid, 3, 'ui.keys', 'keys', 'ui.pick_keys')
        self.card_row(grid, 4, 'ui.firmware', 'firmware', 'ui.firmware')
        self.card_row(grid, 5, 'ui.dest', 'dest', 'ui.pick_dest')
        self.vars['xci'].trace_add('write', lambda *_: self.refresh_form())
        for name in ('base', 'update'):
            self.vars[name].trace_add('write', lambda *_: self.refresh_form())

        self.divider(files, top=12, bottom=8)
        lang_row = tk.Frame(files, bg=PANEL)
        lang_row.pack(fill='x')
        lang_row.columnconfigure(1, weight=1)
        self.label(lang_row, 'ui.game_language', style='SetupCardLabel.TLabel').grid(
            row=0, column=0, sticky='w', padx=(0, self.px(12)))
        self.lang_box = ttk.Combobox(lang_row, textvariable=self.vars['lang'], state='readonly', width=24,
                                     style='Setup.TCombobox', font=(self.ui_font, 10))
        self.lang_box.grid(row=0, column=1, sticky='w')
        self.lang_box.bind('<<ComboboxSelected>>', lambda _e: setattr(self, 'lang_touched', True))
        self.fill_languages()
        self.update_hint = ttk.Label(files, style='SetupHint.TLabel',
                                     wraplength=self.wrap - self.px(40), justify='left')
        self.update_hint.pack(anchor='w', pady=(self.px(6), 0))

        self.divider(files, top=12, bottom=6)
        self.extras_toggle = ttk.Button(files, style='SetupLink.TButton', command=self.toggle_extras)
        self.extras_toggle.configure(text=self.extras_label())
        self.extras_toggle.pack(anchor='w', pady=(0, self.px(6)))
        self.extras_body = tk.Frame(files, bg=PANEL)
        grid = self.card_grid(self.extras_body)
        for row, name in enumerate(n for n in FIELDS[4:] if n != 'xci'):
            self.card_row(grid, row, 'ui.' + name, name, 'ui.' + name)
        self.set_source_mode(self.source_mode)
        return frame

    def build_segments(self, parent):
        """The two source routes as one segmented control: the active one is struck in gold."""
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill='x', pady=(0, self.px(10)))
        self.segment_buttons = {}
        for mode, key in (('merged', 'merged'), ('separate', 'separate')):
            button = tk.Button(row, command=lambda m=mode: self.set_source_mode(m), relief='flat', bd=0,
                               highlightthickness=0, padx=self.px(20), pady=self.px(6),
                               font=(self.ui_font, 10), cursor='hand2')
            button.pack(side='left', padx=(0, self.px(4)))
            self.chrome.append((button, key))
            self.segment_buttons[mode] = button

    def set_source_mode(self, mode):
        """Show one source route. The other route's fields keep their values and are simply not submitted."""
        self.source_mode = 'merged' if mode == 'merged' else 'separate'
        for name, button in self.segment_buttons.items():
            active = name == self.source_mode
            button.configure(text=self.t(name), bg=GOLD if active else FIELD,
                             fg='#10131a' if active else MUTED, activebackground=GOLD if active else ACTIVE,
                             activeforeground='#10131a' if active else INK,
                             font=(self.ui_font, 10, 'bold' if active else 'normal'))
        for name in ('xci', 'base', 'update'):
            widgets = self.source_rows.get(name)
            if not widgets:
                continue
            shown = (name == 'xci') == (self.source_mode == 'merged')
            for widget in widgets:
                widget.grid() if shown else widget.grid_remove()
        self.refresh_form()

    def extras_label(self):
        arrow = '\u25be' if self.extras_open else '\u25b8'
        return f'{arrow}  {self.t("extras")}'

    def toggle_extras(self):
        self.extras_open = not self.extras_open
        if self.extras_open:
            self.extras_body.pack(fill='x', pady=(0, self.px(8)), after=self.extras_toggle)
        else:
            self.extras_body.pack_forget()
        self.extras_toggle.configure(text=self.extras_label())
        self.fit()
        if self.extras_open:   # the panel sits at the end of a long form: bring it into view
            self.root.after_idle(lambda: self.canvas.yview_moveto(1.0))

    def form(self):
        """The form as it will be submitted: the route on screen only, never the hidden one as well.

        The source route is what the player selected with the segmented control. A path typed or left in the hidden
        route is kept for when that route is shown again, but it never reaches the pipeline.
        """
        values = {name: self.vars[name].get() for name in (*FIELDS, 'dest')}
        for name in ('base', 'update') if self.source_mode == 'merged' else ('xci',):
            values[name] = ''
        return Form(**values, lang=self.selected_lang())

    def refresh_form(self):
        super().refresh_form()
        form = self.form()
        update = form.finished()
        if update:
            self.update_hint.configure(text=self.cat('ui.update_ready'))
        elif form.xci.strip():
            self.update_hint.configure(text=self.cat('ui.xci_note'))
        else:
            self.update_hint.configure(text='')
        self.start_button.configure(text=self.cat('ui.update_start' if update else 'ui.start'))

    def start(self):
        """Validate before starting: a problem is shown above the fields, on screen, and no process runs."""
        form = self.form()
        problems = self.source_problems(form)
        if problems:
            self.show_error(' '.join(self.cat(p) for p in problems))
            self.canvas.yview_moveto(0)
            self.fit()
            return
        self.show_error('')
        super().start()

    def source_problems(self, form):
        """The form's problems with the merged route's empty state reported as the one XCI it needs.

        The merged route submits no base or update path, so the form sees both as missing. The player sees the
        single field they left empty instead. A finished installation, a file that does not exist and every other
        check pass through unchanged.
        """
        found = form.problems()
        if self.source_mode != 'merged':
            return found
        asked = {'ui.need_base', 'ui.need_update'}
        if not asked & set(found):
            return found
        problems, reported = [], False
        for id in found:
            if id in asked:
                if not reported:   # where the first of the two would be read
                    problems.append('ui.need_xci')
                    reported = True
                continue
            problems.append(id)
        return problems

    def pick_file(self, name, pick_id):
        if name == 'dest':
            return self.pick_dest()
        if name == 'firmware':
            path = filedialog.askdirectory(parent=self.root, title='Choose the extracted firmware NCA folder')
        elif name == 'title_keys':
            path = filedialog.askopenfilename(parent=self.root, title='Choose title.keys', filetypes=[('Keys', '*.keys')])
        else:
            return super().pick_file(name, pick_id)
        if path:
            self.vars[name].set(os.path.normpath(path))

    # ---- run ------------------------------------------------------------------------------------------------------

    def build_run(self):
        frame = ttk.Frame(self.body, style='SetupBg.TFrame')
        self.run_header = ttk.Label(frame, style='SetupRunHeading.TLabel')
        self.run_header.pack(anchor='w')
        outer = tk.Frame(frame, bg=LINE)
        outer.pack(fill='x', pady=(self.px(10), self.px(12)))
        self.steps_box = tk.Frame(outer, bg=PANEL, padx=self.px(16), pady=self.px(12))
        self.steps_box.pack(fill='both', expand=True, padx=1, pady=1)
        self.step_rows = {}
        self.phase_label = ttk.Label(frame, style='SetupLabel.TLabel', wraplength=self.wrap, justify='left')
        self.phase_label.pack(anchor='w')
        self.bar = ttk.Progressbar(frame, mode='determinate', maximum=1000,
                                   style='Setup.Horizontal.TProgressbar')
        self.bar.pack(fill='x', pady=(self.px(6), self.px(8)))
        self.space_label = ttk.Label(frame, style='SetupMuted.TLabel', wraplength=self.wrap, justify='left')
        self.space_label.pack(anchor='w')
        self.warn_label = ttk.Label(frame, style='SetupWarn.TLabel', wraplength=self.wrap, justify='left')
        self.warn_label.pack(anchor='w', pady=(self.px(4), 0))
        self.log_frame = tk.Frame(frame, bg=LINE)
        inner = tk.Frame(self.log_frame, bg=FIELD)
        inner.pack(fill='both', expand=True, padx=1, pady=1)
        self.log = tk.Text(inner, height=10, wrap='word', state='disabled', font=(self.mono_font, 9),
                           bg=FIELD, fg='#c9d3e0', insertbackground=INK, relief='flat', bd=0,
                           highlightthickness=0, padx=self.px(8), pady=self.px(6))
        scroll = ttk.Scrollbar(inner, command=self.log.yview, style='Setup.Vertical.TScrollbar')
        self.log.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.log.pack(side='left', fill='both', expand=True)
        return frame

    def build_step_rows(self, steps):
        for widget in self.steps_box.winfo_children():
            widget.destroy()
        self.step_rows = {}
        for step in steps:
            row = tk.Frame(self.steps_box, bg=PANEL)
            row.pack(fill='x', pady=self.px(1))
            glyph = ttk.Label(row, width=3, style='SetupCardLabel.TLabel')
            glyph.pack(side='left')
            name = ttk.Label(row, style='SetupCardLabel.TLabel')
            name.pack(side='left')
            self.step_rows[step] = (glyph, name)

    def refresh_run(self):
        model = self.model
        for step, (glyph, name) in self.step_rows.items():
            state = model.states.get(step, PENDING)
            glyph.configure(text=self.RUN_GLYPH[state], foreground=self.RUN_COLOR[state])
            name.configure(text=self.cat('step.' + step) + (f'  ({self.cat("ui.state_" + state)})'
                                                           if state in (SKIPPED, FAILED) else ''),
                           font=(self.ui_font, 10, 'bold') if state == RUNNING else (self.ui_font, 10),
                           foreground=INK if state in (RUNNING, DONE, FAILED) else MUTED)
        mode = model.mode or 'install'
        self.run_header.configure(text=self.cat('ui.running_' + mode if mode in ('install', 'resume', 'update')
                                                else 'ui.running_install'))
        if model.current and model.phase:
            text = self.cat(f'phase.{model.current}.{model.phase}')
            if model.total:
                text += '  ' + amount(self.cat, model.done, model.total, model.unit)
        elif model.current:
            text = self.cat('step.' + model.current)
        else:
            text = ''
        self.phase_label.configure(text=text)
        fraction = model.fraction()
        if fraction is None:
            if str(self.bar.cget('mode')) != 'indeterminate':
                self.bar.configure(mode='indeterminate')
                self.bar.start(15)
        else:
            if str(self.bar.cget('mode')) == 'indeterminate':
                self.bar.stop()
                self.bar.configure(mode='determinate')
            self.bar.configure(value=fraction * 1000)
        self.space_label.configure(text=model.need_text(self.cat))
        self.warn_label.configure(text='\n'.join(self.cat(i, **p) for i, p in model.warnings))
        self.fit()   # new step rows and warnings make the screen taller

    # ---- finish ---------------------------------------------------------------------------------------------------

    def build_finish(self):
        frame = ttk.Frame(self.body, style='SetupBg.TFrame')
        self.finish_title = ttk.Label(frame, style='SetupFinishTitle.TLabel', wraplength=self.wrap, justify='left')
        self.finish_title.pack(anchor='w')
        self.finish_text = ttk.Label(frame, style='SetupLabel.TLabel', wraplength=self.wrap, justify='left')
        self.finish_text.pack(anchor='w', pady=(self.px(10), self.px(14)))
        outer = tk.Frame(frame, bg=LINE)
        outer.pack(fill='x', pady=(0, self.px(12)))
        self.finish_steps = tk.Frame(outer, bg=PANEL, padx=self.px(16), pady=self.px(12))
        self.finish_steps.pack(fill='both', expand=True, padx=1, pady=1)
        self.finish_notice = self.notice(frame)
        self.finish_notice.pack(fill='x', pady=(self.px(8), 0))
        return frame

    def refresh_finish(self):
        model = self.model
        result = model.result or 'ok'
        self.finish_title.configure(text=self.cat('ui.result_' + result),
                                    foreground=GOLD if result == 'ok' else DANGER)
        if result == 'ok':
            text = self.cat('ui.done_text', dest=model.dest)
        elif result == 'cancelled':
            text = self.cat('ui.cancelled_text')
        else:
            error = model.error or ('ui.process_died', {'code': model.exit_code}, None)
            text = self.cat(error[0], **error[1])
            if model.log_path:
                text += '\n\n' + self.cat('ui.log_file', path=model.log_path)
        self.finish_text.configure(text=text)
        for widget in self.finish_steps.winfo_children():
            widget.destroy()
        for step in model.steps:
            state = model.states.get(step, PENDING)
            ttk.Label(self.finish_steps, text=f'{self.RUN_GLYPH[state]}  {self.cat("step." + step)}',
                      style='SetupCardLabel.TLabel',
                      foreground=self.RUN_COLOR[state]).pack(anchor='w', pady=self.px(1))
        if result == 'ok':
            self.open_button.state(['!disabled'])
        else:
            from pathlib import Path
            self.open_button.state(['disabled' if not Path(model.dest or '.').is_dir() else '!disabled'])
        self.play_button.configure(state='normal' if model.result == 'ok' else 'disabled')
        if model.result == 'ok' and not self.layout.dev and not getattr(self, 'handoff_scheduled', False):
            self.handoff_scheduled = True
            self.root.after_idle(self.open_installed_launcher)

    # ---- handoff --------------------------------------------------------------------------------------------------

    def open_installed_launcher(self):
        try:
            from .installed_launcher import open_installed
            open_installed(self.model.dest)
        except OSError as error:
            messagebox.showerror('Launcher could not start',
                'Setup finished. Open Rengage-Launcher.exe in your game folder.\n\n' + str(error), parent=self.root)
            return
        getattr(self, 'on_installed', self.root.destroy)()

    def play(self):
        from pathlib import Path
        dest = Path(self.model.dest)
        try:
            from .launcher import launch_game
            launch_game(dest)
        except OSError as error:
            messagebox.showerror('Engage could not start', str(error), parent=self.root)


class Banner(tk.Canvas):
    """The compact cathedral strip above the form: artwork on the right, the title and its note on the left.

    The picture is cropped from the launcher's own artwork and shaded towards the left edge, so the words sit on a
    navy surface that blends into the window instead of on a hard rectangle.
    """

    HEIGHT = 104   # design pixels; the strip stays short so the whole form fits without scrolling

    def __init__(self, parent, app):
        self.app = app
        super().__init__(parent, bg=BG, highlightthickness=0, bd=0, height=app.px(self.HEIGHT))
        self._key = None
        self.photo = None
        self.scene = self.load_art()
        self.bind('<Configure>', lambda _e: self.draw())

    def load_art(self):
        if Image is None:
            return None
        art = Path(__file__).with_name('art') / 'cathedral.jpg'
        try:
            with Image.open(art) as image:
                return image.convert('RGB')
        except OSError:
            return None

    def image(self, width, height):
        """The artwork at this size, cropped to the right and darkened towards the left."""
        if self.scene is None:
            return None
        key = (width, height)
        if key == self._key:
            return self.photo
        scene = ImageOps.fit(self.scene, (width, height), Image.Resampling.LANCZOS,
                             centering=(.66, .34)).convert('RGBA')
        band = max(2, int(width * .72))
        column = Image.new('L', (band, 1))
        pixels = column.load()
        for x in range(band):
            pixels[x, 0] = int(255 * max(0.0, 1.0 - x / (band - 1)) ** 1.5)
        mask = Image.new('L', (width, height), 0)
        mask.paste(column.resize((band, height), Image.Resampling.BILINEAR), (0, 0))
        shade = Image.new('RGBA', (width, height), rgb(BG) + (255,))
        self.photo, self._key = ImageTk.PhotoImage(Image.composite(shade, scene, mask)), key
        return self.photo

    def draw(self):
        width, height = self.winfo_width(), self.winfo_height()
        if width < 2 or height < 2:
            return
        self.delete('all')
        photo = self.image(width, height)
        if photo is not None:
            self.background = photo
            self.create_image(0, 0, image=photo, anchor='nw')
        px = self.app.px
        left = px(36)   # the title block starts on the shaded navy, clear of the window edge
        # The title is set in warm gold and flanked by two small diamonds, as on the prototype. The diamonds are
        # separate items so they stay small while the words keep the full heading size.
        mark = (self.app.ui_font, 10)
        lead = self.create_text(left, px(36), text='\u2726', anchor='w', fill=GOLD, font=mark)
        box = self.bbox(lead) or (left, 0, left + px(10), 0)
        title = self.create_text(box[2] + px(8), px(36), text=self.app.t('banner_title'), anchor='w',
                                 fill=GOLD, font=(self.app.ui_font, 22, 'bold'))
        box = self.bbox(title) or (0, 0, 0, 0)
        self.create_text(box[2] + px(8), px(36), text='\u2726', anchor='w', fill=GOLD, font=mark)
        self.create_text(left, px(72), text=self.app.t('banner_note'), anchor='w', fill=MUTED,
                         font=(self.app.ui_font, 11))
        self.create_line(px(2), height - 1, width, height - 1, fill=LINE)

    def retext(self):
        self.draw()


def rgb(color):
    """'#091426' -> (9, 20, 38)."""
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--selftest', action='store_true')
    parser.add_argument('--setup', action='store_true', help='Open the setup wizard directly')
    parser.add_argument('--dest', help='Select an existing game installation')
    parser.add_argument('--shots', help='Write launcher screenshots during --selftest (requires Pillow)')
    parser.add_argument('--apply-update', action='store_true', help='Finish a user-approved update of the selected install')
    parser.add_argument('--setup-complete', action='store_true', help='Show where to launch the installed game')
    args = parser.parse_args()
    paths = layout()
    if not paths.dev and not args.selftest:
        from .updates import redirect_target
        target = redirect_target(paths.root)
        if target:
            subprocess.Popen([str(target), *sys.argv[1:]], cwd=target.parent)
            return
    # before Tk exists: keeps the windows sharp on a scaled display
    from .dpi import enable as dpi_enable
    dpi_enable()
    fix_tcl_paths()
    root = tk.Tk()
    from .dpi import apply as dpi_apply
    dpi_apply(root)
    if args.setup:
        app = App(root, load_language(), paths)
        if args.dest:
            app.vars['dest'].set(args.dest)
    else:
        try:
            from .launcher_gui import Launcher
            app = Launcher(root, paths, args.dest, remember=not args.selftest, apply_update=args.apply_update)
            if args.setup_complete and not args.selftest:
                message = ('Setup is complete. You can delete the original extracted setup folder.\n\n'
                           'From now on, open Rengage-Launcher.exe in your game folder to play, change settings or run Setup / Update.\n\n'
                           f'Game folder: {app.dest}')
                app.status.set('Setup complete. Use Rengage-Launcher.exe in your game folder. The original extracted setup folder can be deleted.')
                root.after_idle(lambda: messagebox.showinfo('Setup complete', message, parent=root))
        except (ImportError, OSError, RuntimeError) as error:
            messagebox.showerror('Launcher could not start',
                'Extract the entire setup ZIP, keeping its files together, then try again.\n\n' + str(error), parent=root)
            root.destroy()
            return
    if args.selftest:
        if args.shots and not args.setup:
            from pathlib import Path
            from PIL import ImageGrab
            output = Path(args.shots)
            output.mkdir(parents=True, exist_ok=True)
            pages = iter(app.pages)
            def capture():
                try:
                    page = next(pages)
                except StopIteration:
                    root.destroy()
                    return
                app.show(page)
                def shot():
                    x, y = root.winfo_rootx(), root.winfo_rooty()
                    ImageGrab.grab(bbox=(x, y, x + root.winfo_width(), y + root.winfo_height())).save(output / f'launcher-{page}.png')
                    root.after(200, capture)
                root.after(150, shot)
            root.after(600, capture)
        else:
            root.after(1500, root.destroy)
    root.mainloop()


if __name__ == '__main__':
    main()
