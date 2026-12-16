"""Filter Builder (live): pilih jenis filter dan isi kondisinya, hasil langsung tampil.

Tidak ada nama aktivitas/kolom yang ditanam dan tidak ada preset: semua pilihan dibaca
dari log yang dimuat. Setiap perubahan pada form otomatis menghitung ulang hasilnya.
"""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import results
from filters import (ATTR_OPS, FILTER_TYPES, OPERATORS, WEEKDAYS, FilterError, apply_filters,
                     available_options, column_values)
from worker import run_async

MAX_ROWS = 2000
UNITS = [(u, u) for u in ("hari", "jam", "menit", "detik")]
MODE_KEEP, MODE_REMOVE = "Pertahankan (keep)", "Buang (remove)"


def _act(key="activity", label="Aktivitas", required=True):
    return {"key": key, "label": label, "kind": "multi", "source": "activities",
            "required": required, "width": 30}


def _lc(key="lifecycle", label="Lifecycle"):
    return {"key": key, "label": label, "kind": "multi", "source": "lifecycles", "width": 14}


def _choice(key, label, choices, **extra):
    return {"key": key, "label": label, "kind": "choice", "choices": choices, **extra}


_VALUE_OPS = {"contains", "regex", ">", ">=", "<", "<="}
_UNIT_FIELD = _choice("unit", "Satuan", UNITS)

# Definisi field per jenis filter. kind: multi | colvalues | choice | int | num | text |
# bool | col. "when" = field hanya tampil bila field lain bernilai tertentu.
FIELDS = {
    "contains": [_act(), _choice("match", "Syarat", [("Salah satu (any)", "any"), ("Semua (all)", "all")]),
                 _lc()],
    "endpoint": [_choice("position", "Posisi", [("Akhir trace", "end"), ("Awal trace", "start")]),
                 _act(), _lc()],
    "occurrence": [_act(required=False), _lc(),
                   _choice("operator", "Operator", [(o, o) for o in OPERATORS]),
                   {"key": "count", "label": "Jumlah", "kind": "int", "default": 2}],
    "same_resource": [_act(required=False), _lc(),
                      {"key": "count", "label": "Min. kali", "kind": "int", "default": 2}],
    "follows": [_act("first", "Aktivitas 1"), _lc("first_lifecycle", "Lifecycle 1"),
                _act("second", "Aktivitas 2"), _lc("second_lifecycle", "Lifecycle 2"),
                {"key": "directly", "label": "Harus bertetangga", "kind": "bool"},
                {"key": "max_gap", "label": "Jeda maks (kosong=bebas)", "kind": "num"},
                _choice("gap_unit", "Satuan jeda", UNITS)],
    "elapsed": [_act("first", "Dari aktivitas"), _lc("first_lifecycle", "Lifecycle awal"),
                _act("second", "Sampai aktivitas"), _lc("second_lifecycle", "Lifecycle akhir"),
                {"key": "min", "label": "Waktu min", "kind": "num"},
                {"key": "max", "label": "Waktu maks", "kind": "num"}, _UNIT_FIELD],
    "duration": [{"key": "min", "label": "Durasi min", "kind": "num"},
                 {"key": "max", "label": "Durasi maks", "kind": "num"}, _UNIT_FIELD],
    "time_range": [{"key": "start", "label": "Mulai (YYYY-MM-DD)", "kind": "text"},
                   {"key": "end", "label": "Akhir (YYYY-MM-DD)", "kind": "text"},
                   _choice("how", "Cakupan",
                           [("Seluruh case di dalam rentang", "contained"), ("Beririsan", "intersecting"),
                            ("Mulai di dalam rentang", "start_in"), ("Selesai di dalam rentang", "end_in")])],
    "variant": [_choice("by", "Pilih varian", [
                    ("N varian teratas (top N)", "top_n"), ("Varian dengan minimal N case", "min_cases"),
                    ("Varian dengan minimal P% case", "min_percent"),
                    ("Varian teratas penutup P% case", "coverage")]),
                {"key": "n", "label": "N", "kind": "int", "default": 5,
                 "when": {"by": {"top_n", "min_cases"}}},
                {"key": "percent", "label": "P (%)", "kind": "num", "default": "80", "required": True,
                 "when": {"by": {"min_percent", "coverage"}}}],
    "calendar": [_choice("anchor", "Waktu yang dicek", [
                    ("Awal case", "start"), ("Akhir case", "end"), ("Salah satu event", "any")]),
                 {"key": "weekdays", "label": "Hari", "kind": "multi", "source": "weekdays", "width": 22},
                 {"key": "hour_from", "label": "Jam dari (0-23)", "kind": "num"},
                 {"key": "hour_to", "label": "Jam sampai (0-23)", "kind": "num"}],
    "attribute": [
        {"key": "column", "label": "Kolom", "kind": "col"},
        _choice("op", "Kondisi", list((label, key) for key, label in ATTR_OPS.items())),
        {"key": "values", "label": "Nilai", "kind": "colvalues", "required": True,
         "when": {"op": {"in"}}},
        {"key": "value", "label": "Nilai / pola", "kind": "text", "required": True,
         "when": {"op": _VALUE_OPS}},
        {"key": "min", "label": "Minimum", "kind": "text", "when": {"op": {"between"}}},
        {"key": "max", "label": "Maksimum", "kind": "text", "when": {"op": {"between"}}},
        _choice("level", "Level", [("Case", "case"), ("Event (hati-hati)", "event")]),
        _choice("scope", "Event yang dicek", [
            ("Ada event yang cocok", "any"), ("Semua event cocok", "all"),
            ("Event pertama", "first"), ("Event terakhir", "last")], when={"level": {"case"}}),
    ],
}


