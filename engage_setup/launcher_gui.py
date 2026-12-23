"""Persistent desktop launcher using the setup app's bundled Python and Tk.

The window is a narrow midnight-navy rail on the left (pages, interface language, Setup / Update)
beside a wide stage that holds the cathedral hero and, below it, the three inset status panels.
"""
import os
from pathlib import Path
import queue
import subprocess
import threading
import zipfile
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

from . import dlss, launcher as ops
from .i18n import LANGUAGES, load_language, read_state, save_language, save_state, set_language, tr

BG, PANEL, INK, MUTED, GOLD = '#091426', '#101f35', '#eee9dd', '#a4afc0', '#ecc254'
RAIL, SLATE = '#0b192c', '#29384a'


def render_scale_input(text):
    """The ini value for what the render-scale field shows, or None when the game would reject it.

    The field shows the localized "Game default" label ("游戏自动" in Chinese), so the label is mapped back to
    "game" before the backend validator runs: that validator only knows the English word.
    """
    text = text.strip()
    if text.casefold() == tr('Game default').casefold():
        return 'game'
    return ops.render_scale_value(text)


class Launcher:
    def __init__(self, root, layout, dest=None, remember=True, apply_update=False):
        self.root, self.layout, self.remember = root, layout, remember
        self.after_ids = set()
        root.bind('<Destroy>', self.on_destroy, add='+')
        self.game, self.wizard, self.wizard_app, self.busy = None, None, None, False
        self.events = queue.Queue()
        self.update_events = queue.Queue()
        self.update_running, self.update_info = False, None
        self.update_install_events = queue.Queue()
        self.update_cancel = None
        self.dlss_busy, self.dlss_cancel = False, None
        self.dlss_events = queue.Queue()
        if not dest:
            from .installed_launcher import installed_game
            dest = installed_game(layout.root)
        if not dest:
            dest = read_state().get('install')
            if not isinstance(dest, str):
                dest = None
        if not dest and (layout.root / 'engage.exe').is_file():
            dest = layout.root
        self.dest = Path(dest).resolve() if dest else None
        self.ui_language = load_language()
        set_language(self.ui_language)
        self.status = tk.StringVar(value=tr('All changes apply on next launch') if dest else tr('Choose your game folder, or open Setup / Update to install.'))
        self.location = tk.StringVar()
        self.setting_vars, self.settings_loaded, self.mod_rows = {}, {}, {}
        self.icon_stamp = None
        # The 3D render scale warning borrows the status line; these keep what it replaced.
        self.render_scale_state, self.render_scale_warning, self.status_before_scale = None, None, None
        self.loading_settings = False   # refresh fills the fields; that is not the player typing
        root.title(tr('Rengage'))
        from .dpi import scaled
        root.geometry('%dx%d' % scaled(root, (1120, 710)))
        root.minsize(*scaled(root, (980, 650)))
        self.scale = float(getattr(root, '_engage_dpi_factor', 1.0) or 1.0)
        root.configure(bg=BG)
        icon = layout.runtime / 'engage-setup.ico'
        if os.name == 'nt' and icon.is_file():
            root.iconbitmap(default=str(icon))
        style = ttk.Style(root)
        style.theme_use('clam')
        from .launcher_typography import load_ui_font
        self.ui_font = load_ui_font(layout.runtime)
        style.configure('.', font=(self.ui_font, 11), background=BG, foreground=INK)
        style.configure('TFrame', background=BG)
        style.configure('TLabel', background=BG, foreground=INK)
        style.configure('Muted.TLabel', foreground=MUTED)
        style.configure('LauncherHeading.TLabel', font=(self.ui_font, 18, 'bold'))
        style.configure('SummaryHeading.TLabel', font=(self.ui_font, 15, 'bold'))
        style.configure('Footer.TLabel', font=(self.ui_font, 11), foreground=MUTED)
        style.configure('Rail.TLabel', background=RAIL, foreground=MUTED, font=(self.ui_font, 9, 'bold'))
        style.configure('TEntry', fieldbackground=PANEL, foreground=INK, insertcolor=INK, font=(self.ui_font, 11))
        style.configure('TButton', background=PANEL, foreground=INK, padding=(13, 8), borderwidth=1,
                        bordercolor='#31415a', lightcolor=PANEL, darkcolor=PANEL)
        style.configure('Rail.TButton', background=RAIL, foreground=MUTED, borderwidth=1, bordercolor=SLATE,
                        lightcolor=RAIL, darkcolor=RAIL, font=(self.ui_font, 10), padding=(10, 7))
        style.map('Rail.TButton', background=[('active', '#16273c')], foreground=[('active', INK)],
                  bordercolor=[('active', GOLD)])
        style.configure('Link.TButton', foreground=GOLD, background=PANEL, borderwidth=0,
                        font=(self.ui_font, 11), padding=0, lightcolor=PANEL, darkcolor=PANEL)
        style.map('Link.TButton', background=[('active', PANEL)], foreground=[('active', '#ffe09a')])
        style.map('TButton', background=[('active', '#293d58')], foreground=[('disabled', '#657184')])
        style.configure('TCombobox', fieldbackground=PANEL, background=PANEL, foreground=INK, padding=4,
                        font=(self.ui_font, 11), bordercolor='#31415a', lightcolor=PANEL, darkcolor=PANEL)
        style.map('TCombobox', fieldbackground=[('readonly', PANEL)], foreground=[('readonly', INK), ('disabled', MUTED)])
        # row height and heading padding follow the monitor: the 11 point text grows with Tk's
        # scaling, so fixed pixels would clip the headings on a 200 % display
        style.configure('Treeview', background=PANEL, fieldbackground=PANEL, foreground=INK, rowheight=self.px(32),
                        borderwidth=0, bordercolor=SLATE, lightcolor=BG, darkcolor=BG)
        style.configure('Treeview.Heading', background=BG, foreground=MUTED, padding=self.px(8),
                        font=(self.ui_font, 11), bordercolor=SLATE, lightcolor=BG, darkcolor=BG)
        style.map('Treeview', background=[('selected', '#314a6c')])
        self.build_window()
        self.later(150, self.poll)
        if remember:
            self.later(1500, self.check_updates)
        if apply_update:
            self.later(600, self.apply_game_update)

    def px(self, value):
        return max(1, int(round(value * getattr(self, 'scale', 1.0))))

    def build_window(self):
        """Build the whole window. Called again when the interface language changes."""
        root = self.root
        if getattr(self, 'outer', None) is not None:
            self.outer.destroy()
        outer = self.outer = ttk.Frame(root)
        outer.pack(fill='both', expand=True)
        self.build_rail(outer)
        main = ttk.Frame(outer)
        main.pack(side='left', fill='both', expand=True)
        footer = ttk.Frame(main, padding=(self.px(28), self.px(10)))
        footer.pack(side='bottom', fill='x')
        ttk.Separator(main).pack(side='bottom', fill='x')
        self.status_label = ttk.Label(footer, textvariable=self.status, style='Footer.TLabel', wraplength=self.px(700))
        self.status_label.pack(side='left', fill='x', expand=True)
        content = self.content = ttk.Frame(main)
        content.pack(fill='both', expand=True)
        self.update_bar = ttk.Frame(main, padding=(self.px(28), self.px(8)))
        self.update_message = tk.StringVar()
        ttk.Label(self.update_bar, textvariable=self.update_message).pack(side='left')
        self.update_later = ttk.Button(self.update_bar, text=tr('Later'), command=self.dismiss_update)
        self.update_later.pack(side='right')
        self.update_now = ttk.Button(self.update_bar, text=tr('Update now'), command=self.download_update)
        self.update_now.pack(side='right', padx=10)
        self.update_progress = ttk.Progressbar(self.update_bar, length=140, maximum=100)
        # The rail is built by build_rail(outer) above; only the page frames are created here, so its rows stay bound.
        self.pages = {}
        for key, title in [('play', tr('Play')), ('mods', tr('Mods')), ('saves', tr('Saves')),
                           ('settings', tr('Settings'))]:
            self.pages[key] = ttk.Frame(content, padding=0 if key == 'play' else (self.px(28), self.px(18)))
        self.build_play()
        self.build_settings()
        self.build_mods()
        self.build_saves()
        self.pages['setup'] = ttk.Frame(content, padding=(self.px(30), self.px(26)))
        self.build_setup_choice()
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.show('play')
        self.refresh()
        self.update_states()

    def build_rail(self, outer):
        """The shared left rail: four pages and Setup / Update, the interface language, the build number.

        The rail is a real widget tree (`Rail`), so its rows keep Tab focus and their own bindings; the
        launcher only hands it the labels and the command each row runs.
        """
        from .rail import Rail
        labels = [tr(key) for key in ('Home', 'Mods', 'Saves', 'Settings', 'Setup/Update')]
        rows = [(key, label, (lambda k=key: self.show(k)))
                for key, label in zip(('play', 'mods', 'saves', 'settings'), labels)]
        # Setup / Update opens the installer in its own window; the rail still marks the choice page
        # when that page is on screen, so the marker follows what the player is looking at.
        rows.append(('setup', labels[4], self.setup))
        self.rail = Rail(outer, self.scale, ops.version_label(self.layout.release,
                                                             getattr(self.layout, 'channel', 'dev')),
                         LANGUAGES[self.ui_language], self.pick_language, rows)
        self.nav = {key: self.rail.items[key] for key in ('play', 'mods', 'saves', 'settings')}
        self.setup_button = self.rail.items['setup']
        self.language_button = self.rail.language_button

    def pick_language(self):
        """A small menu under the language button: the launcher's own wording, not the game's language."""
        menu = tk.Menu(self.root, tearoff=False, bg=PANEL, fg=INK, activebackground='#314a6c',
                       activeforeground=INK, borderwidth=0)
        for code, label in LANGUAGES.items():
            menu.add_command(label=label, command=lambda c=code: self.change_language(c))
        x = self.language_button.winfo_rootx()
        y = self.language_button.winfo_rooty() + self.language_button.winfo_height()
        menu.tk_popup(x, y)

    def change_language(self, wanted):
        """Switch the launcher's own wording and rebuild the window in it."""
        if wanted == self.ui_language:
            return
        pending = self.current_settings()
        scale_text = self.setting_vars['render_scale'].get()
        show_update = bool(self.update_bar.winfo_manager())
        self.ui_language = set_language(wanted)
        save_language(self.ui_language)
        if self.wizard_app and self.wizard.winfo_exists() and self.wizard_app.ui_lang != self.ui_language:
            self.wizard_app.change_language(self.ui_language)
        self.root.title(tr('Rengage'))
        self.status.set(tr('Language changed.'))
        self.build_window()
        # Preserve edits using ini values, since the displayed labels have just changed.
        for key, value in pending.items():
            if key == 'render_scale':
                self.setting_vars[key].set(tr('Game default') if value == 'game' else scale_text)
            else:
                self.setting_vars[key].set(self.setting_labels[key].get(value, value))
        if show_update and self.update_info:
            self.show_update()

    def show_update(self):
        self.update_message.set(tr('Launcher update v') + self.update_info.version + tr(' is available.'))
        self.update_bar.pack(side='bottom', fill='x', before=self.content)

    def later(self, milliseconds, action):
        slot = []
        def run():
            self.after_ids.discard(slot[0])
            action()
        slot.append(self.root.after(milliseconds, run))
        self.after_ids.add(slot[0])

    def on_destroy(self, event):
        if event.widget != self.root:
            return
        for pending in self.after_ids:
            self.root.after_cancel(pending)
        self.after_ids.clear()

    def heading(self, page, title, description):
        ttk.Label(page, text=tr(title), style='LauncherHeading.TLabel').pack(anchor='w')
        ttk.Label(page, text=tr(description), style='Muted.TLabel', wraplength=self.px(620)).pack(anchor='w',
                                                                                       pady=(self.px(4), self.px(8)))

    def build_play(self):
        page = self.pages['play']
        from .launcher_home import Home
        self.home = Home(page, self)
        self.home.pack(fill='both', expand=True)
        self.play_button = self.home.play_button

    def build_settings(self):
        page = self.pages['settings']
        self.heading(page, 'Settings', 'Changes apply on next launch. F1 offers more settings in-game.')
        self.fields = ttk.Frame(page)
        self.fields.pack(fill='x')
        # three columns: eleven rows two-up would push the install controls off the window
        self.fields.columnconfigure((0, 1, 2), weight=1, uniform='settings')
        self.setting_widgets, self.setting_rows = [], {}
        self.setting_labels = {}      # key -> {value: the label shown in this interface language}
        for key, (_, label, _, choices) in ops.SETTINGS.items():
            field = ttk.Frame(self.fields)
            ttk.Label(field, text=tr(label)).pack(anchor='w', pady=(0, self.px(4)))
            var = tk.StringVar()
            self.setting_vars[key] = var
            if choices is None:
                # free text (the 3D render scale): "Game default" or a percentage the game accepts
                # the point size is explicit: a scaled Tk point size plus the style default
                # doubled the field height at 200 % when only the style carried the font
                widget = ttk.Entry(field, textvariable=var, width=16, font=(self.ui_font, 11))
                widget.pack(fill='x')
                hint = ttk.Label(field, text=tr('Game default, or ') + f'{ops.RENDER_SCALE_MIN}–{ops.RENDER_SCALE_MAX} %',
                                 style='Muted.TLabel')
                hint.pack(anchor='w', pady=(self.px(3), 0))
                if key == 'render_scale':
                    var.trace_add('write', lambda *_, v=var: self.render_scale_typed(v))
            else:
                labels = self.setting_labels[key] = {value: tr(text) for value, text in choices.items()}
                # A combobox sizes its text area from `width` characters of the style font, not from the packed
                # pixels: a long label ("Follow the device in use", or a Chinese one) is cut off in a 16-character
                # field. The width is therefore measured from the longest label this language can show.
                widget = ttk.Combobox(field, textvariable=var, values=list(labels.values()), state='readonly',
                                      width=self.combo_width(labels.values()), font=(self.ui_font, 11))
                widget.pack(fill='x')
            self.setting_rows[key] = field
            self.setting_widgets.append(widget)
        # a row appears and disappears with the upscaler, so the grid is laid out again whenever that changes
        self.setting_vars['upscaler'].trace_add('write', lambda *_: self.layout_settings(self.current_settings()))
        self.save_settings_button = ttk.Button(page, text=tr('Save settings'), command=self.save_settings)
        self.save_settings_button.pack(anchor='w', pady=(self.px(10), 0))
        install = ttk.Frame(page)
        install.pack(fill='x', pady=(self.px(12), 0))
        self.choose_button = ttk.Button(install, text=tr('Choose game folder'), command=self.choose)
        self.choose_button.pack(side='left')
        self.refresh_button = ttk.Button(install, text=tr('Refresh'), command=self.refresh)
        self.refresh_button.pack(side='left', padx=8)
        self.check_updates_button = ttk.Button(install, text=tr('Check for updates'), command=lambda: self.check_updates(True))
        self.check_updates_button.pack(side='left')
        ttk.Label(page, textvariable=self.location, style='Muted.TLabel', wraplength=self.px(620)).pack(anchor='w',
                                                                                             pady=(self.px(6), 0))
        ttk.Separator(page).pack(fill='x', pady=(self.px(8), self.px(6)))
        dlss_section = ttk.Frame(page)
        dlss_section.pack(fill='x')
        dlss_text = ttk.Frame(dlss_section)
        dlss_text.pack(side='left', fill='x', expand=True)
        ttk.Label(dlss_text, text=tr('NVIDIA DLSS files'), style='SummaryHeading.TLabel').pack(anchor='w')
        self.dlss_note = tk.StringVar()
        ttk.Label(dlss_text, textvariable=self.dlss_note, style='Muted.TLabel', wraplength=self.px(500),
                  justify='left').pack(anchor='w', pady=(self.px(2), 0))
        dlss_actions = ttk.Frame(dlss_section)
        dlss_actions.pack(side='right', anchor='center', padx=(self.px(10), 0))
        self.dlss_button = ttk.Button(dlss_actions, text=tr('Download DLSS files'), command=self.install_dlss)
        self.dlss_button.pack(side='left')
        self.dlss_cancel_button = ttk.Button(dlss_actions, text=tr('Cancel'), command=self.cancel_dlss)

    def combo_width(self, labels):
        """The `width` in characters a combobox needs for its longest label, so no entry is clipped."""
        font = tkfont.Font(font=(self.ui_font, 11))
        unit = max(1, font.measure('0'))
        return max(16, -(-max(font.measure(text) for text in labels) // unit) + 2)

    def current_settings(self):
        """The page's values under their setting keys (the comboboxes show labels, the ini stores values)."""
        values = {}
        for key, var in self.setting_vars.items():
            choices = ops.SETTINGS[key][3]
            if choices is None:   # a free-text row: what the player typed, in ini form
                values[key] = render_scale_input(var.get()) if key == 'render_scale' else var.get().strip()
                continue
            labels = self.setting_labels[key]
            values[key] = next((v for v, label in labels.items() if label == var.get()), var.get())
        return values

    def render_scale_typed(self, var):
        """Warn on the status line when what was typed is not a value the game accepts.

        Loading the saved settings fills this field too: that is not typing, so it leaves the status alone.
        """
        if not self.loading_settings:
            self.render_scale_status(var.get())

    def render_scale_status(self, text):
        """Show or clear the render-scale warning, putting back the status message it replaced.

        The message is restored only while our own warning is still on screen, so a newer message wins.
        """
        state = 'Invalid' if render_scale_input(text) is None else ''
        if state == self.render_scale_state:
            return
        self.render_scale_state = state
        if state:
            self.render_scale_warning = (tr('3D render scale must be Game default or ')
                                         + f'{ops.RENDER_SCALE_MIN}–{ops.RENDER_SCALE_MAX} %.')
            self.status_before_scale = self.status.get()
            self.status.set(self.render_scale_warning)
        elif self.status_before_scale is not None:
            if self.status.get() == self.render_scale_warning:
                self.status.set(self.status_before_scale)
            self.status_before_scale = None

    def layout_settings(self, values):
        """Place the rows that apply for these values, three per line (SETTINGS_NEEDS)."""
        shown = [key for key in ops.SETTINGS if ops.row_visible(key, values)]
        for key in ops.SETTINGS:
            self.setting_rows[key].grid_forget()
        for row, key in enumerate(shown):
            self.setting_rows[key].grid(row=row // 3, column=row % 3, sticky='ew',
                                        padx=(0, self.px(18)) if row % 3 < 2 else 0, pady=(0, self.px(6)))

    def build_mods(self):
        page = self.pages['mods']
        self.heading(page, 'Your mods', 'RomFS mods are supported. Cobalt plugins and code patches are not available yet.')
        toolbar = ttk.Frame(page)
        toolbar.pack(fill='x', pady=(0, self.px(12)))
        self.mod_search = tk.StringVar()
        ttk.Label(toolbar, text=tr('Search')).pack(side='left', padx=(0, 8))
        ttk.Entry(toolbar, textvariable=self.mod_search, width=20,
                  font=(self.ui_font, 11)).pack(side='left', fill='x', expand=True)
        self.mod_filter = tk.StringVar(value=tr('All mods'))
        ttk.Combobox(toolbar, textvariable=self.mod_filter, state='readonly', width=15,
                     font=(self.ui_font, 11),
                     values=(tr('All mods'), tr('Enabled'), tr('Disabled'), tr('Needs attention'))).pack(side='left', padx=(10, 0))
        self.mod_summary = tk.StringVar()
        ttk.Label(page, textvariable=self.mod_summary, style='Muted.TLabel').pack(anchor='w', pady=(0, self.px(8)))
        listing = ttk.Frame(page)
        listing.pack(fill='both', expand=True)
        self.mods = ttk.Treeview(listing, columns=('enabled', 'files', 'conflicts'), show='tree headings', height=4, selectmode='browse')
        self.mods.heading('#0', text=tr('Mod'))
        # widths in design pixels scaled with the monitor, otherwise 200 % clips the headings
        self.mods.column('#0', width=self.px(240), minwidth=self.px(120))
        for key, title, width in [('enabled', 'Status', 120), ('files', 'Files', 60), ('conflicts', 'Overlaps', 80)]:
            self.mods.heading(key, text=tr(title))
            heading_width = tkfont.Font(font=(self.ui_font, 11)).measure(tr(title)) + self.px(18)
            self.mods.column(key, width=max(self.px(width), heading_width), minwidth=self.px(50), stretch=False)
        scroll = ttk.Scrollbar(listing, orient='vertical', command=self.mods.yview)
        self.mods.configure(yscrollcommand=scroll.set)
        self.mods.pack(side='left', fill='both', expand=True)
        scroll.pack(side='right', fill='y')
        self.mods.bind('<<TreeviewSelect>>', self.mod_selected)
        self.mods.bind('<space>', lambda _: self.toggle_mod())
        self.mod_title = tk.StringVar(value=tr('Select a mod'))
        ttk.Separator(page).pack(fill='x', pady=(self.px(14), self.px(10)))
        ttk.Label(page, textvariable=self.mod_title, font=(self.ui_font, 14)).pack(anchor='w')
        self.mod_note = tk.StringVar(value=tr('Import a ZIP or an extracted mod folder to get started.'))
        ttk.Label(page, textvariable=self.mod_note, wraplength=self.px(620), style='Muted.TLabel').pack(anchor='w',
                                                                                             pady=self.px(10))
        actions = ttk.Frame(page)
        actions.pack(fill='x')
        self.toggle_button = ttk.Button(actions, text=tr('Enable / Disable'), command=self.toggle_mod)
        self.toggle_button.pack(side='left')
        self.zip_button = ttk.Button(actions, text=tr('Import ZIP'), command=lambda: self.import_mod(False))
        self.zip_button.pack(side='left', padx=8)
        self.folder_button = ttk.Button(actions, text=tr('Import folder'), command=lambda: self.import_mod(True))
        self.folder_button.pack(side='left')
        self.open_mods_button = ttk.Button(actions, text=tr('Open mods folder'), command=lambda: self.open_folder('mods'))
        self.open_mods_button.pack(side='right')
        self.mod_search.trace_add('write', lambda *_: self.render_mods())
        self.mod_filter.trace_add('write', lambda *_: self.render_mods())

    def build_saves(self):
        page = self.pages['saves']
        self.heading(page, 'Your saves', 'Load a save from the title menu in-game. Create a backup here with the game closed; backups include committed saves and any pending save transaction.')
        self.saves_note = tk.StringVar()
        ttk.Label(page, textvariable=self.saves_note, wraplength=self.px(620)).pack(anchor='w', pady=(self.px(8), self.px(18)))
        self.backup_button = ttk.Button(page, text=tr('Back up saves'), command=self.backup)
        self.backup_button.pack(anchor='w')
        self.open_saves_button = ttk.Button(page, text=tr('Open save folder'), command=lambda: self.open_folder('profile/save'))
        self.open_saves_button.pack(anchor='w', pady=self.px(10))
        self.open_backups_button = ttk.Button(page, text=tr('Open backups'), command=lambda: self.open_folder('save-backups'))
        self.open_backups_button.pack(anchor='w')

    def build_setup_choice(self):
        page = self.pages['setup']
        self.heading(page, 'Set up Engage', 'Use a game you have already installed, or create an installation from your own game files.')
        ttk.Label(page, text=tr('Already have an installed build?'), style='SummaryHeading.TLabel').pack(anchor='w',
                                                                                                      pady=(self.px(6), self.px(6)))
        ttk.Label(page, text=tr('Select the folder containing engage.exe and romfs-index.bin.'), style='Muted.TLabel').pack(anchor='w')
        self.setup_existing_button = ttk.Button(page, text=tr('Use existing install'), command=self.choose)
        self.setup_existing_button.pack(anchor='w', pady=(self.px(12), self.px(24)))
        ttk.Separator(page).pack(fill='x')
        ttk.Label(page, text=tr('Starting with game files?'), style='SummaryHeading.TLabel').pack(anchor='w',
                                                                                                pady=(self.px(24), self.px(6)))
        ttk.Label(page, text=tr('Choose your base game, update 2.0.0, keys and firmware. Setup builds the game on this PC.'),
                  style='Muted.TLabel', wraplength=self.px(620)).pack(anchor='w')
        self.setup_new_button = ttk.Button(page, text=tr('Set up from my game files'), command=self.setup)
        self.setup_new_button.pack(anchor='w', pady=(self.px(12), 0))

    def show(self, key):
        self.current_page = key
        for name, page in self.pages.items():
            page.pack_forget()
        # Setup / Update is not one of the four pages: its row opens the installer window, and it is
        # marked only while the choice page is on screen.
        for name, row in self.rail.items.items():
            row.set_active(name == key)
        self.pages[key].pack(fill='both', expand=True)

    def installed(self):
        return self.dest is not None and (self.dest / 'engage.exe').is_file() and (self.dest / 'romfs-index.bin').is_file()

    def game_alive(self):
        return self.game is not None and self.game.poll() is None

    def require_idle(self):
        if not self.installed():
            raise ValueError(tr('Choose an installed Engage game folder first.'))
        self.require_closed_game()
        if self.wizard and self.wizard.winfo_exists():
            raise ValueError(tr('Close Setup / Update before changing this installation.'))

    def require_closed_game(self):
        if self.game_alive():
            raise ValueError(tr('Close the game before changing settings, mods or saves.'))
        if os.name == 'nt':
            tasklist = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/tasklist.exe'
            result = subprocess.run([str(tasklist), '/FI', 'IMAGENAME eq engage.exe', '/FO', 'CSV', '/NH'],
                                    capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode or b'"engage.exe"' in result.stdout.lower():
                raise ValueError(tr('Close any running engage.exe before changing this installation.'))

    def guarded(self, action):
        try:
            if self.busy:
                return
            self.require_idle()
            action()
        except (OSError, ValueError, zipfile.BadZipFile) as error:
            self.status.set(tr(str(error)))

    def refresh(self):
        self.refresh_icon()
        try:
            values = ops.read_settings(self.dest) if self.dest else {}
            # Filling the fields must not run the typed-value warning over the launcher's current status message.
            self.loading_settings = True
            try:
                for key, (_, _, default, choices) in ops.SETTINGS.items():
                    value = values.get(key, default)
                    self.settings_loaded[key] = value
                    if choices is None:   # a free-text row (the 3D render scale)
                        self.setting_vars[key].set(tr('Game default') if value == 'game' else ops.render_scale_text(value))
                        continue
                    labels = self.setting_labels[key]
                    self.setting_vars[key].set(labels.get(value, value))
                    self.setting_widgets[list(ops.SETTINGS).index(key)].configure(values=list(labels.values()) + ([] if value in labels else [value]))
            finally:
                self.loading_settings = False
            # a reload replaces whatever was typed, so a warning about it no longer applies
            self.render_scale_status(self.setting_vars['render_scale'].get())
            self.layout_settings(self.settings_loaded)
            selection = self.mods.selection()
            selected_name = self.mod_rows[selection[0]].name if selection and selection[0] in self.mod_rows else None
            self.mod_rows = {}
            for i, mod in enumerate(ops.list_mods(self.dest) if self.dest else []):
                key = str(i)
                self.mod_rows[key] = mod
            self.render_mods(selected_name)
            saves_found = bool(self.dest and (self.dest / 'profile/save').is_dir())
            self.saves_note.set(tr('Saves found in profile/save.') if saves_found else
                                tr('No saves found yet. Save once in-game to create them.'))
            self.home.set_saves(tr('Saved in profile/save.') if saves_found else
                                tr('No saves found yet. Save once in-game to create them.'))
        except (OSError, ValueError) as error:
            self.status.set(tr(str(error)))
        self.location.set(str(self.dest) if self.dest else tr('No game folder selected'))
        self.home.set_location(str(self.dest) if self.dest else tr('No game folder selected'))
        self.home.set_summary(self.settings_loaded, list(self.mod_rows.values()))
        self.refresh_dlss()
        self.update_states()

    def refresh_dlss(self):
        """Describe the DLSS runtime state in the selected installation and label the action."""
        if self.dlss_busy:
            if not self.dlss_note.get():
                self.dlss_note.set(tr('Downloading DLSS files…'))
            return
        if not self.installed():
            self.dlss_note.set(tr('Choose an installed game folder to manage its DLSS files.'))
            self.dlss_button.configure(text=tr('Download DLSS files'))
            return
        if dlss.missing_files(self.dest):
            self.dlss_note.set(tr('Not installed. Download the NVIDIA Streamline {version} SDK to add its DLLs '
                                  'to upscalers\\streamline.').format(version=dlss.SDK_VERSION))
            self.dlss_button.configure(text=tr('Download DLSS files'))
        else:
            self.dlss_note.set(tr('Installed in upscalers\\streamline.'))
            self.dlss_button.configure(text=tr('Reinstall DLSS files'))

    def install_dlss(self):
        if self.busy:
            return
        try:
            self.require_idle()
        except (OSError, ValueError) as error:
            self.status.set(tr(str(error)))
            return
        prompt = tr('Download the NVIDIA Streamline {version} SDK (about {size} MiB) from NVIDIA\'s GitHub '
                    'release and place its DLLs in upscalers\\streamline?\n\nThe DLLs are not included with '
                    'Rengage. Existing DLSS files are replaced.').format(version=dlss.SDK_VERSION,
                                                                         size=dlss.SDK_SIZE_MIB)
        if not messagebox.askyesno(tr('Download DLSS files'), prompt, parent=self.root):
            return
        self.busy = True
        self.dlss_busy = True
        self.dlss_cancel = threading.Event()
        self.dlss_note.set(tr('Preparing DLSS download…'))
        self.status.set(tr('Preparing DLSS download…'))
        self.update_states()
        def report(done, total, phase):
            self.dlss_events.put(('progress', (done, total, phase)))
        def work():
            try:
                target = dlss.download(self.dest, report, self.dlss_cancel)
                self.dlss_events.put(('done', str(target)))
            except dlss.Cancelled:
                self.dlss_events.put(('cancelled', ''))
            except Exception as error:
                self.dlss_events.put(('error', str(error)))
        threading.Thread(target=work, daemon=False).start()

    def cancel_dlss(self):
        if self.dlss_busy and self.dlss_cancel is not None:
            self.dlss_cancel.set()
            self.status.set(tr('Cancelling DLSS download…'))

    def refresh_icon(self):
        if os.name != 'nt':
            return
        icons = ([self.dest / 'engage.ico'] if self.dest else []) + [self.layout.runtime / 'engage-setup.ico']
        for icon in icons:
            try:
                stat = icon.stat()
                stamp = str(icon), stat.st_mtime_ns, stat.st_size
                if stamp != self.icon_stamp:
                    self.root.iconbitmap(str(icon))
                    self.icon_stamp = stamp
                return
            except (OSError, tk.TclError):
                continue

    def update_states(self):
        ready, running = self.installed(), self.game_alive()
        setup_open = bool(self.wizard and self.wizard.winfo_exists())
        idle = ready and not running and not self.busy and not setup_open
        self.home.set_state(ready, running, self.busy or setup_open)
        for widget in (self.play_button, self.save_settings_button, self.toggle_button, self.zip_button,
                       self.folder_button, self.backup_button):
            widget.configure(state='normal' if idle else 'disabled')
        if not ready and not self.busy and not setup_open:
            if self.play_button['text'] != tr('Set up Engage'):
                self.play_button.configure(text=tr('Set up Engage'), icon='folder', command=lambda: self.show('setup'))
            self.play_button.configure(state='normal')
        elif self.play_button['text'] != tr('Play Engage'):
            self.play_button.configure(text=tr('Play Engage'), icon='play', command=self.play)
        for widget in self.setting_widgets:
            widget.configure(state='readonly' if idle else 'disabled')
        for widget in (self.open_mods_button, self.open_saves_button, self.open_backups_button):
            widget.configure(state='normal' if ready and not self.busy else 'disabled')
        for widget in (self.choose_button, self.setup_button, self.refresh_button):
            widget.configure(state='disabled' if running or self.busy else 'normal')
        if self.dlss_busy:
            # A busy download swaps its disabled action for Cancel, so the row stays narrow at the minimum window size.
            if self.dlss_button.winfo_manager():
                self.dlss_button.pack_forget()
            if not self.dlss_cancel_button.winfo_manager():
                self.dlss_cancel_button.pack(side='left')
        else:
            if self.dlss_cancel_button.winfo_manager():
                self.dlss_cancel_button.pack_forget()
            if not self.dlss_button.winfo_manager():
                self.dlss_button.pack(side='left')
            self.dlss_button.configure(state='normal' if idle else 'disabled')
        # Keep the cancel button and progress display intact during a launcher update.
        self.language_button.configure(state='disabled' if self.update_cancel else 'normal')
        selection = self.mods.selection()
        if not selection or self.mod_rows[selection[0]].problem:
            self.toggle_button.configure(state='disabled')

    def choose(self):
        path = filedialog.askdirectory(parent=self.root, title=tr('Choose the folder containing engage.exe'))
        if path:
            candidate = Path(path).resolve()
            if not (candidate / 'engage.exe').is_file():
                self.status.set(tr('That folder does not contain engage.exe.'))
                return
            self.dest = candidate
            if self.remember:
                try:
                    save_state(install=str(self.dest))
                except OSError as error:
                    self.status.set(tr('Folder selected; could not remember it: ') + str(error))
            self.refresh()
            self.show('play')
            self.status.set(tr('Game folder selected.'))

    def play(self):
        def start():
            self.game = ops.launch_game(self.dest)
            self.status.set(tr('Game started. Settings, mods and save backups unlock after it exits.'))
            self.update_states()
        self.guarded(start)

    def check_updates(self, manual=False):
        if self.update_running or self.busy:
            return
        self.update_running = True
        self.check_updates_button.configure(state='disabled')
        if manual:
            self.status.set(tr('Checking for launcher updates…'))
        def check():
            try:
                from .updates import check_for_update
                self.update_events.put((check_for_update(self.layout.release), None, manual))
            except Exception as error:
                self.update_events.put((None, str(error), manual))
        threading.Thread(target=check, daemon=True).start()

    def download_update(self):
        if not self.update_info or self.busy:
            return
        if self.layout.dev:
            self.status.set(tr('Use the packaged launcher to install updates. Source checkouts are updated through Git.'))
            return
        if self.game_alive() or (self.wizard and self.wizard.winfo_exists()):
            self.status.set(tr('Close the game and Setup / Update before installing a launcher update.'))
            return
        try:
            self.require_closed_game()
        except (OSError, ValueError) as error:
            self.status.set(tr(str(error)))
            return
        if not messagebox.askyesno(tr('Update Rengage'),
                tr('Download and install v') + f'{self.update_info.version}' +
                tr(' now?\n\nThe launcher will restart, then update your selected game installation. Saves, mods and settings are kept. A game-code rebuild may be needed.'), parent=self.root):
            return
        self.busy = True
        self.update_cancel = threading.Event()
        self.update_now.configure(state='disabled')
        self.update_later.configure(text=tr('Cancel'))
        self.update_progress.pack(side='right', padx=10)
        self.status.set(tr('Preparing launcher update…'))
        self.update_states()
        def install():
            try:
                from .updates import prepare_update
                def progress(done, total, phase):
                    self.update_install_events.put(('progress', (done, total, phase)))
                target = prepare_update(self.update_info, self.layout.root, progress, self.update_cancel)
                if self.update_cancel.is_set():
                    raise ValueError(tr('Update cancelled. Your current version is unchanged.'))
                self.update_install_events.put(('progress', (0, 0, tr('Checking the new launcher…'))))
                # Check the new Python/UI before changing old shortcuts; keep the GUI responsive.
                preflight = subprocess.run([str(target / 'python/python.exe'), '-I', '-c',
                        'import tkinter; import engage_setup.gui; import engage_setup.launcher_home'],
                        cwd=target, capture_output=True, timeout=30,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                if preflight.returncode:
                    raise ValueError('The new launcher failed its startup check. Your current version was kept.')
                self.update_install_events.put(('ready', target))
            except Exception as error:
                self.update_install_events.put(('error', str(error)))
        threading.Thread(target=install, daemon=False).start()

    def dismiss_update(self):
        if self.update_cancel and self.busy:
            self.update_cancel.set()
            self.status.set(tr('Cancelling update…'))
            return
        self.update_bar.pack_forget()
        self.status.set(tr('Update postponed. You can keep playing.'))

    def apply_game_update(self):
        if not self.installed():
            self.status.set(tr('Launcher updated. Choose an existing game folder or set up Engage.'))
            return
        try:
            self.require_closed_game()
        except (OSError, ValueError):
            self.status.set(tr('Launcher updated. Close the running game, then select Setup / Update.'))
            return
        self.setup()
        if self.wizard_app.form().finished() and not self.wizard_app.form().problems():
            self.wizard_app.start()
        else:
            self.status.set(tr('Launcher updated. Select the files Setup needs to finish updating your game.'))

    def finish_launcher_update(self, target):
        from .updates import activate_update
        if self.update_cancel and self.update_cancel.is_set():
            raise ValueError('Update cancelled. Your current version is unchanged.')
        activate_update(self.layout.root, target)
        args = [str(target / 'Rengage-Launcher.exe'), '--apply-update']
        if self.dest:
            args += ['--dest', str(self.dest)]
        try:
            subprocess.Popen(args, cwd=target)
        except OSError:
            # The old bundle stays runnable if handoff cannot start.
            (self.layout.root / 'launcher-update.json').unlink(missing_ok=True)
            raise
        self.busy = False
        self.root.destroy()

    def save_settings(self):
        def save():
            values = self.current_settings()
            invalid = [tr(ops.SETTINGS[k][1]) for k, v in values.items() if v is None]
            if invalid:
                raise ValueError('，'.join(invalid) + tr(' must be Game default or ') + f'{ops.RENDER_SCALE_MIN}–'
                                                      f'{ops.RENDER_SCALE_MAX} %.')
            changes = {}
            for key, value in values.items():
                if value != self.settings_loaded[key]:
                    changes[key] = value
            ops.write_settings(self.dest, changes)
            notice = tr('Settings saved for the next launch.')
            if 'window_size' in changes:
                # Engage allocates its window textures once, at start: a new game resolution cannot take effect while
                # it runs (the runtime pushes the console-mode change, but Unity never re-enumerates the display).
                notice = tr('Window size saved — it applies when the game next starts.')
            self.status.set(notice)
            self.refresh()
        self.guarded(save)

    def mod_selected(self, _=None):
        selection = self.mods.selection()
        if selection:
            m = self.mod_rows[selection[0]]
            self.mod_title.set(m.name)
            self.toggle_button.configure(text=tr('Disable mod') if m.enabled else tr('Enable mod'))
            self.toggle_button.configure(state='normal' if self.installed() and not self.game_alive() and not self.busy and not m.problem else 'disabled')
            self.mod_note.set(tr(m.problem) or (f'{m.files}' + tr(' files · ') + f'{m.conflicts}' + tr(' overridden by earlier mods.') +
                              (tr(' Contains executable patches: those patches will be ignored.') if m.code else '') +
                              tr('\nChanges apply on the next launch.')))
            if m.problem:
                self.toggle_button.configure(state='disabled')
        else:
            self.mod_title.set(tr('Select a mod') if self.mod_rows else tr('Build your collection'))
            self.mod_note.set(tr('Select a mod to see its files, conflicts and compatibility.') if self.mod_rows else
                              tr('Import a ZIP or an extracted mod folder to get started.'))
            self.toggle_button.configure(state='disabled')

    def render_mods(self, preferred=None):
        selected = self.mods.selection()
        name = preferred or (self.mod_rows[selected[0]].name if selected and selected[0] in self.mod_rows else None)
        self.mods.delete(*self.mods.get_children())
        query, mode = self.mod_search.get().casefold(), self.mod_filter.get()
        enabled = sum(m.enabled and not m.problem for m in self.mod_rows.values())
        attention = sum(bool(m.problem or m.conflicts) for m in self.mod_rows.values())
        self.mod_summary.set(f'{len(self.mod_rows)}' + tr(' installed    ·    ') + f'{enabled}' + tr(' enabled    ·    ') + f'{attention}' + tr(' need attention'))
        for key, m in self.mod_rows.items():
            if query not in m.name.casefold() or (mode == tr('Enabled') and (not m.enabled or m.problem)) or \
               (mode == tr('Disabled') and (m.enabled or m.problem)) or \
               (mode == tr('Needs attention') and not (m.problem or m.conflicts)):
                continue
            self.mods.insert('', 'end', iid=key, text=m.name,
                             values=(tr('Unavailable') if m.problem else tr('Enabled') if m.enabled else tr('Disabled'), m.files, m.conflicts or '—'))
            if m.name == name:
                self.mods.selection_set(key)
        self.mod_selected()
        if self.mod_rows and not self.mods.get_children():
            self.mod_title.set(tr('No matching mods'))
            self.mod_note.set(tr('Try another search or choose All mods.'))

    def toggle_mod(self):
        def toggle():
            selection = self.mods.selection()
            if selection:
                m = self.mod_rows[selection[0]]
                ops.set_mod_enabled(self.dest, m.name, not m.enabled)
                self.refresh()
                self.status.set(f'{m.name}: ' + tr('disabled' if m.enabled else 'enabled'))
        self.guarded(toggle)

    def background(self, action, message):
        self.busy = True
        self.status.set(message)
        self.update_states()
        def run():
            try:
                result = action()
                self.events.put((True, str(result)))
            except Exception as error:
                self.events.put((False, str(error)))
        threading.Thread(target=run, daemon=False).start()

    def import_mod(self, folder):
        def choose():
            source = (filedialog.askdirectory(parent=self.root, title=tr('Choose the extracted mod folder')) if folder else
                      filedialog.askopenfilename(parent=self.root, title=tr('Choose a RomFS mod ZIP'), filetypes=[(tr('ZIP archive'), '*.zip')]))
            if source:
                self.background(lambda: ops.import_mod(self.dest, source), tr('Importing mod…'))
        self.guarded(choose)

    def backup(self):
        self.guarded(lambda: self.background(lambda: ops.backup_saves(self.dest), tr('Backing up saves…')))

    def open_folder(self, relative):
        try:
            if self.dest:
                path = self.dest / relative
                path.mkdir(parents=True, exist_ok=True)
                os.startfile(path)
        except OSError as error:
            self.status.set(tr(str(error)))

    def setup(self):
        if self.wizard and self.wizard.winfo_exists():
            self.wizard.lift()
            return
        from .gui import App
        self.wizard = tk.Toplevel(self.root)
        app = App(self.wizard, self.ui_language, self.layout)
        if self.dest:
            app.vars['dest'].set(str(self.dest))
        self.wizard_app = app
        app.on_language = self.change_language
        app.on_installed = self.root.destroy
        app.play_button.configure(command=self.play_after_setup)
        self.status.set(tr('Setup / Update is open in its own window. Refresh here when it finishes.'))

    def play_after_setup(self):
        if self.wizard_app and self.wizard_app.model.result == 'ok':
            self.dest = Path(self.wizard_app.model.dest).resolve()
            self.wizard.destroy()
            self.refresh()
            self.play()

    def poll(self):
        try:
            while True:
                kind, value = self.update_install_events.get_nowait()
                if kind == 'progress':
                    done, total, phase = value
                    self.update_message.set(tr(phase))
                    self.update_progress['value'] = done * 100 / total if total else 0
                elif kind == 'ready':
                    self.update_message.set(tr('Checking the new launcher…'))
                    try:
                        self.finish_launcher_update(value)
                        return
                    except (OSError, ValueError, subprocess.SubprocessError) as error:
                        self.update_install_events.put(('error', str(error)))
                else:
                    self.busy = False
                    self.update_cancel = None
                    self.update_now.configure(state='normal')
                    self.update_later.configure(text=tr('Later'))
                    self.update_progress.pack_forget()
                    self.update_message.set(tr('Update did not finish. Your current launcher is available.'))
                    self.status.set(tr(str(value)))
                    self.update_states()
        except queue.Empty:
            pass
        try:
            while True:
                update, error, manual = self.update_events.get_nowait()
                self.update_running = False
                self.check_updates_button.configure(state='normal')
                if update:
                    self.update_info = update
                    self.show_update()
                elif manual:
                    self.status.set(tr('Could not check updates. Try again later.') if error else tr('No newer published setup is available.'))
        except queue.Empty:
            pass
        try:
            while True:
                ok, message = self.events.get_nowait()
                self.busy = False
                self.refresh()
                self.status.set((tr('Finished: ') if ok else tr('Could not finish: ')) + (message if ok else tr(message)))
        except queue.Empty:
            pass
        try:
            while True:
                kind, value = self.dlss_events.get_nowait()
                if kind == 'progress':
                    done, total, phase = value
                    text = tr(phase) + (f' {done * 100 // total}%' if total else '')
                    self.dlss_note.set(text)
                    self.status.set(text)
                    continue
                self.dlss_busy = False
                self.busy = False
                self.dlss_cancel = None
                if kind == 'done':
                    self.status.set(tr('DLSS files installed in upscalers\\streamline.'))
                elif kind == 'cancelled':
                    self.status.set(tr('DLSS download cancelled.'))
                else:
                    self.status.set(tr('Could not download DLSS files: ') + tr(str(value)))
                self.refresh_dlss()
                self.update_states()
        except queue.Empty:
            pass
        if self.wizard_app and not self.wizard.winfo_exists():
            if self.wizard_app.model.result == 'ok':
                self.dest = Path(self.wizard_app.model.dest).resolve()
                if self.remember:
                    try:
                        save_state(install=str(self.dest))
                    except OSError as error:
                        self.status.set(tr('Could not remember game folder: ') + str(error))
                self.refresh()
            self.wizard_app = None
        if self.game and self.game.poll() is not None:
            code = self.game.returncode
            self.game = None
            self.status.set(tr('Game closed.') if code == 0 else tr('Game exited with code ') + f'{code}' + tr('. Check the game’s logs folder.'))
            self.refresh()
        self.update_states()
        self.later(500, self.poll)

    def close(self):
        if self.busy:
            self.status.set(tr('Wait for the current operation to finish, or cancel the update, before closing.'))
            return
        if self.wizard and self.wizard.winfo_exists():
            self.wizard.lift()
            self.status.set(tr('Close the Setup / Update window first.'))
            return
        self.root.destroy()
