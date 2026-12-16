import tkinter as tk
from tkinter import ttk

from columns import ACTIVITY, CASE, TIME
from import_panel import ImportPanel
from overview import activity_frequency, overview
from worker import run_async

METRICS = [
    ("cases", "Total case"),
    ("events", "Total event"),
    ("activities", "Aktivitas unik"),
    ("variants", "Process variant"),
    ("first_event", "Event pertama (UTC)"),
    ("last_event", "Event terakhir (UTC)"),
    ("mean_cycle_days", "Rata-rata cycle time (hari)"),
]
TABLE_COLUMNS = [
    ("activity", "Aktivitas", 260, "w"),
    ("events", "Jumlah event", 110, "e"),
    ("cases", "Jumlah case", 110, "e"),
]


def compute(df):
    info = dict(overview(df))
    info["activities"] = df[ACTIVITY].nunique()
    ordered = df.sort_values(TIME, kind="stable")
    info["variants"] = ordered.groupby(CASE, sort=False)[ACTIVITY].agg(tuple).nunique()
    return info, activity_frequency(df)


def thousands(number):
    return f"{number:,}".replace(",", ".")


class OverviewPanel(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=10)
        ttk.Label(self, text="Ringkasan log", style="PageTitle.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))

        self.values = {}
        for row, (key, text) in enumerate(METRICS, start=1):
            ttk.Label(self, text=text, style="Muted.TLabel").grid(
                row=row, column=0, sticky="w", padx=(0, 12), pady=2)
            self.values[key] = ttk.Label(self, text="-",
                                         font=("TkDefaultFont", 10, "bold"))
            self.values[key].grid(row=row, column=1, sticky="w", pady=2)

        self.note = ttk.Label(self, text="", foreground="#b45309")
        self.note.grid(row=len(METRICS) + 2, column=0, columnspan=3, sticky="w")
        self.status = ttk.Label(self, text="", style="Muted.TLabel")
        self.status.grid(row=len(METRICS) + 1, column=0, columnspan=2, sticky="w",
                         pady=(6, 0))

        table_row = len(METRICS) + 3
        self.table = ttk.Treeview(
            self, columns=[c[0] for c in TABLE_COLUMNS], show="headings", height=12
        )
        for key, title, width, anchor in TABLE_COLUMNS:
            self.table.heading(key, text=title)
            self.table.column(key, width=width, anchor=anchor)
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        self.table.grid(row=table_row, column=0, columnspan=2, sticky="nsew", pady=(10, 0))
        scroll.grid(row=table_row, column=2, sticky="ns", pady=(10, 0))
        self.rowconfigure(table_row, weight=1)
        self.columnconfigure(1, weight=1)

    def show(self, df):
        self.status.config(text="Menghitung...")
        run_async(self, compute, (df,), self.fill, self.fail)

    def fill(self, result):
        info, freq = result
        self.values["cases"].config(text=thousands(info["cases"]))
        self.values["events"].config(text=thousands(info["events"]))
        self.values["activities"].config(text=thousands(info["activities"]))
        self.values["variants"].config(text=thousands(info["variants"]))

        def stamp(value):
            return "-" if value is None or value != value else value.strftime("%Y-%m-%d %H:%M")

        self.values["first_event"].config(text=stamp(info["first_event"]))
        self.values["last_event"].config(text=stamp(info["last_event"]))
        mean = info["mean_cycle_days"]
        self.values["mean_cycle_days"].config(text="-" if mean != mean else f"{mean:.2f}")

        self.table.delete(*self.table.get_children())
        for activity, events, cases in freq.itertuples(index=False):
            self.table.insert("", "end", values=(activity, thousands(events), thousands(cases)))
        self.status.config(text="")

    def fail(self, error):
        self.status.config(text=f"Gagal menghitung: {error}")

    def set_note(self, text):
        self.note.config(text=text)

    def reset(self):
        for label in self.values.values():
            label.config(text="-")
        self.table.delete(*self.table.get_children())
        self.status.config(text="")
        self.note.config(text="")


if __name__ == "__main__":
    root = tk.Tk()
    root.title("BPIC17 Analyzer")
    root.geometry("760x540")
    panel = OverviewPanel(root)
    ImportPanel(root, on_loaded=lambda df, info: panel.show(df)).pack(fill="x")
    panel.pack(fill="both", expand=True)
    root.mainloop()