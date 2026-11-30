"""The PyoMotion side panel in the Builder component dialog (V2 SRS AD-12).

:func:`attach` puts a :class:`PreviewPanel` to the right of the dialog's
parameter tabs (or, failing that, on a *Preview* tab).  The panel listens to
``EVT_PARAM_CHANGED``, which the dialog's notebook re-posts for a change on
any tab, and redraws after a short pause.  Any failure leaves the dialog as
it was in v1 (FR-140): errors are logged at DEBUG level only.
"""

from __future__ import annotations

import logging
import os
import time
import traceback

import wx

from psychopy_pyomotion.preview import info as info_mod
from psychopy_pyomotion.preview.canvas import PreviewCanvas
from psychopy_pyomotion.preview.info import SESSION_CACHE, Loader, describe
from psychopy_pyomotion.preview.scene import (
    PARAMS, SceneError, auto_scale_mode, make_stim, snapshot,
)
from psychopy_pyomotion.preview.source import (
    PLACEHOLDER_CREDIT, PLACEHOLDER_PATH, choose_source, condition_loop,
    condition_values, nearest_allowed, row_files, row_for_file,
)
from psychopy_pyomotion.preview.values import (
    EMPTY, ParamState, Unresolved, resolve, value_of,
)
from psychopy_pyomotion.preview.window import window_from_settings
from psychopy_pyomotion.parsers import ImportSettings
from psychopy_pyomotion.utils.markers import as_selection, match_selection, split_selection
from psychopy_pyomotion.utils.scramble import segment_lengths
from psychopy_pyomotion.validation import (
    WARNING_RGB, is_off, is_true, parse_marker_color_line,
)

logger = logging.getLogger(__name__)

FILE_CHECKED = ("frameStart", "frameStop", "markerSelection", "specificMarkerColor",
                "temporalSegments", "frameRate")
DEBOUNCE_MS = 200
PLAY_MS = 16

# Remembered for the Builder session (FR-121)
SESSION = {"shown": True}


def _evt_param_changed():
    from psychopy_pyomotion.components.PyoMotion.ctrls import _find_param_ctrls
    pc = _find_param_ctrls()
    return getattr(pc, "EVT_PARAM_CHANGED", None)


def _screen_size(index: int):
    if 0 <= index < wx.Display.GetCount():
        return tuple(wx.Display(index).GetGeometry().GetSize())
    return None


def _kb(n: int) -> str:
    return f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


_SOURCE_LABELS = {"file": "from file", "settings": "set", "format": "format",
                  "assumed": "assumed"}


def _import_line(summary) -> str:
    """Units, vertical axis and frame rate used, and where each came from."""
    info = summary.import_info
    return (f"{info.units} ({_SOURCE_LABELS[info.units_source]}) · "
            f"{info.vertical_axis} up ({_SOURCE_LABELS[info.axis_source]}) · "
            f"{summary.frame_rate:g} Hz ({_SOURCE_LABELS[info.frame_rate_source]})")


def _some(items, limit: int = 3) -> str:
    more = len(items) - limit
    return "; ".join(items[:limit]) + (f"; and {more} more files" if more > 0 else "")


def panel_of(window):
    """The preview panel of the dialog that *window* is in, if any."""
    try:
        return getattr(window.GetTopLevelParent(), "_pyomotion_preview", None)
    except Exception:
        return None


def attach(dlg, element=None):
    """Add the side panel to a component dialog; returns it, or None."""
    try:
        existing = getattr(dlg, "_pyomotion_preview", None)
        if existing:
            return existing
        notebook = getattr(dlg, "ctrls", None)
        if not isinstance(notebook, wx.Notebook):
            return None
        element = element or getattr(notebook, "element", None)
        if element is None or not hasattr(element, "loop_conditions"):
            return None
        panel = _insert_side_panel(dlg, notebook, element)
        if panel is None:
            panel = PreviewPanel(notebook, dlg, element)
            notebook.AddPage(panel, "Preview")
            panel.hosting = "tab"
        dlg._pyomotion_preview = panel
        evt = _evt_param_changed()
        if evt is not None:
            dlg.Bind(evt, panel.on_param_changed)
        dlg.Bind(wx.EVT_ICONIZE, panel.on_iconize)
        panel.refresh_now()
        return panel
    except Exception:
        logger.debug("PyoMotion: no preview panel\n%s", traceback.format_exc())
        return None


def _insert_side_panel(dlg, notebook, element):
    """Notebook and panel side by side in the dialog's main sizer."""
    sizer = getattr(dlg, "mainSizer", None)
    if sizer is None:
        return None
    items = list(sizer.GetChildren())
    index = next((i for i, it in enumerate(items) if it.GetWindow() is notebook), None)
    if index is None:
        return None
    item = items[index]
    proportion, flag, border = item.GetProportion(), item.GetFlag(), item.GetBorder()
    panel = None
    try:
        panel = PreviewPanel(dlg, dlg, element)
        sizer.Detach(notebook)
        row = wx.BoxSizer(wx.HORIZONTAL)
        row.Add(notebook, 1, flag, border)
        row.Add(panel, 0, wx.EXPAND | wx.TOP | wx.BOTTOM | wx.RIGHT, 5)
        sizer.Insert(index, row, proportion, wx.EXPAND)
    except Exception:
        logger.debug("PyoMotion: side panel failed, using a tab\n%s", traceback.format_exc())
        if sizer.GetItem(notebook, recursive=True) is None:
            sizer.Insert(index, notebook, proportion, flag, border)
        if panel:
            panel.Destroy()
        return None
    panel.hosting = "side"
    dlg.Layout()
    dlg.Fit()
    return panel


