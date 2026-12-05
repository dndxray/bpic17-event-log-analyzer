import tkinter as tk
from tkinter import filedialog, ttk

from loader import load_cached
from mapping import (NONE_CHOICE, ROLES, apply_mapping, guess_mapping,
                     missing_columns)
from validation import LogError, validate
from worker import Worker


def _short_path(path, limit=55):
    text = str(path)
    return text if len(text) <= limit else "..." + text[-(limit - 3):]


class ImportPanel(ttk.Frame):
    def __init__(self, parent, on_loaded):
        super().__init__(parent, padding=0, style="Card.TFrame")
        self.on_loaded = on_loaded
        self.worker = None
        self._request = 0
        self._path = ""

        ttk.Label(self, text="Impor event log", style="CardHeading.TLabel").grid(
            row=0, column=0, sticky="w")
        self.file_label = ttk.Label(self, text="Belum ada file", style="CardMuted.TLabel")
        self.open_button = ttk.Button(self, text="Pilih file log", style="Accent.TButton",
                                      command=self.choose_file)
        self.progress = ttk.Progressbar(self, mode="indeterminate")
        self.status = ttk.Label(self, text="", style="CardMuted.TLabel")

        self.file_label.grid(row=0, column=1, padx=14, sticky="w")
        self.open_button.grid(row=0, column=2, sticky="e")
        self.progress.grid(row=1, column=0, columnspan=3, pady=(10, 0), sticky="ew")
        self.status.grid(row=2, column=0, columnspan=3, pady=(4, 0), sticky="w")
        self.columnconfigure(1, weight=1)

    def choose_file(self):
        path = filedialog.askopenfilename(
            filetypes=[("Event log (XES / CSV)", "*.xes *.xes.gz *.csv *.tsv"), ("Semua file", "*.*")]
        )
        if not path:
            return
        self._request += 1
        request = self._request
        self._path = path
        self.file_label.config(text=_short_path(path))
        self.status.config(text="Membaca log, mohon tunggu...")
        self.open_button.config(state="disabled")
        self.progress.start(10)
        self.worker = Worker(load_cached, (path,))
        self.worker.start()
        self.after(200, lambda: self.check_worker(request))

    def check_worker(self, request):
        if request != self._request:
            return
        outcome = self.worker.poll()
        if outcome is None:
            self.after(200, lambda: self.check_worker(request))
            return

        self.progress.stop()
        self.open_button.config(state="normal")
        kind, value = outcome
        if kind == "error":
            self.status.config(text=f"Gagal: {value}")
            return

        df, elapsed = value
        note = ""
        is_table = str(self._path).lower().endswith((".csv", ".tsv"))
        if is_table or missing_columns(df):
            mapping = MappingDialog(self, df).show()
            if mapping is None:
                self.status.config(text="Impor dibatalkan: kolom belum dipetakan.")
                return
            try:
                df, bad = apply_mapping(df, mapping)
            except LogError as err:
                self.status.config(text=f"Gagal: {err}")
                return
            if bad:
                note = f" ({bad} baris dengan timestamp tidak valid dibuang)"
        try:
            info = validate(df)
        except LogError as err:
            self.status.config(text=f"Gagal: {err}")
            return

        self.status.config(
            text=f"Berhasil ({elapsed:.1f} detik): {info['cases']} case, {info['events']} event{note}"
        )
        self.on_loaded(df, info)

    def reset(self):
        self._request += 1
        self.worker = None
        self.progress.stop()
        self.progress.config(value=0)
        self.file_label.config(text="Belum ada file")
        self.status.config(text="")
        self.open_button.config(state="normal")


class MappingDialog:
    """Dialog modal: pilih kolom sumber untuk tiap peran (Case ID, Aktivitas, ...)."""

    def __init__(self, parent, df):
        self.df = df
        self.result = None
        self.top = tk.Toplevel(parent)
        self.top.title("Pemetaan kolom")
        self.top.transient(parent.winfo_toplevel())
        self.top.resizable(False, False)
        guess = guess_mapping(df)
        columns = [str(c) for c in df.columns]
        body = ttk.Frame(self.top, padding=14)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Tentukan kolom untuk setiap peran. Kolom bertanda * wajib.",
                  wraplength=360).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        self.vars = {}
        for row, (label, std, required) in enumerate(ROLES, start=1):
            ttk.Label(body, text=label + (" *" if required else "")).grid(
                row=row, column=0, sticky="w", padx=(0, 12), pady=3)
            var = tk.StringVar(value=guess.get(std) or ("" if required else NONE_CHOICE))
            values = columns if required else [NONE_CHOICE] + columns
            ttk.Combobox(body, textvariable=var, values=values, state="readonly",
                         width=32).grid(row=row, column=1, pady=3)
            self.vars[std] = var
        self.error = ttk.Label(body, text="", foreground="#b42318")
        self.error.grid(row=len(ROLES) + 1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        buttons = ttk.Frame(body)
        buttons.grid(row=len(ROLES) + 2, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text="Batal", command=self.top.destroy).pack(side="right")
        ttk.Button(buttons, text="Pakai pemetaan", style="Accent.TButton",
                   command=self._ok).pack(side="right", padx=(0, 6))

    def _ok(self):
        mapping = {}
        for _label, std, required in ROLES:
            value = self.vars[std].get()
            if not value or value == NONE_CHOICE:
                if required:
                    self.error.config(text="Kolom wajib belum dipilih.")
                    return
                value = None
            mapping[std] = value
        chosen = [v for v in mapping.values() if v]
        if len(set(chosen)) != len(chosen):
            self.error.config(text="Satu kolom tidak boleh dipakai dua kali.")
            return
        self.result = mapping
        self.top.destroy()

    def show(self):
        self.top.grab_set()
        self.top.wait_window()
        return self.result


if __name__ == "__main__":
    root = tk.Tk()
    root.title("BPIC17 Analyzer")
    root.geometry("700x160")
    ImportPanel(root, on_loaded=lambda df, info: print(info)).pack(fill="x")
    root.mainloop()