CASE_COLUMNS = [("case", "Case ID", 150, "w"), ("start", "Mulai (UTC)", 105, "w"),
                ("end", "Selesai (UTC)", 105, "w"), ("days", "Durasi (hari)", 75, "e"),
                ("bukti", "Bukti / Keterangan", 170, "w")]
EVIDENCE_COLUMNS = [("no", "No", 34, "e"), ("step", "Lgk", 34, "e"),
                    ("time", "Timestamp (UTC)", 130, "w"), ("activity", "Aktivitas", 160, "w"),
                    ("lifecycle", "Lifecycle", 75, "w"), ("resource", "Resource", 80, "w")]


def thousands(number):
    return f"{number:,}".replace(",", ".")


def make_table(parent, columns, height):
    frame = ttk.Frame(parent)
    table = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", height=height)
    for key, title, width, anchor in columns:
        table.heading(key, text=title)
        table.column(key, width=width, minwidth=30, anchor=anchor, stretch=True)
    scroll = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
    table.configure(yscrollcommand=scroll.set)
    table.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    return frame, table


class MultiPicker(ttk.Frame):
    """Kotak ringkas + tombol 'Pilih...' yang membuka dialog multi-pilih dengan pencarian."""

    LIMIT = 3000

    def __init__(self, parent, values=(), width=28, allow_custom=False, on_change=None):
        super().__init__(parent)
        self.on_change = on_change
        self.values = list(values)
        self.chosen = []
        self.allow_custom = allow_custom
        self.text = tk.StringVar()
        ttk.Entry(self, textvariable=self.text, state="readonly", width=width).pack(side="left")
        ttk.Button(self, text="Pilih...", width=7, command=self._open).pack(side="left", padx=(3, 0))
        self._refresh_text()

    def set_values(self, values):
        self.values = list(values)
        self.chosen = []
        self._refresh_text()

    def get(self):
        return list(self.chosen)

    def set(self, items):
        self.chosen = list(dict.fromkeys(str(i) for i in items))
        self._refresh_text()

    def _refresh_text(self):
        n = len(self.chosen)
        if n == 0:
            self.text.set("(belum dipilih)")
        elif n == 1:
            self.text.set(self.chosen[0])
        else:
            self.text.set(f"{n} dipilih: " + ", ".join(self.chosen[:3]) + (" ..." if n > 3 else ""))

    def _open(self):
        top = tk.Toplevel(self)
        top.title(f"Pilih nilai ({len(self.values)} pilihan)")
        top.transient(self.winfo_toplevel())
        top.geometry("440x480")
        chosen = set(self.chosen)
        shown = []
        search = tk.StringVar()

        ttk.Label(top, text="Cari:", style="Muted.TLabel").pack(anchor="w", padx=10, pady=(10, 0))
        entry = ttk.Entry(top, textvariable=search)
        entry.pack(fill="x", padx=10, pady=(2, 4))
        info = ttk.Label(top, style="Muted.TLabel")
        info.pack(anchor="w", padx=10)

        body = ttk.Frame(top)
        body.pack(fill="both", expand=True, padx=10, pady=4)
        box = tk.Listbox(body, selectmode="multiple", exportselection=False, activestyle="none")
        scroll = ttk.Scrollbar(body, orient="vertical", command=box.yview)
        box.configure(yscrollcommand=scroll.set)
        box.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        def update_info():
            info.config(text=f"{len(shown)} tampil · {len(chosen)} dipilih")

        def fill(*_):
            needle = search.get().strip().casefold()
            shown[:] = [v for v in self.values if needle in v.casefold()][: self.LIMIT]
            box.delete(0, "end")
            for index, value in enumerate(shown):
                box.insert("end", value)
                if value in chosen:
                    box.selection_set(index)
            update_info()

        def on_select(_event=None):
            chosen.difference_update(shown)
            chosen.update(shown[i] for i in box.curselection())
            update_info()

        def select_all():
            box.selection_set(0, "end")
            on_select()

        def clear_all():
            chosen.clear()
            fill()

        def add_custom():
            text = search.get().strip()
            if text:
                chosen.add(text)
                if text not in self.values:
                    self.values.append(text)
                fill()

        def accept():
            known = [v for v in self.values if v in chosen]
            self.chosen = known + sorted(chosen - set(known))
            self._refresh_text()
            top.destroy()
            if self.on_change is not None:
                self.on_change()

        box.bind("<<ListboxSelect>>", on_select)
        search.trace_add("write", fill)
        buttons = ttk.Frame(top)
        buttons.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(buttons, text="Pilih semua yang tampil", command=select_all).pack(side="left")
        ttk.Button(buttons, text="Kosongkan", command=clear_all).pack(side="left", padx=4)
        if self.allow_custom:
            ttk.Button(buttons, text="Tambah teks cari", command=add_custom).pack(side="left")
        ttk.Button(buttons, text="OK", style="Accent.TButton", command=accept).pack(side="right")
        ttk.Button(buttons, text="Batal", command=top.destroy).pack(side="right", padx=4)
        fill()
        entry.focus_set()
        top.grab_set()