class PreviewPanel(wx.Panel):
    """MoCap information and the live preview for one component dialog."""

    def __init__(self, parent, dlg, element):
        super().__init__(parent)
        self.dlg, self.element = dlg, element
        self.exp = element.exp
        self.hosting = ""
        self.loader = Loader(SESSION_CACHE)
        self.seed = 1
        self.selected_file: str | None = None   # picked in the file table
        self._table_files: list[str] = []
        self.row_index = 0                    # the preview condition (0-based row)
        self._row_files: list = []            # file of each row (several files)
        self._row_count = 0
        self._rows_by_loop: list = []
        self._loop: int | None = None
        self._selection_raw = ""              # the Marker selection field as typed
        self._updating_files = False
        self.stim = None
        self.window = None
        self.source = None
        self.values: dict = {}
        self.defaults_used: list[str] = []
        self.load_errors: dict[str, Exception] = {}
        self._pending: set[str] = set()
        self._external = None                 # process of the exact preview (FR-150)
        self._requested: set[str] = set()     # loaded once in this dialog
        self._notes: list[str] = []           # notes of the last refresh
        self._offscreen_note = ""
        self._offscreen: set[str] = set()     # names of drawn markers outside the window
        self._list_names: list[str] = []      # marker list rows (names)
        self._list_status: list[str] = []
        self._missing: list[str] = []
        self._list_drawn: list[str] = []      # drawn markers, in selection order
        self._list_editable = False
        self._updating_list = False
        self._defaults = self._default_states()
        self._match_theme(parent)

        self._debounce = wx.Timer(self)
        self._player = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, lambda e: self.refresh_now(), self._debounce)
        self.Bind(wx.EVT_TIMER, self._on_tick, self._player)
        self.Bind(wx.EVT_WINDOW_DESTROY, self._on_destroy)
        self._build()
        self.show_body(SESSION["shown"])

    # ── layout ────────────────────────────────────────────────────────────────
    def _match_theme(self, parent) -> None:
        try:
            notebook = self.dlg.ctrls
            if notebook.GetPageCount() == 0:   # (GetPage(0) would raise a wx assert)
                return
            page = notebook.GetPage(0)
            self.SetBackgroundColour(page.GetBackgroundColour())
            self.SetForegroundColour(page.GetForegroundColour())
        except Exception:
            pass

    def _build(self) -> None:
        mono = wx.Font(wx.FontInfo(self.GetFont().GetPointSize() - 1).Family(wx.FONTFAMILY_TELETYPE))
        outer = wx.BoxSizer(wx.VERTICAL)
        head = wx.BoxSizer(wx.HORIZONTAL)
        self.title = wx.StaticText(self, label="PyoMotion preview")
        self.title.SetFont(self.GetFont().Bold())
        self.toggle = wx.Button(self, label="Hide", style=wx.BU_EXACTFIT)
        self.toggle.SetToolTip("Show or hide the MoCap information and preview")
        self.toggle.Bind(wx.EVT_BUTTON, lambda e: self.show_body(not self.body.IsShown(), relayout=True))
        head.Add(self.title, 1, wx.ALIGN_CENTER_VERTICAL)
        head.Add(self.toggle, 0)
        outer.Add(head, 0, wx.EXPAND | wx.BOTTOM, 4)

        self.body = body = wx.Panel(self)
        body.SetBackgroundColour(self.GetBackgroundColour())
        col = wx.BoxSizer(wx.VERTICAL)
        self.info = wx.StaticText(body, label="")
        self.info.SetFont(mono)
        col.Add(self.info, 0, wx.EXPAND | wx.BOTTOM, 4)

        self.markers = wx.ListCtrl(body, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, size=(-1, 160))
        # "#" holds the tick box and up to 3 digits
        index_width = self.markers.GetTextExtent("000")[0] + self.markers.FromDIP(44)
        for i, (label, width) in enumerate([("#", index_width), ("Marker", 200), ("", 120)]):
            self.markers.InsertColumn(i, label, width=width)
        try:
            self.checkboxes = bool(self.markers.EnableCheckBoxes(True))
        except Exception:
            self.checkboxes = False
        self.markers.Bind(wx.EVT_LIST_ITEM_CHECKED, self.on_marker_checked)
        self.markers.Bind(wx.EVT_LIST_ITEM_UNCHECKED, self.on_marker_checked)
        col.Add(self.markers, 0, wx.EXPAND | wx.BOTTOM, 4)
        self.index_note = wx.StaticText(body, label="")
        self.index_note.SetForegroundColour(wx.Colour(*WARNING_RGB))
        col.Add(self.index_note, 0, wx.EXPAND | wx.BOTTOM, 4)
        self.index_note.Hide()

        self.files = wx.ListCtrl(body, style=wx.LC_REPORT | wx.LC_SINGLE_SEL, size=(-1, 110))
        for i, (label, width) in enumerate([("File", 100), ("Frames", 55), ("Hz", 40),
                                            ("Markers", 60), ("Height", 75), ("Status", 130)]):
            self.files.InsertColumn(i, label, width=width)
        self.files.SetToolTip("The experiment's MoCap files; select one to preview it")
        self.files.Bind(wx.EVT_LIST_ITEM_SELECTED, self.on_file_selected)
        col.Add(self.files, 0, wx.EXPAND | wx.BOTTOM, 4)

        self.canvas = PreviewCanvas(body)
        self.canvas.SetMinSize((-1, self.FromDIP(220)))   # not squeezed by the lists
        col.Add(self.canvas, 1, wx.EXPAND | wx.BOTTOM, 4)

        play = wx.BoxSizer(wx.HORIZONTAL)
        self.play = wx.Button(body, label="▶ Play", style=wx.BU_EXACTFIT)
        self.play.SetToolTip("Play the animation in real time (FR-130)")
        self.play.Bind(wx.EVT_BUTTON, self.on_play)
        self.slider = wx.Slider(body, minValue=0, maxValue=1, value=0)
        self.slider.SetToolTip("Frame of the played range")
        self.slider.Bind(wx.EVT_SLIDER, self.on_slider)
        self.frame_label = wx.StaticText(body, label="", size=(110, -1))
        play.Add(self.play, 0, wx.RIGHT, 4)
        play.Add(self.slider, 1, wx.ALIGN_CENTER_VERTICAL)
        play.Add(self.frame_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 4)
        col.Add(play, 0, wx.EXPAND | wx.BOTTOM, 4)

        cond = wx.BoxSizer(wx.HORIZONTAL)
        self.row_label = wx.StaticText(body, label="Preview condition")
        self.row = wx.SpinCtrl(body, min=1, max=1, initial=1, size=(80, -1))
        self.row.SetToolTip("Conditions row whose values (and file) the preview uses")
        self.row.Bind(wx.EVT_SPINCTRL, self.on_row)
        self.row_count = wx.StaticText(body, label="")
        self.only_file = wx.CheckBox(body, label="only for selected file")
        self.only_file.SetToolTip("Step only through the conditions rows that use the "
                                  "file selected in the table")
        self.only_file.Bind(wx.EVT_CHECKBOX, self.on_only_file)
        for item, border in ((self.row_label, 4), (self.row, 4), (self.row_count, 4)):
            cond.Add(item, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, border)
        cond.AddStretchSpacer()
        cond.Add(self.only_file, 0, wx.ALIGN_CENTER_VERTICAL)
        self._condition_row = cond
        col.Add(cond, 0, wx.EXPAND | wx.BOTTOM, 4)

        tools = wx.BoxSizer(wx.HORIZONTAL)
        self.exact = wx.Button(body, label="PsychoPy window", style=wx.BU_EXACTFIT)
        self.exact.SetToolTip("Show these settings in a real PsychoPy window (separate "
                              "process, exact rendering; Esc closes it) (FR-150)")
        self.exact.Bind(wx.EVT_BUTTON, self.on_exact)
        tools.Add(self.exact, 0, wx.RIGHT, 8)
        tools.AddStretchSpacer()
        col.Add(tools, 0, wx.EXPAND | wx.BOTTOM, 4)

        self.notes = wx.StaticText(body, label="")
        col.Add(self.notes, 0, wx.EXPAND)
        body.SetSizer(col)
        outer.Add(body, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.files.Hide()

    def show_body(self, shown: bool, relayout: bool = False) -> None:
        """Show / hide the information and preview (FR-121)."""
        SESSION["shown"] = shown
        self.body.Show(shown)
        self.toggle.SetLabel("Hide" if shown else "Show preview")
        self.title.Show(shown)
        if not shown:
            self.pause()
        if relayout:
            self._relayout()
            if shown:
                self.refresh_now()

    def _make_room(self) -> None:
        """Make the dialog taller (up to the screen's height) when the panel
        needs it, rather than squeeze the preview.  Never shrinks it."""
        sizer = getattr(self.dlg, "mainSizer", None) if self else None
        if sizer is None or self.hosting != "side":
            return
        need, have = sizer.GetMinSize(), self.dlg.GetClientSize()
        index = wx.Display.GetFromWindow(self.dlg)
        screen = wx.Display(max(index, 0)).GetClientArea()
        width = max(have.width, min(need.width, screen.width))
        height = max(have.height, min(need.height, screen.height - 40))
        if (width, height) != (have.width, have.height):
            self.dlg.SetClientSize((width, height))
            self.dlg.Layout()

    def _relayout(self) -> None:
        self.Layout()
        try:
            if self.hosting == "side":
                self.dlg.Layout()
                self.dlg.Fit()
            else:
                self.GetParent().Layout()
        except Exception:
            pass

    # ── reading the dialog ───────────────────────────────────────────────────
    def _default_states(self) -> dict:
        try:
            fresh = type(self.element)(self.exp, self.element.parentName)
            return {n: ParamState(p.val, "constant", p.valType)
                    for n, p in fresh.params.items() if n in PARAMS}
        except Exception:
            return {}

    def read_states(self) -> dict[str, ParamState]:
        """Current values of the dialog's fields (the component's params are
        not touched: Cancel must still discard every change, FR-141)."""
        ctrls = getattr(self.dlg, "paramCtrls", {}) or {}
        states = {}
        for name in PARAMS:
            param = self.element.params.get(name)
            if param is None:
                continue
            val, updates = param.val, param.updates
            pc = ctrls.get(name)
            if pc is not None:
                try:
                    val = pc.getValue()
                    upd = getattr(pc, "updateCtrl", None)
                    if upd:
                        choices = getattr(upd, "_choices", None)
                        updates = choices[upd.GetSelection()] if choices else pc.getUpdates()
                except Exception:
                    pass
            states[name] = ParamState(val, updates or "constant", param.valType)
        return states

    def _rows(self):
        try:
            rows_by_loop, _ = self.element.loop_conditions()
        except Exception:
            rows_by_loop = []
        return rows_by_loop

    # ── refresh ─────────────────────────────────────────────────────────────
    def on_param_changed(self, evt) -> None:
        evt.Skip()
        if self:
            self.seed += 1          # new scramble / noise, as in a new trial (FR-115)
            self._debounce.StartOnce(DEBOUNCE_MS)

    def schedule_refresh(self, delay: int = DEBOUNCE_MS) -> None:
        if self:
            self._debounce.StartOnce(max(delay, 1))

    def refresh_now(self) -> None:
        """Re-read the dialog and redraw (FR-112)."""
        if not self or not self.body.IsShown():
            return
        try:
            self._refresh()
        except Exception as exc:
            logger.debug("PyoMotion preview failed\n%s", traceback.format_exc())
            self.canvas.set_message(f"Preview unavailable: {exc}")

    def _refresh(self) -> None:
        states = self.read_states()
        rows_by_loop = self._rows()
        root = self.element.experiment_folder()
        all_rows = [r for rows in rows_by_loop for r in rows]
        mocap = states.get("mocapData", ParamState(""))
        self.source = source = choose_source(
            mocap.val, mocap.updates, all_rows if rows_by_loop else None, root,
            selected=self.selected_file)
        several = len(source.files) > 1
        loop = condition_loop(rows_by_loop, source.column if several else None)
        loop_rows = rows_by_loop[loop] if loop is not None else []
        self._row_count = len(loop_rows)
        self._rows_by_loop, self._loop = rows_by_loop, loop
        self._selection_raw = str(states.get("markerSelection", ParamState("")).val).strip()
        self._row_files = row_files(loop_rows, source.column, root) if several else []
        self.row_index = max(0, min(self.row_index, len(loop_rows) - 1))
        if several:      # the condition follows the selected file
            self.selected_file = source.path
            self.row_index = row_for_file(self._row_files, self.row_index, source.path)
        row = condition_values(rows_by_loop, loop, self.row_index)
        self._show_condition()
        self.values, self.defaults_used = resolve(
            {n: s for n, s in states.items() if n != "mocapData"}, self._defaults, row)
        self.window = window_from_settings(self.exp.settings.params, _screen_size)

        waiting = self._load([p for p in ([source.path] if source.path else []) + source.files])
        self._show_info()
        self.revalidate()
        if source.path is None:
            self.stim = None
            self._show_offscreen(None)
            self.canvas.set_scene(None)
            self.canvas.set_message(source.note)
            self._show_notes([])
            return
        if waiting:     # (all of them: together they set the 'all files' scale)
            first = source.path if source.path in waiting else sorted(waiting)[0]
            self.canvas.set_message(f"Loading {os.path.basename(first)} …")
            return
        if source.path in self.load_errors:
            self.canvas.set_message(str(self.load_errors[source.path]))
            return
        self.canvas.set_banner(self._banner())
        playing = self._player.IsRunning()
        frame = self.slider.GetValue()
        try:
            self.stim, notes = make_stim(self.values, source, self.window, SESSION_CACHE.get,
                                         seed=self.seed, placeholder_names=self._placeholder_names(),
                                         preload=self._preload())
            loaded = len(self.known_files())
            if several and loaded < len(source.files) \
                    and auto_scale_mode(self._value("autoScale", "all files")) == "all files":
                notes.append(f"The 'all files' scale is from {loaded} of "
                             f"{len(source.files)} files (the others aren't available).")
            n = self.stim._data.n_frames
            self.slider.SetRange(0, max(n - 1, 1))
            self.stim.seek(min(frame, n - 1))
            scene = snapshot(self.stim, self.window, notes)
        except SceneError as exc:
            self.pause()
            self._show_offscreen(None)
            self.canvas.set_message(str(exc))
            self._show_notes([])
            return
        self.canvas.set_scene(scene)
        self._show_frame(scene)
        self._show_notes(scene.notes)
        self._show_offscreen(scene)
        if playing:
            self._player_t = time.perf_counter()
            self.stim.update(self._player_t)

    def import_settings(self) -> ImportSettings | None:
        """The component's import settings (None if they aren't valid yet:
        the dialog says why)."""
        try:
            return ImportSettings.make(self._value("fileUnits"), self._value("verticalAxis"),
                                       self._value("frameRate"))
        except ValueError:
            return None

    def _settings_for(self, path) -> ImportSettings | None:
        # the placeholder walker is always read as it is
        return None if str(path) == str(PLACEHOLDER_PATH) else self.import_settings()

    def _peek(self, path):
        return SESSION_CACHE.peek(path, self._settings_for(path))

    def _preload(self):
        """Loaded files of a several-file experiment (for its common scale)."""
        if self.source is None or len(self.source.files) < 2:
            return None
        return self.known_files()

    # the preview condition (FR-117)
    def _rows_of_selected_file(self) -> list[int]:
        return [i for i, f in enumerate(self._row_files) if f == self.selected_file]

    def _show_condition(self) -> None:
        n, several = self._row_count, bool(self._row_files)
        for item in (self.row_label, self.row, self.row_count):
            item.Show(n > 0)
        self.only_file.Show(n > 0 and several)
        if not n:
            return
        self.row.SetRange(1, n)
        self.row.SetValue(self.row_index + 1)
        text = f"of {n}"
        own = self._rows_of_selected_file()
        if several and self.only_file.GetValue() and self.row_index in own:
            text = f"· {own.index(self.row_index) + 1} of {len(own)} for this file"
        self.row_count.SetLabel(text)
        self.body.Layout()

    def on_row(self, _evt=None) -> None:
        """Show another condition; the file table follows its file."""
        wanted = self.row.GetValue() - 1
        if self._row_files and self.only_file.GetValue():
            wanted = nearest_allowed(self._rows_of_selected_file(), wanted, self.row_index)
        if wanted == self.row_index:
            self.row.SetValue(self.row_index + 1)
            return
        self.row_index = wanted
        path = self._row_files[wanted] if wanted < len(self._row_files) else None
        if path is not None and path != self.selected_file:
            self.selected_file = path
            self.slider.SetValue(0)
        self.seed += 1
        self.refresh_now()

    def on_only_file(self, _evt=None) -> None:
        self._show_condition()

    def on_file_selected(self, evt) -> None:
        """Preview the file picked in the table; the condition moves to a row
        that uses it."""
        evt.Skip()
        index = evt.GetIndex()
        if self._updating_files or not 0 <= index < len(self._table_files):
            return
        path = self._table_files[index]
        if self.source is not None and path == self.source.path:
            return
        self.selected_file = path
        self.seed += 1
        self.slider.SetValue(0)
        wx.CallAfter(self.refresh_now)

    def _placeholder_names(self):
        data = self._peek(PLACEHOLDER_PATH)
        return list(data.marker_names) if data is not None else []

    def _banner(self) -> str:
        if self.source is None or not self.source.is_placeholder:
            return ""
        return f"Placeholder walker: {self.source.note}"

    # ── loading (AD-16) ───────────────────────────────────────────────────────
    def _load(self, paths) -> set[str]:
        """Start loading files that aren't cached; returns those still loading."""
        waiting = set()
        for i, path in enumerate(dict.fromkeys(paths)):
            if path in self.load_errors or self._peek(path) is not None:
                continue
            if i > 0 and path in self._requested and path not in self._pending:
                continue    # evicted from the cache: don't reload it in a loop
            try:
                if not os.path.isfile(path):
                    self.load_errors[path] = FileNotFoundError(f"No file named {path}")
                    continue
            except Exception:
                continue
            waiting.add(path)
            if path not in self._pending:
                self._pending.add(path)
                self._requested.add(path)
                future = self.loader.submit(path, self._settings_for(path))
                future.add_done_callback(lambda f, p=path: wx.CallAfter(self._loaded, p, f))
        return waiting

    def _loaded(self, path, future) -> None:
        if not self:
            return
        self._pending.discard(path)
        if future.cancelled():
            return
        exc = future.exception()
        if exc is not None:
            self.load_errors[path] = exc
        self.schedule_refresh(1)

    # ── information (FR-100 – FR-103) ───────────────────────────────────────
    def _per_condition(self) -> bool:
        return is_true(self._value("perConditionSelection", False))

    def _summary(self, path) -> info_mod.FileSummary:
        # A per-condition selection belongs to the previewed file only
        per = self._per_condition()
        other = per and self.source is not None and path != self.source.path
        return describe(path, self._peek(path), self._value("frameStart", 0),
                        self._value("frameStop"), "" if other else self._selection_text(),
                        error=self.load_errors.get(path))

    def _value(self, name, default=None):
        v = self.values.get(name, EMPTY)
        return default if v is EMPTY else v

    def _selection_text(self) -> str:
        return as_selection(self._value("markerSelection", ""))

    def _show_info(self) -> None:
        source = self.source
        lines, rows, drawn, editable = [], [], [], False
        several = source is not None and len(source.files) > 1
        if source is not None and source.path and not source.is_placeholder:
            s = self._summary(source.path)
            if s.status == info_mod.MISSING or (s.status == info_mod.UNREADABLE and s.path in self.load_errors):
                lines.append(f"{s.name}: {s.error}")
            elif self._peek(source.path) is None:
                lines.append(f"{s.name} · loading …")
            else:
                lines += [
                    f"{s.name} · {s.format} · {_kb(s.size_bytes)}",
                    f"{s.n_frames} frames @ {s.frame_rate:g} Hz · {s.duration:.2f} s · {s.n_markers} markers",
                    f"played {s.first}–{s.stop}: {s.played_frames} frames · "
                    f"{s.played_duration:.2f} s · {len(s.selected)} markers drawn",
                    f"figure height {s.height_mm:.0f} mm · "
                    + (f"{100 * s.missing_share:.1f} % missing in {len(s.missing)} markers"
                       if s.missing else "no missing data"),
                ]
                if s.import_info is not None:
                    lines.insert(1, _import_line(s))
                if s.never_recorded:
                    lines.append("⚠ never recorded here: " + ", ".join(
                        s.marker_names[m] for m in s.never_recorded[:5])
                        + (" …" if len(s.never_recorded) > 5 else ""))
                if s.status != info_mod.OK:
                    lines.append(f"⚠ {s.status}"
                                 + (f": {', '.join(s.unknown)}" if s.unknown else ""))
                segments = self._segment_line(s)
                if segments:
                    lines.append(segments)
                rows = [(str(i), name, f"{s.missing[i]} frames missing" if i in s.missing else "")
                        for i, name in enumerate(s.marker_names)]
                drawn = [s.marker_names[i] for i in s.selected]
                editable = not self._selection_is_code()
                several_shared = several and not self._per_condition()
                shared = self.picker_names() if several_shared else []
                if shared:      # Marker selection applies to every file
                    gaps = {r[1]: r[2] for r in rows}
                    rows = [(self._shared_index(n), n, gaps.get(n, "")) for n in shared]
                    drawn = self._chosen(shared)
                elif several_shared:
                    editable = False       # the files share no marker names
        elif source is not None and source.is_placeholder:
            lines.append("Placeholder walker (CMU 07_11, one gait cycle, 14 markers)")
            if source.note:
                lines.append(source.note)
            data = self._peek(source.path)
            if data is not None:           # files chosen by code: the placeholder's markers
                from psychopy_pyomotion.preview.scene import placeholder_selection
                kept, _ = placeholder_selection(self._selection_text(), list(data.marker_names))
                drawn = split_selection(kept) or list(data.marker_names)
                rows = [(str(i), n, "") for i, n in enumerate(data.marker_names)]
        self.info.SetLabel("\n".join(lines))
        self._show_markers(rows, drawn, editable)
        self._show_index_note(several and not self._per_condition()
                              and any(not r[0] for r in rows))
        self._show_files(source.files if several else [])
        self.body.Layout()
        wx.CallAfter(self._make_room)

    def _show_index_note(self, hidden: bool) -> None:
        """Say why the index column has gaps (several files, shared markers)."""
        self.index_note.Show(hidden)
        if hidden:
            self.index_note.SetLabel(
                "⚠ Some indices are hidden because they differ between files; select "
                "those markers by name, or use Per-condition marker selection to see "
                "each file's indices.")
            self.index_note.Wrap(max(self.canvas.GetSize()[0], 300))

    def _segment_line(self, summary) -> str:
        """Length of the temporal scramble's segments, in the recording."""
        if not is_true(self._value("temporalScramble", False)):
            return ""
        try:
            k = int(float(self._value("temporalSegments", 10)))
        except (TypeError, ValueError, OverflowError):
            return ""
        n = summary.played_frames
        if not 2 <= k <= n:
            return ""
        lengths = segment_lengths(n, k)
        frames = f"{lengths[0]}" if n % k == 0 else f"{lengths[-1]}–{lengths[0]}"
        return f"{k} time segments · {frames} frames · {summary.played_duration / k:.2f} s each"

    def _show_files(self, files) -> None:
        self.files.Show(bool(files))
        # two lists: keep the marker list shorter so the dialog stays on screen
        self.markers.SetMinSize((-1, self.FromDIP(110 if files else 160)))
        self._updating_files = True
        try:
            if files != self._table_files:
                self.files.DeleteAllItems()
                for i, path in enumerate(files):
                    self.files.InsertItem(i, os.path.basename(path))
                self._table_files = list(files)
            tallest = 0.0
            for i, path in enumerate(files):
                s = self._summary(path)
                loading = path in self._pending
                cells = [str(s.n_frames) if s.n_frames else "",
                         f"{s.frame_rate:g}" if s.frame_rate else "",
                         str(s.n_markers) if s.n_markers else "",
                         f"{s.height_mm:.0f} mm" if s.height_mm else "",
                         "loading …" if loading else s.status]
                for c, text in enumerate(cells, start=1):
                    self.files.SetItem(i, c, text)
                bad = not loading and s.status != info_mod.OK
                self.files.SetItemTextColour(
                    i, wx.Colour(200, 60, 50) if bad else self.files.GetForegroundColour())
                if s.status == info_mod.OK:
                    tallest = max(tallest, s.height_mm)
                if self.source is not None and path == self.source.path \
                        and not self.files.IsSelected(i):
                    self.files.Select(i)
                    self.files.EnsureVisible(i)
        finally:
            self._updating_files = False
        if files and tallest:
            label = self.info.GetLabel()
            self.info.SetLabel(label + f"\n{len(files)} files · tallest figure {tallest:.0f} mm"
                               + (" (sets the 'all files' scale)"
                                  if str(self._value("autoScale", "")).lower() == "all files" else ""))

    def _show_frame(self, scene) -> None:
        self.slider.SetValue(scene.frame)
        self.frame_label.SetLabel(f"frame {scene.frame} · {scene.time:.2f} s")

    def _show_notes(self, notes) -> None:
        lines = []
        if self.defaults_used:
            labels = [getattr(self.element.params.get(n), "label", n) for n in self.defaults_used]
            lines.append("Defaults used (variables): " + ", ".join(labels))
        lines += list(notes)
        self._notes = lines
        self._set_notes_label()

    def _set_notes_label(self) -> None:
        lines = self._notes + ([self._offscreen_note] if self._offscreen_note else [])
        self.notes.SetLabel("\n".join(lines))
        self.notes.Wrap(max(self.canvas.GetSize()[0], 300))
        self.canvas.SetToolTip(PLACEHOLDER_CREDIT if self.source and self.source.is_placeholder else "")
        self.body.Layout()

    # ── dialog checks against the files (FR-104) ────────────────────────────
    def known_files(self) -> list[str]:
        """Files whose contents the dialog can check now (loaded, real files)."""
        source = self.source
        if source is None:
            return []
        files = source.files or ([source.path] if source.path and not source.is_placeholder else [])
        return [f for f in files if self._peek(f) is not None]

    def check_field(self, field: str, value, get) -> tuple[str | None, bool]:
        """(message, allowed) for a field, checked against the loaded files."""
        files = self.known_files()
        if not files or field not in FILE_CHECKED:
            return None, True
        text = str(value).strip()
        if field == "markerSelection" and is_true(get("perConditionSelection")):
            return self._check_conditions(text)
        if text.startswith("$"):
            return None, True
        if field == "temporalSegments":
            return self._check_segments(files, text)
        if field == "frameRate":
            notes = [n for f in files for n in self._peek(f).info.notes]
            return (" ".join(dict.fromkeys(notes)), True) if notes else (None, True)
        start = value if field == "frameStart" else get("frameStart")
        stop = value if field == "frameStop" else get("frameStop")
        selection = value if field == "markerSelection" else get("markerSelection")
        if field == "markerSelection":
            return self._check_shared_selection(files, text)
        if field == "specificMarkerColor":
            names = set()
            for f in files:
                names.update(self._peek(f).marker_names)
            unknown = []
            for line in text.splitlines():
                try:
                    name, _ = parse_marker_color_line(line.strip())
                except ValueError:
                    continue
                if name not in names:
                    unknown.append(name)
            if unknown:
                return (f"Specific marker color: {', '.join(unknown)} not in the MoCap "
                        "data; the global colour is used for them."), True
            return None, True
        bad = []
        for f in files:
            s = describe(f, self._peek(f), start, stop, "")
            if field in ("frameStart", "frameStop") and s.status == info_mod.RANGE_OUT_OF_BOUNDS:
                bad.append(f"{s.name} has {s.n_frames} frames")
        if not bad:
            return None, True
        return "Frame range outside the file: " + "; ".join(bad) + ".", False

    def _check_shared_selection(self, files, text) -> tuple[str | None, bool]:
        """One selection for every file: each marker must be in all of them."""
        bad = []
        for f in files:
            _, missing = match_selection(text, self._peek(f).marker_names)
            if missing:
                bad.append(f"{os.path.basename(f)} ({', '.join(missing)})")
        if bad:
            return "Markers not in " + _some(bad) + ". Use names or indices from the file.", False
        return None, True

    def _check_conditions(self, text) -> tuple[str | None, bool]:
        """Per-condition selection: every condition's markers must be in its
        file."""
        source = self.source
        if source is None or source.is_placeholder:
            return None, True
        count = len(self._rows_by_loop[self._loop]) if self._loop is not None else 0
        bad = []
        for i in range(max(count, 1)):
            row = condition_values(self._rows_by_loop, self._loop if count else None, i)
            try:
                value = value_of(ParamState(text, "constant", "str"), row)
            except Unresolved:
                continue                      # code the preview can't evaluate
            selection = "" if value is EMPTY else as_selection(value)
            f = self._row_files[i] if self._row_files else source.path
            data = self._peek(f) if f else None
            if data is None:
                continue
            _, missing = match_selection(selection, data.marker_names)
            if missing:
                where = f"condition {i + 1}, " if count else ""
                bad.append(f"{where}{os.path.basename(f)} ({', '.join(missing)})")
        if bad:
            return "Markers not in the file: " + _some(list(dict.fromkeys(bad))) + ".", False
        return None, True

    def _check_segments(self, files, text) -> tuple[str | None, bool]:
        """Too many time segments for a file (not allowed), or segments of
        unequal length (a note)."""
        states = self.read_states()      # the frame range is on another tab

        def current(name):
            return states[name].val if name in states else None

        if is_off(current("temporalScramble")):
            return None, True
        try:
            k = int(float(text))
        except (ValueError, OverflowError):
            return None, True
        too_many, uneven = [], []
        for f in files:
            s = describe(f, self._peek(f), current("frameStart"), current("frameStop"), "")
            n = s.played_frames
            if s.status == info_mod.RANGE_OUT_OF_BOUNDS or n <= 0 or k < 2:
                continue
            if k > n:
                too_many.append(f"{s.name} plays {n} frames")
            elif n % k:
                lengths = segment_lengths(n, k)
                longer = lengths.count(lengths[0])
                uneven.append(f"{s.name} ({n} frames: {longer} of {lengths[0]}, "
                              f"{k - longer} of {lengths[-1]})")
        if too_many:
            return "More time segments than frames: " + _some(too_many) + ".", False
        if uneven:
            return (f"{k} time segments aren't equal in length for " + _some(uneven)
                    + ". Every frame still plays once."), True
        return None, True

    def revalidate(self) -> None:
        """Re-run the checks of the file-dependent fields (files may have loaded)."""
        ctrls = getattr(self.dlg, "paramCtrls", {}) or {}
        for name in FILE_CHECKED:
            pc = ctrls.get(name)
            vc = getattr(pc, "valueCtrl", None)
            if vc is None or not hasattr(vc, "validate"):
                continue
            try:
                vc.validate()
                vc.styleValid()
                if getattr(vc, "warnings", None) is not None:
                    vc.warnings.showWarning()
            except Exception:
                logger.debug("PyoMotion: revalidate %s failed", name, exc_info=True)

    # ── controls ──────────────────────────────────────────────────────────────
    def on_slider(self, _evt=None) -> None:
        if self.stim is None:
            return
        self.stim.seek(self.slider.GetValue())
        self._player_t = time.perf_counter()
        if self._player.IsRunning():
            self.stim.update(self._player_t)
        self._redraw()

    def _redraw(self) -> None:
        try:
            scene = snapshot(self.stim, self.window)
        except SceneError as exc:
            self.pause()
            self.canvas.set_message(str(exc))
            return
        self.canvas.set_scene(scene)
        self._show_frame(scene)
        self._show_offscreen(scene)
        return scene

    # playback (FR-130 – FR-133)
    def on_play(self, _evt=None) -> None:
        if self._player.IsRunning():
            self.pause()
            return
        if self.stim is None:
            return
        if self.stim.is_finished:
            self.stim.seek(0)
        self.stim.update(time.perf_counter())
        self._player.Start(PLAY_MS)
        self.play.SetLabel("❚❚ Pause")

    def pause(self) -> None:
        if self._player.IsRunning():
            self._player.Stop()
        if self:
            self.play.SetLabel("▶ Replay" if self.stim is not None and self.stim.is_finished else "▶ Play")

    def _on_tick(self, _evt) -> None:
        if not self or self.stim is None:
            self._player.Stop()
            return
        self.stim.update(time.perf_counter())
        scene = self._redraw()
        if scene is not None and scene.finished:
            self.pause()

    def on_iconize(self, evt) -> None:
        evt.Skip()
        if evt.IsIconized():
            self.pause()

    def _on_destroy(self, evt) -> None:
        if evt.GetEventObject() is self:
            self._player.Stop()
            self._debounce.Stop()
            self.loader.shutdown()
            self.close_external()
        evt.Skip()

    # exact preview in a PsychoPy window (FR-150)
    def on_exact(self, _evt=None) -> None:
        if self.source is None or self.source.path is None or self.window is None:
            return
        from psychopy_pyomotion.preview.external import launch
        from psychopy_pyomotion.preview.scene import stim_kwargs
        try:
            kwargs, _ = stim_kwargs(self.values, self.source, self._placeholder_names(),
                                    self._preload())
        except SceneError as exc:
            wx.MessageBox(str(exc), "PsychoPy window", parent=self)
            return
        self.close_external()
        try:
            screen = int(float(self.exp.settings.params["Screen"].val)) - 1
        except Exception:
            screen = 0
        frame = self.stim._current_frame if self.stim is not None else 0
        self._external = launch(cwd=self.element.experiment_folder(), mocap_path=self.source.path,
                                kwargs=kwargs, window=self.window, screen=max(screen, 0),
                                seed=self.seed, frame=int(frame))

    def close_external(self) -> None:
        proc, self._external = self._external, None
        if proc is not None and proc.poll() is None:
            proc.terminate()

    # marker picker (FR-105)
    def picker_names(self) -> list[str]:
        """Markers that can be chosen: the file's, or those all files share."""
        files = self.known_files()
        if not files:
            return []
        names = list(self._peek(files[0]).marker_names)
        for f in files[1:]:
            others = set(self._peek(f).marker_names)
            names = [n for n in names if n in others]
        return names

    def _shared_index(self, name: str) -> str:
        """The marker's index if it is the same in every loaded file."""
        indices = {list(self._peek(f).marker_names).index(name) for f in self.known_files()}
        return str(indices.pop()) if len(indices) == 1 else ""

    def _selection_is_code(self) -> bool:
        return self._selection_raw.startswith("$") or "markerSelection" in self.defaults_used

    def _chosen(self, names: list[str]) -> list[str]:
        """The selected markers (in selection order) among *names*."""
        current = self._selection_text()
        if not current.strip():
            return list(names)
        shown = self._peek(self.source.path)
        data = shown if shown is not None else self._peek(self.known_files()[0])
        found, missing = match_selection(current, data.marker_names)
        picked = [data.marker_names[i] for i in found] + [i for i in missing if i in names]
        return [n for n in picked if n in names]

    # the marker list (FR-105): ticks write Marker selection
    def _show_markers(self, rows, drawn, editable) -> None:
        names = [r[1] for r in rows]
        self._updating_list = True
        try:
            if names != self._list_names:
                self.markers.DeleteAllItems()
                for index, name, _ in rows:
                    i = self.markers.InsertItem(self.markers.GetItemCount(), index)
                    self.markers.SetItem(i, 1, name)
                self._list_status = [None] * len(rows)
            self._list_names = names
            self._list_drawn = list(drawn)
            self._list_editable = editable and self.checkboxes
            self._missing = [r[2] for r in rows]
            for i, name in enumerate(names):
                if self.checkboxes:
                    # the index can change while the names stay (another file,
                    # or more files have loaded)
                    if self.markers.GetItemText(i, 0) != rows[i][0]:
                        self.markers.SetItem(i, 0, rows[i][0])
                    if self.markers.IsItemChecked(i) != (name in drawn):
                        self.markers.CheckItem(i, name in drawn)
                else:
                    self.markers.SetItem(i, 0, ("● " if name in drawn else "   ") + rows[i][0])
            self._update_marker_status()
        finally:
            self._updating_list = False
        self.markers.Show(bool(rows))
        tip = ("Markers in the file; tick the ones to draw (writes Marker selection). "
               "⚠ = outside the window in the shown frame")
        if not self._list_editable:
            tip = ("Markers; ticked = drawn. Marker selection is set by code, so it can't be "
                   "changed here. ⚠ = outside the window in the shown frame")
        self.markers.SetToolTip(tip)

    def _update_marker_status(self) -> None:
        for i, name in enumerate(self._list_names):
            status = "⚠" if name in self._offscreen else self._missing[i]
            if self._list_status[i] != status:
                self._list_status[i] = status
                self.markers.SetItem(i, 2, status)
                self.markers.SetItemTextColour(
                    i, wx.Colour(*WARNING_RGB) if name in self._offscreen
                    else self.markers.GetForegroundColour())

    def _show_offscreen(self, scene) -> None:
        """Mark the markers outside the window in the shown frame (FR-119);
        called for every redraw, so it follows playback and the slider."""
        offscreen, unlisted, noise = set(), 0, 0
        if scene is not None and scene.positions is not None and not scene.finished:
            listed = set(self._list_names)
            for name, is_out in zip(scene.names, scene.offscreen_markers):
                if is_out and name in listed:
                    offscreen.add(name)
                elif is_out:
                    unlisted += 1
            noise = scene.offscreen_noise
        if offscreen != self._offscreen:
            self._offscreen = offscreen
            self._update_marker_status()
        parts = [f"{n} {kind}{'s' if n != 1 else ''}"
                 for n, kind in ((unlisted, "marker"), (noise, "noise marker")) if n]
        note = f"⚠ {' and '.join(parts)} off screen" if parts else ""
        if note != self._offscreen_note:
            self._offscreen_note = note
            self._set_notes_label()
            self.body.Layout()

    def on_marker_checked(self, evt) -> None:
        if self._updating_list:
            return
        names = self._list_names
        ticked = [n for i, n in enumerate(names) if self.markers.IsItemChecked(i)]
        if not self._list_editable or not ticked:
            wx.Bell()                    # set by code, or nothing would be drawn
            wx.CallAfter(self._restore_checks)
            return
        # keep the current order, then add new markers in file order
        ordered = [n for n in self._list_drawn if n in ticked] + \
                  [n for n in ticked if n not in self._list_drawn]
        self._list_drawn = ordered
        self.set_field("markerSelection", "" if len(ordered) == len(names) else ", ".join(ordered))

    def _restore_checks(self) -> None:
        if not self:
            return
        self._updating_list = True
        try:
            for i, name in enumerate(self._list_names):
                self.markers.CheckItem(i, name in self._list_drawn)
        finally:
            self._updating_list = False

    def set_field(self, name: str, text: str) -> None:
        """Write a dialog field (as if typed; Cancel discards it, FR-141)."""
        pc = (getattr(self.dlg, "paramCtrls", {}) or {}).get(name)
        if pc is None:
            return
        pc.valueCtrl.setValue(text)
        pc.valueCtrl.onChange()
