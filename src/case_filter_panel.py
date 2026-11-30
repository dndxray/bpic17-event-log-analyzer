import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

import pandas as pd

from case_filter import (
    FILTER_MODES,
    FilterOutcome,
    default_selections,
    extract_options,
    run_case_filter,
)
from columns import ACTIVITY, CASE, LIFECYCLE, RESOURCE, TIME
from exercise_11_7 import case_events
from worker import run_async

MAX_ROWS = 2000

CASE_COLUMNS = [
    ("case", "Case ID", 150, "w"),
    ("start", "Mulai (UTC)", 105, "w"),
    ("end", "Selesai (UTC)", 105, "w"),
    ("days", "Durasi (hari)", 75, "e"),
    ("bukti", "Bukti / Keterangan", 145, "w"),
]

EVIDENCE_COLUMNS = [
    ("no", "No", 36, "e"),
    ("time", "Timestamp (UTC)", 135, "w"),
    ("activity", "Aktivitas", 180, "w"),
    ("lifecycle", "Lifecycle", 80, "w"),
    ("resource", "Resource", 85, "w"),
]


def thousands(number):
    return f"{number:,}".replace(",", ".")


def make_table(parent, columns, height):
    frame = ttk.Frame(parent)
    table = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", height=height)
    for key, title, width, anchor in columns:
        table.heading(key, text=title)
        table.column(key, width=width, minwidth=40, anchor=anchor, stretch=True)
    scroll = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
    table.configure(yscrollcommand=scroll.set)
    table.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    return frame, table


