"""Filter Builder: susun, tumpuk, simpan, dan jalankan filter pada log aktif."""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import presets
import results
from filters import (FILTER_TYPES, OPERATORS, UNIT_DAYS, FilterError, apply_filters,
                     available_options, column_values, spec_text)
from worker import run_async

MAX_ROWS = 2000
ANY = "(semua)"
UNITS = [(u, u) for u in ("hari", "jam", "menit", "detik")]

# (kunci, label, jenis, pilihan[, bawaan])
FIELDS = {
    "contains": [("activity", "Aktivitas", "act"), ("lifecycle", "Lifecycle", "lc")],
    "endpoint": [("position", "Posisi", "choice", [("Akhir trace", "end"), ("Awal trace", "start")]),
                 ("activity", "Aktivitas", "act"), ("lifecycle", "Lifecycle", "lc")],
    "occurrence": [("activity", "Aktivitas", "act"), ("lifecycle", "Lifecycle", "lc"),
                   ("operator", "Operator", "choice", [(o, o) for o in OPERATORS]),
                   ("count", "Jumlah", "int", None, 2)],
    "same_resource": [("activity", "Aktivitas", "act"), ("lifecycle", "Lifecycle", "lc"),
                      ("count", "Min. kali", "int", None, 2)],
    "follows": [("first", "Aktivitas 1", "act"), ("first_lifecycle", "Lifecycle 1", "lc"),
                ("second", "Aktivitas 2", "act"), ("second_lifecycle", "Lifecycle 2", "lc"),
                ("directly", "Harus bertetangga", "bool"),
                ("max_gap", "Jeda maks (kosong=bebas)", "num"),
                ("gap_unit", "Satuan jeda", "choice", UNITS)],
    "duration": [("min", "Durasi min", "num"), ("max", "Durasi maks", "num"),
                 ("unit", "Satuan", "choice", UNITS)],
    "time_range": [("start", "Mulai (YYYY-MM-DD)", "text"), ("end", "Akhir (YYYY-MM-DD)", "text"),
                   ("how", "Cakupan", "choice",
                    [("Seluruh case di dalam rentang", "contained"), ("Beririsan", "intersecting"),
                     ("Mulai di dalam rentang", "start_in"), ("Selesai di dalam rentang", "end_in")])],
    "attribute": [("column", "Kolom", "col"), ("values", "Nilai", "val"),
                  ("level", "Level", "choice", [("Case", "case"), ("Event (hati-hati)", "event")])],
}
CASE_COLUMNS = [("case", "Case ID", 150, "w"), ("start", "Mulai (UTC)", 105, "w"),
                ("end", "Selesai (UTC)", 105, "w"), ("days", "Durasi (hari)", 75, "e"),
                ("bukti", "Bukti / Keterangan", 170, "w")]
EVIDENCE_COLUMNS = [("no", "No", 34, "e"), ("step", "Lgk", 34, "e"),
                    ("time", "Timestamp (UTC)", 130, "w"), ("activity", "Aktivitas", 160, "w"),
                    ("lifecycle", "Lifecycle", 75, "w"), ("resource", "Resource", 80, "w")]
STEP_COLUMNS = [("no", "No", 34, "e"), ("rule", "Aturan filter", 520, "w"),
                ("matched", "Case cocok", 80, "e"), ("after", "Sisa case", 80, "e")]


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