class ParamForm(ttk.Frame):
    """Form parameter yang dibangun dari FIELDS sesuai jenis filter."""

    PER_ROW = 3

    def __init__(self, parent, on_change=None):
        super().__init__(parent)
        self.on_change = on_change
        self.kind = None
        self.df = None
        self.options = {}
        self.fields = []
        self.vars, self.maps, self.widgets, self.labels = {}, {}, {}, {}

    def set_log(self, df, options):
        self.df, self.options = df, options
        if self.kind:
            self.build(self.kind)

    def _changed(self, *_):
        if self.on_change is not None:
            self.on_change()

    # ------------------------------------------------------------ bangun
    def _source(self, name):
        if name == "weekdays":
            return list(WEEKDAYS)
        return list(self.options.get(name, []))

    def build(self, kind):
        for child in self.winfo_children():
            child.destroy()
        self.kind = kind
        self.fields = FIELDS[kind]
        self.vars, self.maps, self.widgets, self.labels = {}, {}, {}, {}
        for field in self.fields:
            self._make(field)
        self._refresh_values()
        self._relayout()

    def _make(self, field):
        key, kind = field["key"], field["kind"]
        label = ttk.Label(self, text=field["label"] + ":", style="Muted.TLabel")
        if kind == "multi":
            holder = var = MultiPicker(self, self._source(field.get("source")),
                                       width=field.get("width", 26),
                                       on_change=self._changed)
        elif kind == "colvalues":
            holder = var = MultiPicker(self, [], width=30, allow_custom=True,
                                       on_change=self._changed)
        elif kind == "choice":
            choices = field["choices"]
            self.maps[key] = dict(choices)
            var = tk.StringVar(value=choices[0][0])
            holder = ttk.Combobox(self, textvariable=var, state="readonly", width=26,
                                  values=[text for text, _v in choices])
            holder.bind("<<ComboboxSelected>>", lambda _e: self._relayout())
        elif kind == "int":
            var = tk.StringVar(value=str(field.get("default", 1)))
            holder = ttk.Spinbox(self, from_=0, to=100000, textvariable=var, width=6)
        elif kind in ("num", "text"):
            var = tk.StringVar(value=str(field.get("default", "")))
            holder = ttk.Entry(self, textvariable=var, width=10 if kind == "num" else 16)
        elif kind == "bool":
            var = tk.BooleanVar(value=False)
            holder = ttk.Checkbutton(self, variable=var)
        elif kind == "col":
            cols = self.options.get("columns", [])
            var = tk.StringVar(value=cols[0] if cols else "")
            holder = ttk.Combobox(self, textvariable=var, values=cols, state="readonly", width=26)
            holder.bind("<<ComboboxSelected>>", lambda _e: (self._refresh_values(), self._changed()))
        else:
            return
        if kind not in ("multi", "colvalues"):
            var.trace_add("write", self._changed)
        self.vars[key], self.widgets[key], self.labels[key] = var, holder, label

    def _current(self, key):
        var = self.vars.get(key)
        if var is None:
            return None
        raw = var.get()
        return self.maps[key].get(raw) if key in self.maps else raw

    def _visible(self, field):
        return all(self._current(k) in allowed for k, allowed in field.get("when", {}).items())

    def _relayout(self):
        for key in self.widgets:
            self.labels[key].grid_forget()
            self.widgets[key].grid_forget()
        index = 0
        for field in self.fields:
            key = field["key"]
            if key not in self.widgets or not self._visible(field):
                continue
            row, col = divmod(index, self.PER_ROW)
            self.labels[key].grid(row=row, column=col * 2, sticky="w", padx=(0, 3), pady=2)
            self.widgets[key].grid(row=row, column=col * 2 + 1, sticky="w", padx=(0, 12), pady=2)
            index += 1

    def _refresh_values(self):
        """Isi ulang pilihan nilai atribut sesuai kolom yang dipilih."""
        if self.df is None or "column" not in self.vars or "values" not in self.vars:
            return
        self.vars["values"].set_values(column_values(self.df, self.vars["column"].get()))

    # ------------------------------------------------------- baca / tulis
    def get_spec(self):
        spec = {"type": self.kind}
        for field in self.fields:
            key, kind = field["key"], field["kind"]
            if key not in self.vars or not self._visible(field):
                continue
            raw = self.vars[key].get()
            label = field["label"]
            if kind in ("multi", "colvalues"):
                if raw:
                    spec[key] = raw
                elif field.get("required"):
                    raise FilterError(f"'{label}' belum dipilih.")
            elif kind == "col":
                if not str(raw).strip():
                    raise FilterError("Kolom belum dipilih.")
                spec[key] = raw
            elif kind == "choice":
                spec[key] = self.maps[key][raw]
            elif kind == "int":
                try:
                    spec[key] = int(str(raw).strip())
                except ValueError:
                    raise FilterError(f"'{label}' harus berupa bilangan bulat.")
            elif kind == "num":
                if str(raw).strip():
                    try:
                        spec[key] = float(str(raw).replace(",", "."))
                    except ValueError:
                        raise FilterError(f"'{label}' harus berupa angka.")
                elif field.get("required"):
                    raise FilterError(f"'{label}' wajib diisi.")
            elif kind == "text":
                if str(raw).strip():
                    spec[key] = str(raw).strip()
                elif field.get("required"):
                    raise FilterError(f"'{label}' wajib diisi.")
            elif kind == "bool":
                spec[key] = bool(raw)
        return spec