class CaseFilterPanel(ttk.Frame):
    def __init__(self, parent, on_open_case=None):
        super().__init__(parent, padding=10)
        self.df = None
        self.outcome: FilterOutcome | None = None
        self.on_open_case = on_open_case

        self.heading = ttk.Label(
            self,
            text="Analisis & Filter Case",
            style="PageTitle.TLabel",
            justify="left",
        )
        self.heading.pack(anchor="w", pady=(0, 2))

        self.rule_label = ttk.Label(
            self,
            text="Muat file XES terlebih dahulu.",
            style="Muted.TLabel",
            justify="left",
        )
        self.rule_label.pack(anchor="w", pady=(0, 4))

        controls = ttk.Frame(self)
        controls.pack(fill="x", pady=(2, 6))

        ttk.Label(controls, text="Jenis Filter:", style="Muted.TLabel").pack(side="left")
        self.mode_var = tk.StringVar(value=FILTER_MODES[3])
        self.mode_combo = ttk.Combobox(
            controls,
            textvariable=self.mode_var,
            state="readonly",
            width=28,
            values=FILTER_MODES,
        )
        self.mode_combo.pack(side="left", padx=(6, 12))
        self.mode_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_mode_change())

        self.param_holder = ttk.Frame(controls)
        self.param_holder.pack(side="left", fill="x", expand=True)

        self.contains_frame = ttk.Frame(self.param_holder)
        ttk.Label(self.contains_frame, text="Aktivitas:", style="Muted.TLabel").pack(side="left")
        self.contains_act = tk.StringVar()
        self.contains_combo = ttk.Combobox(
            self.contains_frame, textvariable=self.contains_act, state="readonly", width=26
        )
        self.contains_combo.pack(side="left", padx=(4, 0))
        self.contains_combo.bind("<<ComboboxSelected>>", lambda _e: self.apply_filter())

        self.endpoint_frame = ttk.Frame(self.param_holder)
        ttk.Label(self.endpoint_frame, text="Posisi:", style="Muted.TLabel").pack(side="left")
        self.endpoint_pos = tk.StringVar(value="Akhir")
        pos_combo = ttk.Combobox(
            self.endpoint_frame,
            textvariable=self.endpoint_pos,
            state="readonly",
            width=7,
            values=["Akhir", "Awal"],
        )
        pos_combo.pack(side="left", padx=(4, 8))
        pos_combo.bind("<<ComboboxSelected>>", lambda _e: self.apply_filter())
        ttk.Label(self.endpoint_frame, text="Aktivitas:", style="Muted.TLabel").pack(side="left")
        self.endpoint_act = tk.StringVar()
        self.endpoint_combo = ttk.Combobox(
            self.endpoint_frame, textvariable=self.endpoint_act, state="readonly", width=24
        )
        self.endpoint_combo.pack(side="left", padx=(4, 0))
        self.endpoint_combo.bind("<<ComboboxSelected>>", lambda _e: self.apply_filter())

        self.rework_frame = ttk.Frame(self.param_holder)
        ttk.Label(self.rework_frame, text="Aktivitas:", style="Muted.TLabel").pack(side="left")
        self.rework_act = tk.StringVar()
        self.rework_combo = ttk.Combobox(
            self.rework_frame, textvariable=self.rework_act, state="readonly", width=22
        )
        self.rework_combo.pack(side="left", padx=(4, 8))
        self.rework_combo.bind("<<ComboboxSelected>>", lambda _e: self.apply_filter())

        ttk.Label(self.rework_frame, text="Lifecycle:", style="Muted.TLabel").pack(side="left")
        self.rework_lc = tk.StringVar(value="complete")
        self.lc_combo = ttk.Combobox(
            self.rework_frame, textvariable=self.rework_lc, state="readonly", width=14
        )
        self.lc_combo.pack(side="left", padx=(4, 8))
        self.lc_combo.bind("<<ComboboxSelected>>", lambda _e: self.apply_filter())

        ttk.Label(self.rework_frame, text="Min:", style="Muted.TLabel").pack(side="left")
        self.min_count = tk.IntVar(value=2)
        min_spin = ttk.Spinbox(
            self.rework_frame,
            from_=1,
            to=50,
            textvariable=self.min_count,
            width=4,
            command=self.apply_filter,
        )
        min_spin.pack(side="left", padx=(4, 8))

        self.same_res = tk.BooleanVar(value=False)
        res_check = ttk.Checkbutton(
            self.rework_frame,
            text="Resource sama",
            variable=self.same_res,
            command=self.apply_filter,
        )
        res_check.pack(side="left")

        self.seq_frame = ttk.Frame(self.param_holder)
        ttk.Label(self.seq_frame, text="Awal:", style="Muted.TLabel").pack(side="left")
        self.seq_first = tk.StringVar()
        self.seq_first_combo = ttk.Combobox(
            self.seq_frame, textvariable=self.seq_first, state="readonly", width=20
        )
        self.seq_first_combo.pack(side="left", padx=(4, 8))
        self.seq_first_combo.bind("<<ComboboxSelected>>", lambda _e: self.apply_filter())

        ttk.Label(self.seq_frame, text="Lalu:", style="Muted.TLabel").pack(side="left")
        self.seq_second = tk.StringVar()
        self.seq_second_combo = ttk.Combobox(
            self.seq_frame, textvariable=self.seq_second, state="readonly", width=20
        )
        self.seq_second_combo.pack(side="left", padx=(4, 0))
        self.seq_second_combo.bind("<<ComboboxSelected>>", lambda _e: self.apply_filter())

        self.run_button = ttk.Button(
            controls, text="Terapkan", command=self.apply_filter, style="Accent.TButton"
        )
        self.run_button.pack(side="right")

        self.answer_label = ttk.Label(self, text="", font=("TkDefaultFont", 11, "bold"))
        self.answer_label.pack(anchor="w", pady=(2, 4))

        search_row = ttk.Frame(self)
        search_row.pack(fill="x", pady=(0, 6))
        ttk.Label(search_row, text="Cari case ID:", style="Muted.TLabel").pack(side="left")
        self.query = tk.StringVar()
        self.query.trace_add("write", lambda *_: self.refresh_table())
        ttk.Entry(search_row, textvariable=self.query, width=24).pack(side="left", padx=8)
        self.info_label = ttk.Label(search_row, text="", style="Muted.TLabel")
        self.info_label.pack(side="left")
        self.status_label = ttk.Label(search_row, text="", style="Muted.TLabel")
        self.status_label.pack(side="left", padx=10)
        self.export_button = ttk.Button(search_row, text="Ekspor CSV", command=self.export_csv)
        self.export_button.pack(side="right")

        tables = ttk.Frame(self)
        tables.pack(fill="both", expand=True)
        tables.columnconfigure(0, weight=6, uniform="col")
        tables.columnconfigure(1, weight=5, uniform="col")
        tables.rowconfigure(1, weight=1)

        ttk.Label(tables, text="Case yang lolos", style="Muted.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 2)
        )
        left_frame, self.table = make_table(tables, CASE_COLUMNS, 4)
        left_frame.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        self.table.bind("<<TreeviewSelect>>", lambda _e: self.show_evidence())
        self.table.bind("<Double-1>", lambda _e: self.open_selected())

        self.evidence_title = ttk.Label(
            tables,
            text="Klik baris untuk melihat event bukti (klik dua kali: buka di Case Explorer)",
            style="Muted.TLabel",
        )
        self.evidence_title.grid(row=0, column=1, sticky="w", pady=(0, 2))
        right_frame, self.evidence_table = make_table(tables, EVIDENCE_COLUMNS, 4)
        right_frame.grid(row=1, column=1, sticky="nsew")

        self._sync_param_frames()

    def _sync_param_frames(self):
        for frame in (
            self.contains_frame,
            self.endpoint_frame,
            self.rework_frame,
            self.seq_frame,
        ):
            frame.pack_forget()

        mode = self.mode_var.get()
        if mode == "Memuat Aktivitas (Contains)":
            self.contains_frame.pack(side="left")
        elif mode == "Aktivitas Awal / Akhir (Endpoint)":
            self.endpoint_frame.pack(side="left")
        elif mode == "Pengulangan / Rework":
            self.rework_frame.pack(side="left")
        elif mode == "Urutan Event (Eventually Follows)":
            self.seq_frame.pack(side="left")

    def _on_mode_change(self):
        self._sync_param_frames()
        self.apply_filter()

    def show(self, df):
        self.df = df
        opts = extract_options(df)
        activities = opts["activities"]
        lifecycles = ["Semua lifecycle"] + opts["lifecycles"]
        defaults = default_selections(activities, opts["lifecycles"])

        for combo in (
            self.contains_combo,
            self.endpoint_combo,
            self.rework_combo,
            self.seq_first_combo,
            self.seq_second_combo,
        ):
            combo["values"] = activities

        self.lc_combo["values"] = lifecycles

        self.contains_act.set(defaults["contains_act"])
        self.endpoint_act.set(defaults["endpoint_act"])
        self.rework_act.set(defaults["rework_act"])
        self.rework_lc.set(defaults["rework_lifecycle"])
        self.seq_first.set(defaults["seq_first"])
        self.seq_second.set(defaults["seq_second"])

        self.apply_filter()

    def apply_filter(self):
        if self.df is None:
            return

        mode = self.mode_var.get()
        if mode == "Memuat Aktivitas (Contains)":
            activity = self.contains_act.get()
        elif mode == "Aktivitas Awal / Akhir (Endpoint)":
            activity = self.endpoint_act.get()
        else:
            activity = self.rework_act.get()

        try:
            min_val = max(1, int(self.min_count.get()))
        except (ValueError, tk.TclError):
            min_val = 2
            self.min_count.set(2)

        args = (
            self.df,
            mode,
            activity,
            self.endpoint_pos.get(),
            self.rework_lc.get(),
            min_val,
            bool(self.same_res.get()),
            self.seq_first.get(),
            self.seq_second.get(),
        )
        self.status_label.config(text="Menghitung...")
        self.run_button.config(state="disabled")
        run_async(self, run_case_filter, args, self._on_result, self._on_fail)

    def _on_result(self, outcome: FilterOutcome):
        self.outcome = outcome
        self.run_button.config(state="normal")
        self.status_label.config(text="")
        self.rule_label.config(text=f"Aturan aktif: {outcome.rule}")

        mean_text = "-" if outcome.mean_days != outcome.mean_days else f"{outcome.mean_days:.2f} hari"
        self.answer_label.config(
            text=(
                f"{thousands(outcome.matched_cases)} dari {thousands(outcome.total_cases)} case "
                f"({outcome.percent:.2f}%) · Denominator: {thousands(outcome.total_cases)} · "
                f"Mean cycle time: {mean_text}"
            )
        )
        self.refresh_table()

    def _on_fail(self, error):
        self.run_button.config(state="normal")
        self.status_label.config(text=f"Gagal menghitung: {error}")

    def refresh_table(self):
        self.table.delete(*self.table.get_children())
        self.evidence_table.delete(*self.evidence_table.get_children())
        self.evidence_title.config(
            text="Klik baris untuk melihat event bukti (klik dua kali: buka di Case Explorer)"
        )

        if self.outcome is None:
            self.info_label.config(text="")
            return

        data = self.outcome.cases
        text = self.query.get().strip().lower()
        if text:
            data = data[data[CASE].astype(str).str.lower().str.contains(text, regex=False)]

        for row in data.head(MAX_ROWS).itertuples(index=False):
            case_id, start, end, days, bukti = row
            self.table.insert(
                "",
                "end",
                values=(
                    case_id,
                    start.strftime("%Y-%m-%d %H:%M"),
                    end.strftime("%Y-%m-%d %H:%M"),
                    f"{days:.2f}",
                    bukti,
                ),
            )

        self.info_label.config(
            text=f"Menampilkan {min(len(data), MAX_ROWS)} dari {len(data)} baris"
        )

    def selected_values(self):
        sel = self.table.selection()
        if not sel or self.outcome is None:
            return None
        return self.table.item(sel[0], "values")

    def show_evidence(self):
        values = self.selected_values()
        if values is None or self.df is None or self.outcome is None:
            return

        case_id = values[0]
        bukti_text = values[4]
        ev = self.outcome.evidence

        if len(ev) > 0:
            sub = ev[ev[CASE].astype(str) == str(case_id)]
            if self.outcome.mode == "Pengulangan / Rework" and " oleh " in bukti_text:
                res_name = bukti_text.split(" oleh ", 1)[1]
                sub = sub[sub[RESOURCE].astype(str) == res_name]
        else:
            raw = case_events(self.df, case_id)
            sub = pd.DataFrame(
                {
                    CASE: case_id,
                    TIME: raw[TIME] if TIME in raw.columns else "",
                    ACTIVITY: raw[ACTIVITY] if ACTIVITY in raw.columns else "",
                    LIFECYCLE: raw[LIFECYCLE] if LIFECYCLE in raw.columns else "-",
                    RESOURCE: raw[RESOURCE] if RESOURCE in raw.columns else "-",
                }
            )

        self.evidence_title.config(text=f"Event bukti untuk {case_id} ({len(sub)} event)")
        self.evidence_table.delete(*self.evidence_table.get_children())
        for idx, row in enumerate(sub.itertuples(index=False), start=1):
            _, t_val, act_val, lc_val, res_val = row
            t_str = t_val.strftime("%Y-%m-%d %H:%M:%S") if hasattr(t_val, "strftime") else str(t_val)
            self.evidence_table.insert(
                "",
                "end",
                values=(idx, t_str, act_val, lc_val, res_val),
            )

    def open_selected(self):
        values = self.selected_values()
        if values is not None and self.on_open_case is not None:
            self.on_open_case(values[0])

    def export_csv(self):
        if self.outcome is None:
            self.status_label.config(text="Belum ada hasil untuk diekspor.")
            return

        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            initialfile="hasil_filter_case.csv",
            filetypes=[("CSV", "*.csv")],
        )
        if not path:
            return

        out_path = Path(path)
        self.outcome.cases.to_csv(out_path, index=False, encoding="utf-8-sig")

        if len(self.outcome.evidence) > 0:
            ev_path = out_path.with_name(out_path.stem + "_bukti" + out_path.suffix)
            self.outcome.evidence.to_csv(ev_path, index=False, encoding="utf-8-sig")
            self.status_label.config(text=f"Tersimpan: {out_path.name} dan {ev_path.name}")
        else:
            self.status_label.config(text=f"Tersimpan: {out_path.name}")

    def reset(self):
        self.df = None
        self.outcome = None
        self.table.delete(*self.table.get_children())
        self.evidence_table.delete(*self.evidence_table.get_children())
        self.rule_label.config(text="Muat file XES terlebih dahulu.")
        self.answer_label.config(text="")
        self.info_label.config(text="")
        self.status_label.config(text="")
        self.query.set("")
        self.evidence_title.config(
            text="Klik baris untuk melihat event bukti (klik dua kali: buka di Case Explorer)"
        )