class ParamForm(ttk.Frame):
    """Form parameter yang dibangun dari FIELDS sesuai jenis filter."""

    PER_ROW = 4

    def __init__(self, parent):
        super().__init__(parent)
        self.kind = None
        self.df = None
        self.options = {}
        self.vars, self.kinds, self.maps, self.widgets = {}, {}, {}, {}

    def set_log(self, df, options):
        self.df, self.options = df, options
        if self.kind:
            self.build(self.kind)

    def build(self, kind):
        for child in self.winfo_children():
            child.destroy()
        self.kind = kind
        self.vars, self.kinds, self.maps, self.widgets = {}, {}, {}, {}
        for index, field in enumerate(FIELDS[kind]):
            key, label, fkind = field[:3]
            extra = field[3] if len(field) > 3 else None
            default = field[4] if len(field) > 4 else None
            row, col = divmod(index, self.PER_ROW)
            ttk.Label(self, text=label + ":", style="Muted.TLabel").grid(
                row=row, column=col * 2, sticky="w", padx=(0, 3), pady=2)
            holder = None
            if fkind == "act":
                acts = self.options.get("activities", [])
                var = tk.StringVar(value=acts[0] if acts else "")
                holder = ttk.Combobox(self, textvariable=var, values=acts, state="readonly", width=28)
            elif fkind == "lc":
                var = tk.StringVar(value=ANY)
                holder = ttk.Combobox(self, textvariable=var, state="readonly", width=12,
                                      values=[ANY] + self.options.get("lifecycles", []))
            elif fkind == "choice":
                self.maps[key] = dict(extra)
                var = tk.StringVar(value=extra[0][0])
                holder = ttk.Combobox(self, textvariable=var, state="readonly", width=22,
                                      values=[label for label, _v in extra])
            elif fkind == "int":
                var = tk.StringVar(value=str(default if default is not None else 1))
                holder = ttk.Spinbox(self, from_=0, to=100000, textvariable=var, width=6)
            elif fkind in ("num", "text"):
                var = tk.StringVar()
                holder = ttk.Entry(self, textvariable=var, width=10 if fkind == "num" else 14)
            elif fkind == "bool":
                var = tk.BooleanVar(value=False)
                holder = ttk.Checkbutton(self, variable=var)
            elif fkind == "col":
                cols = self.options.get("columns", [])
                var = tk.StringVar(value=cols[0] if cols else "")
                holder = ttk.Combobox(self, textvariable=var, values=cols, state="readonly", width=24)
                holder.bind("<<ComboboxSelected>>", lambda _e: self._refresh_values())
            elif fkind == "val":
                var = tk.StringVar()
                holder = ttk.Combobox(self, textvariable=var, width=28)
            else:
                continue
            holder.grid(row=row, column=col * 2 + 1, sticky="w", padx=(0, 12), pady=2)
            self.vars[key], self.kinds[key], self.widgets[key] = var, fkind, holder
        if "values" in self.widgets:
            self._refresh_values()

    def _refresh_values(self):
        if self.df is None or "column" not in self.vars:
            return
        values = column_values(self.df, self.vars["column"].get())
        self.widgets["values"]["values"] = values
        self.vars["values"].set(values[0] if values else "")

    def get_spec(self):
        spec = {"type": self.kind}
        for key, fkind in self.kinds.items():
            raw = self.vars[key].get()
            if fkind in ("act", "col"):
                if not str(raw).strip():
                    raise FilterError("Lengkapi parameter filter (aktivitas/kolom belum dipilih).")
                spec[key] = raw
            elif fkind == "val":
                if not str(raw).strip():
                    raise FilterError("Nilai atribut belum dipilih.")
                spec["values"] = [raw]
            elif fkind == "lc":
                if raw and raw != ANY:
                    spec[key] = raw
            elif fkind == "choice":
                spec[key] = self.maps[key][raw]
            elif fkind == "int":
                try:
                    spec[key] = int(str(raw).strip())
                except ValueError:
                    raise FilterError("Jumlah harus berupa bilangan bulat.")
            elif fkind == "num":
                if str(raw).strip():
                    try:
                        spec[key] = float(str(raw).replace(",", "."))
                    except ValueError:
                        raise FilterError("Isian angka tidak valid.")
            elif fkind == "text":
                if str(raw).strip():
                    spec[key] = str(raw).strip()
            elif fkind == "bool":
                spec[key] = bool(raw)
        return spec