class FilterBuilderPanel(ttk.Frame):
    DEBOUNCE_MS = 450

    def __init__(self, parent, on_open_case=None, on_filtered=None):
        super().__init__(parent, padding=(8, 2, 8, 2))
        self.df = None
        self.options = {}
        self.specs = []                # berisi 0 atau 1 filter: kondisi yang sedang di form
        self.run = None
        self.cases = None
        self.on_open_case = on_open_case
        self.on_filtered = on_filtered
        self._request = 0
        self._after_id = None
        self._last = None              # spec terakhir yang sudah dihitung

        ttk.Label(self, text="Filter Builder", style="PageTitle.TLabel").pack(anchor="w")
        self.hint = ttk.Label(
            self, style="Muted.TLabel", justify="left", wraplength=1000,
            text="Muat log, pilih jenis filter, lalu isi kondisinya. Hasil langsung tampil setiap "
                 "kali pilihan berubah; hasilnya juga dipakai Overview dan Case Explorer.")
        self.hint.pack(anchor="w", pady=(0, 2))

        add = ttk.Frame(self)
        add.pack(fill="x", pady=(0, 0))
        ttk.Label(add, text="Jenis filter:", style="Muted.TLabel").pack(side="left")
        self.kind_labels = {label: key for key, label in FILTER_TYPES.items()}
        self.kind_var = tk.StringVar(value=FILTER_TYPES["contains"])
        kind_combo = ttk.Combobox(add, textvariable=self.kind_var, state="readonly", width=40,
                                  values=list(FILTER_TYPES.values()))
        kind_combo.pack(side="left", padx=6)
        kind_combo.bind("<<ComboboxSelected>>", lambda _e: self._kind_changed())
        self.mode_var = tk.StringVar(value=MODE_KEEP)
        mode_combo = ttk.Combobox(add, textvariable=self.mode_var, state="readonly", width=18,
                                  values=[MODE_KEEP, MODE_REMOVE])
        mode_combo.pack(side="left")
        mode_combo.bind("<<ComboboxSelected>>", lambda _e: self._schedule(0))
        ttk.Button(add, text="Hapus filter", command=self.clear_filters).pack(side="right")

        self.form = ParamForm(self, on_change=self._schedule)
        self.form.pack(fill="x", pady=(0, 0))
        self.form.build("contains")
        # catatan/error/peringatan hanya dipasang saat ada isinya (lihat _msg)
        self.note = ttk.Label(self, text="", style="Muted.TLabel")
        self.error = ttk.Label(self, text="", foreground="#b91c1c")
        self.warning = ttk.Label(self, text="", foreground="#b45309")

        self.answer = ttk.Label(self, text="", font=("TkDefaultFont", 11, "bold"))
        self.answer.pack(anchor="w", pady=(2, 0))

        bar = self.bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 2))
        ttk.Label(bar, text="Cari case ID:", style="Muted.TLabel").pack(side="left")
        self.query = tk.StringVar()
        self.query.trace_add("write", lambda *_: self.refresh_table())
        ttk.Entry(bar, textvariable=self.query, width=22).pack(side="left", padx=8)
        self.info = ttk.Label(bar, text="", style="Muted.TLabel")
        self.info.pack(side="left")
        self.status = ttk.Label(bar, text="", style="Muted.TLabel")
        self.status.pack(side="left", padx=10)
        ttk.Button(bar, text="Ekspor CSV", command=self.export_csv).pack(side="right")
        ttk.Button(bar, text="Ekspor XES", command=self.export_xes).pack(side="right", padx=4)

        tables = ttk.Frame(self)
        tables.pack(fill="both", expand=True)
        tables.columnconfigure(0, weight=6, uniform="col")
        tables.columnconfigure(1, weight=5, uniform="col")
        tables.rowconfigure(1, weight=1)
        ttk.Label(tables, text="Case hasil filter", style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        left, self.case_table = make_table(tables, CASE_COLUMNS, 3)
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        self.case_table.bind("<<TreeviewSelect>>", lambda _e: self.show_evidence())
        self.case_table.bind("<Double-1>", lambda _e: self.open_selected())
        self.evidence_title = ttk.Label(
            tables, style="Muted.TLabel",
            text="Klik case untuk melihat event bukti (klik dua kali: buka di Case Explorer)")
        self.evidence_title.grid(row=0, column=1, sticky="w")
        right, self.evidence_table = make_table(tables, EVIDENCE_COLUMNS, 3)
        right.grid(row=1, column=1, sticky="nsew")

    def _msg(self, label, text):
        """Tampilkan label hanya bila ada teks, supaya tidak ada ruang kosong."""
        label.config(text=text)
        if text and not label.winfo_manager():
            anchor = self.bar if label is self.warning else self.answer
            label.pack(anchor="w", before=anchor)
        elif not text and label.winfo_manager():
            label.pack_forget()

    # ------------------------------------------------------------ data
    def _kind(self):
        return self.kind_labels[self.kind_var.get()]

    def _kind_changed(self):
        self.form.build(self._kind())
        self._schedule(0)

    def show(self, df):
        """Dipanggil saat log baru dimuat: tampilkan log penuh lalu ikuti isi form."""
        self.df = df
        self.options = available_options(df)
        self.form.set_log(df, self.options)
        self.specs, self._last = [], None
        self._msg(self.error, "")
        self._run_live(force=True)

    def reapply(self):
        if self.df is not None:
            self._run_live(force=True)

    def reset(self):
        self._request += 1
        if self._after_id is not None:
            self.after_cancel(self._after_id)
            self._after_id = None
        self.df, self.specs, self.run, self.cases, self._last = None, [], None, None, None
        self.case_table.delete(*self.case_table.get_children())
        self.evidence_table.delete(*self.evidence_table.get_children())
        for label in (self.answer, self.info, self.status):
            label.config(text="")
        for label in (self.note, self.error, self.warning):
            self._msg(label, "")
        self.query.set("")

    # ------------------------------------------------------ filter live
    def _schedule(self, delay=None):
        """Jadwalkan hitung ulang (debounce agar tidak menghitung tiap ketikan)."""
        if self.df is None:
            return
        if self._after_id is not None:
            self.after_cancel(self._after_id)
        wait = self.DEBOUNCE_MS if delay is None else delay
        self._after_id = self.after(wait, self._run_live)

    def _current_spec(self):
        spec = self.form.get_spec()
        spec["mode"] = "remove" if self.mode_var.get() == MODE_REMOVE else "keep"
        return spec

    def _run_live(self, force=False):
        self._after_id = None
        if self.df is None:
            return
        self._msg(self.error, "")
        try:
            specs = [self._current_spec()]
            self._msg(self.note, "")
        except FilterError as err:
            specs = []
            self._msg(self.note, f"{err} Menampilkan log tanpa filter.")
        if not force and specs == self._last:
            return
        self._last = specs
        self.specs = specs
        self.apply()

    def clear_filters(self):
        """Kembali ke log penuh; form dibangun ulang dengan pilihan kosong."""
        self.form.build(self._kind())
        self._schedule(0)

    def apply(self):
        if self.df is None:
            return
        self._request += 1
        request = self._request
        self.status.config(text="Menghitung...")
        run_async(self, apply_filters, (self.df, list(self.specs)),
                  lambda run: self._done(request, run), lambda err: self._fail(request, err))

    def _fail(self, request, error):
        if request != self._request:
            return
        self.status.config(text="")
        self._msg(self.error, f"Filter tidak dapat diterapkan: {error} Menampilkan log tanpa filter.")
        if self.specs:
            self.specs, self._last = [], []
            self.apply()

    def _done(self, request, run):
        if request != self._request:
            return
        self.run = run
        self.cases = results.case_table(run)
        summary = results.summarize(run)
        self.status.config(text="")
        mean = "-" if summary["mean_days"] != summary["mean_days"] else f"{summary['mean_days']:.2f} hari"
        median = "-" if summary["median_days"] != summary["median_days"] else f"{summary['median_days']:.2f} hari"
        self.answer.config(text=(
            f"{thousands(summary['matched_cases'])} dari {thousands(summary['total_cases'])} case "
            f"({summary['percent']:.2f}%) · Denominator: {thousands(summary['total_cases'])} · "
            f"Mean cycle time: {mean} · Median: {median} · Event: {thousands(summary['events'])}"))
        self._msg(self.warning, " ".join(s.warning for s in run.steps if s.warning))
        self.refresh_table()
        if self.on_filtered is not None:
            self.on_filtered(run.df, run)

    # ----------------------------------------------------------- tabel
    def refresh_table(self):
        self.case_table.delete(*self.case_table.get_children())
        self.evidence_table.delete(*self.evidence_table.get_children())
        self.evidence_title.config(
            text="Klik case untuk melihat event bukti (klik dua kali: buka di Case Explorer)")
        if self.cases is None:
            return
        data = self.cases
        text = self.query.get().strip().lower()
        if text:
            data = data[data["case"].astype(str).str.lower().str.contains(text, regex=False)]
        for case_id, start, end, days, bukti in data.head(MAX_ROWS).itertuples(index=False):
            self.case_table.insert("", "end", values=(
                case_id, start.strftime("%Y-%m-%d %H:%M"), end.strftime("%Y-%m-%d %H:%M"),
                f"{days:.2f}", bukti))
        self.info.config(text=f"Menampilkan {min(len(data), MAX_ROWS)} dari {len(data)} case")

    def _selected_case(self):
        sel = self.case_table.selection()
        if not sel:
            return None
        return self.case_table.item(sel[0], "values")[0]

    def show_evidence(self):
        case_id = self._selected_case()
        if case_id is None or self.run is None:
            return
        from columns import ACTIVITY, LIFECYCLE, RESOURCE, TIME
        ev = results.case_evidence(self.run, case_id)
        self.evidence_title.config(text=f"Event bukti untuk {case_id} ({len(ev)} event)")
        self.evidence_table.delete(*self.evidence_table.get_children())
        for number, row in enumerate(ev.to_dict("records"), start=1):
            stamp = row[TIME]
            stamp = stamp.strftime("%Y-%m-%d %H:%M:%S") if hasattr(stamp, "strftime") else str(stamp)
            self.evidence_table.insert("", "end", values=(
                number, row["langkah"], stamp, row[ACTIVITY], row[LIFECYCLE], row[RESOURCE]))

    def open_selected(self):
        case_id = self._selected_case()
        if case_id is not None and self.on_open_case is not None:
            self.on_open_case(case_id)

    def export_xes(self):
        if self.run is None:
            messagebox.showinfo("Ekspor XES", "Belum ada hasil filter.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".xes", initialfile="BPIC2012_A.xes",
                                            filetypes=[("XES", "*.xes")])
        if not path:
            return
        try:
            results.export_xes(self.run, path)
        except Exception as err:
            messagebox.showerror("Ekspor XES", f"Gagal menulis berkas: {err}")
            return
        messagebox.showinfo("Ekspor XES", f"Tersimpan: {path}")

    def export_csv(self):
        if self.run is None:
            self.status.config(text="Belum ada hasil untuk diekspor.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="hasil_filter.csv",
                                            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            paths = results.export_all(self.run, path)
        except OSError as err:
            messagebox.showerror("Ekspor", f"Gagal menulis berkas: {err}")
            return
        self.status.config(text="Tersimpan: " + ", ".join(p.name for p in paths))