class FilterBuilderPanel(ttk.Frame):
    def __init__(self, parent, on_open_case=None, on_filtered=None):
        super().__init__(parent, padding=10)
        self.df = None
        self.options = {}
        self.specs = []
        self.run = None
        self.cases = None
        self.on_open_case = on_open_case
        self.on_filtered = on_filtered
        self._request = 0
        self.presets = presets.load_presets()

        ttk.Label(self, text="Filter Builder", style="PageTitle.TLabel").pack(anchor="w")
        self.hint = ttk.Label(
            self, style="Muted.TLabel", justify="left",
            text="Muat log, pilih preset atau rakit filter sendiri. Filter ditumpuk (AND) dan "
                 "hasilnya dipakai Overview dan Case Explorer.")
        self.hint.pack(anchor="w", pady=(0, 4))

        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 4))
        ttk.Label(top, text="Preset:", style="Muted.TLabel").pack(side="left")
        self.preset_var = tk.StringVar()
        self.preset_combo = ttk.Combobox(top, textvariable=self.preset_var, state="readonly",
                                         width=52, values=[p["name"] for p in self.presets])
        self.preset_combo.pack(side="left", padx=6)
        ttk.Button(top, text="Pakai preset", command=self.use_preset).pack(side="left")
        ttk.Button(top, text="Muat JSON...", command=self.load_json).pack(side="right")
        ttk.Button(top, text="Simpan filter...", command=self.save_json).pack(side="right", padx=6)

        add = ttk.Frame(self)
        add.pack(fill="x", pady=(2, 2))
        ttk.Label(add, text="Tambah filter:", style="Muted.TLabel").pack(side="left")
        self.kind_labels = {label: key for key, label in FILTER_TYPES.items()}
        self.kind_var = tk.StringVar(value=FILTER_TYPES["contains"])
        kind_combo = ttk.Combobox(add, textvariable=self.kind_var, state="readonly", width=40,
                                  values=list(FILTER_TYPES.values()))
        kind_combo.pack(side="left", padx=6)
        kind_combo.bind("<<ComboboxSelected>>", lambda _e: self.form.build(self._kind()))
        self.mode_var = tk.StringVar(value="Pertahankan (keep)")
        ttk.Combobox(add, textvariable=self.mode_var, state="readonly", width=18,
                     values=["Pertahankan (keep)", "Buang (remove)"]).pack(side="left")
        ttk.Button(add, text="Tambah ke daftar", style="Accent.TButton",
                   command=self.add_filter).pack(side="right")

        self.form = ParamForm(self)
        self.form.pack(fill="x", pady=(0, 4))
        self.form.build("contains")

        steps_bar = ttk.Frame(self)
        steps_bar.pack(fill="x")
        ttk.Label(steps_bar, text="Filter aktif (berurutan, AND)", style="Muted.TLabel").pack(side="left")
        ttk.Button(steps_bar, text="Kosongkan", command=self.clear_filters).pack(side="right")
        ttk.Button(steps_bar, text="Hapus terpilih", command=self.remove_selected).pack(side="right", padx=6)
        steps_frame, self.step_table = make_table(self, STEP_COLUMNS, 3)
        steps_frame.pack(fill="x", pady=(2, 4))

        self.answer = ttk.Label(self, text="", font=("TkDefaultFont", 11, "bold"))
        self.answer.pack(anchor="w")
        self.warning = ttk.Label(self, text="", foreground="#b45309")
        self.warning.pack(anchor="w")

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(2, 4))
        ttk.Label(bar, text="Cari case ID:", style="Muted.TLabel").pack(side="left")
        self.query = tk.StringVar()
        self.query.trace_add("write", lambda *_: self.refresh_table())
        ttk.Entry(bar, textvariable=self.query, width=22).pack(side="left", padx=8)
        self.info = ttk.Label(bar, text="", style="Muted.TLabel")
        self.info.pack(side="left")
        self.status = ttk.Label(bar, text="", style="Muted.TLabel")
        self.status.pack(side="left", padx=10)
        ttk.Button(bar, text="Ekspor CSV", command=self.export_csv).pack(side="right")

        tables = ttk.Frame(self)
        tables.pack(fill="both", expand=True)
        tables.columnconfigure(0, weight=6, uniform="col")
        tables.columnconfigure(1, weight=5, uniform="col")
        tables.rowconfigure(1, weight=1)
        ttk.Label(tables, text="Case hasil filter", style="Muted.TLabel").grid(row=0, column=0, sticky="w")
        left, self.case_table = make_table(tables, CASE_COLUMNS, 4)
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        self.case_table.bind("<<TreeviewSelect>>", lambda _e: self.show_evidence())
        self.case_table.bind("<Double-1>", lambda _e: self.open_selected())
        self.evidence_title = ttk.Label(
            tables, style="Muted.TLabel",
            text="Klik case untuk melihat event bukti (klik dua kali: buka di Case Explorer)")
        self.evidence_title.grid(row=0, column=1, sticky="w")
        right, self.evidence_table = make_table(tables, EVIDENCE_COLUMNS, 4)
        right.grid(row=1, column=1, sticky="nsew")

    # ------------------------------------------------------------ data
    def _kind(self):
        return self.kind_labels[self.kind_var.get()]

    def show(self, df):
        """Dipanggil saat log baru dimuat: reset filter, tampilkan log penuh."""
        self.df = df
        self.options = available_options(df)
        self.form.set_log(df, self.options)
        self.specs = []
        self.apply()

    def reapply(self):
        if self.df is not None:
            self.apply()

    def reset(self):
        self._request += 1
        self.df, self.specs, self.run, self.cases = None, [], None, None
        self.step_table.delete(*self.step_table.get_children())
        self.case_table.delete(*self.case_table.get_children())
        self.evidence_table.delete(*self.evidence_table.get_children())
        self.answer.config(text="")
        self.warning.config(text="")
        self.info.config(text="")
        self.status.config(text="")
        self.query.set("")

    # ----------------------------------------------------------- aksi
    def add_filter(self):
        if self.df is None:
            self.status.config(text="Muat log terlebih dahulu.")
            return
        try:
            spec = self.form.get_spec()
        except FilterError as err:
            self.status.config(text=str(err))
            return
        spec["mode"] = "remove" if self.mode_var.get().startswith("Buang") else "keep"
        self.specs.append(spec)
        self.apply()

    def remove_selected(self):
        sel = self.step_table.selection()
        if not sel:
            return
        index = self.step_table.index(sel[0])
        if 0 <= index < len(self.specs):
            del self.specs[index]
            self.apply()

    def clear_filters(self):
        self.specs = []
        if self.df is not None:
            self.apply()

    def use_preset(self):
        name = self.preset_var.get()
        for preset in self.presets:
            if preset["name"] == name and self.df is not None:
                self.specs = [dict(s) for s in preset["filters"]]
                self.hint.config(text=f"Preset: {preset['description']}")
                self.apply()
                return
        if self.df is None:
            self.status.config(text="Muat log terlebih dahulu.")

    def load_json(self):
        path = filedialog.askopenfilename(filetypes=[("Filter JSON", "*.json")])
        if not path or self.df is None:
            return
        try:
            specs, name = presets.load_filters(path)
        except FilterError as err:
            messagebox.showerror("Filter", str(err))
            return
        self.specs = specs
        self.hint.config(text=f"Filter dimuat dari JSON: {name}")
        self.apply()

    def save_json(self):
        if not self.specs:
            self.status.config(text="Belum ada filter untuk disimpan.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".json", initialfile="filter_saya.json",
                                            filetypes=[("Filter JSON", "*.json")])
        if path:
            presets.save_filters(path, self.specs, name="Filter saya")
            self.status.config(text=f"Filter tersimpan: {path}")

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
        messagebox.showwarning("Filter", f"Filter tidak dapat diterapkan dan dibuang:\n{error}")
        if self.specs:
            self.specs.pop()      # filter terakhir bermasalah -> buang agar daftar tetap valid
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
        self.warning.config(text=" ".join(s.warning for s in run.steps if s.warning))
        self.refresh_steps(run)
        self.refresh_table()
        if self.on_filtered is not None:
            self.on_filtered(run.df, run)

    def refresh_steps(self, run):
        self.step_table.delete(*self.step_table.get_children())
        steps = run.steps if run is not None else []
        for number, spec in enumerate(self.specs, start=1):
            if number <= len(steps):
                step = steps[number - 1]
                values = (number, step.rule, thousands(step.matched_cases), thousands(step.cases_after))
            else:
                values = (number, spec_text(spec), "-", "-")
            self.step_table.insert("", "end", values=values)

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
