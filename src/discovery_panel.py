import time
import tkinter as tk
from pathlib import Path
from tempfile import NamedTemporaryFile
from tkinter import filedialog, ttk

from discovery import DiscoveryResult, discover_and_evaluate, export_svg, marking_text
from log_summary import format_summary, summarize_log
from results_export import append_result
from worker import run_async

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = ImageTk = None


QUALITY_ROWS = [
    ("soundness", "Soundness", "Model bisa selesai dengan benar, tanpa deadlock/dead transition."),
    ("fitness", "Fitness", "Seberapa banyak perilaku log bisa direplay oleh model."),
    ("precision", "Precision", "Model tidak mengizinkan perilaku di luar yang ada di log."),
    ("generalization", "Generalization", "Model tidak overfit; perilaku wajar yang belum terlihat tetap bisa ditangani."),
    ("simplicity", "Simplicity", "Model sederhana (arc degree rendah)."),
]


class _DiscoveryBody(ttk.Frame):

    def __init__(self, parent):
        super().__init__(parent, padding=10)
        self.df = None
        self.result: DiscoveryResult | None = None
        self._photo = None
        self._raw_image = None
        self.zoom_level = 1.0
        self._run_id = 0
        self._running = False
        self._stage = ""
        self._log_label = ""
        self.bind("<Configure>", lambda _e: self._rewrap())

        self.heading = ttk.Label(
            self, text="Process Discovery dan Kualitas Model: Alpha, Inductive, Heuristics Miner",
            style="PageTitle.TLabel", wraplength=800, justify="left")
        self.heading.pack(anchor="w", pady=(0, 4))
        ttk.Label(
            self,
            text="Discovery selalu memakai log penuh yang diimpor (filter di Filter Builder tidak ikut diterapkan).",
            wraplength=800, justify="left", style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 8))

        self.summary_label = ttk.Label(self, text="Belum ada log dimuat.", wraplength=900,
                                       justify="left", style="CardHeading.TLabel")
        self.summary_label.pack(anchor="w", pady=(0, 8))

        controls = ttk.Frame(self)
        controls.pack(fill="x", pady=(0, 6))

        ttk.Label(controls, text="Algoritma:", style="Muted.TLabel").pack(side="left")
        self.algo = tk.StringVar(value="inductive")
        combo = ttk.Combobox(
            controls, textvariable=self.algo, state="readonly", width=16,
            values=["alpha", "heuristics", "inductive"],
        )
        combo.pack(side="left", padx=(6, 14))
        combo.bind("<<ComboboxSelected>>", lambda _e: self._toggle_params())

        self.heur_frame = ttk.Frame(controls)
        ttk.Label(self.heur_frame, text="dep:", style="Muted.TLabel").pack(side="left")
        self.dep = tk.DoubleVar(value=0.5)
        ttk.Spinbox(self.heur_frame, from_=0.0, to=1.0, increment=0.05,
                    textvariable=self.dep, width=5).pack(side="left", padx=(2, 8))
        ttk.Label(self.heur_frame, text="and:", style="Muted.TLabel").pack(side="left")
        self.and_t = tk.DoubleVar(value=0.65)
        ttk.Spinbox(self.heur_frame, from_=0.0, to=1.0, increment=0.05,
                    textvariable=self.and_t, width=5).pack(side="left", padx=(2, 8))
        ttk.Label(self.heur_frame, text="loop2:", style="Muted.TLabel").pack(side="left")
        self.loop = tk.DoubleVar(value=0.5)
        ttk.Spinbox(self.heur_frame, from_=0.0, to=1.0, increment=0.05,
                    textvariable=self.loop, width=5).pack(side="left", padx=(2, 0))

        self.ind_frame = ttk.Frame(controls)
        ttk.Label(self.ind_frame, text="noise:", style="Muted.TLabel").pack(side="left")
        self.noise = tk.DoubleVar(value=0.0)
        ttk.Spinbox(self.ind_frame, from_=0.0, to=1.0, increment=0.05,
                    textvariable=self.noise, width=5).pack(side="left", padx=(2, 0))

        controls2 = ttk.Frame(self)
        controls2.pack(fill="x", pady=(0, 6), after=controls)
        ttk.Label(controls2, text="Batas waktu soundness (detik, 0 = tanpa batas):",
                  style="Muted.TLabel").pack(side="left")
        self.sound_limit = tk.IntVar(value=600)
        ttk.Spinbox(controls2, from_=0, to=3600, increment=30,
                    textvariable=self.sound_limit, width=6).pack(side="left", padx=(6, 0))

        self.run_button = ttk.Button(controls, text="Jalankan Discovery",
                                     command=self.run, style="Accent.TButton")
        self.run_button.pack(side="right")
        self.status = ttk.Label(controls, text="", style="Muted.TLabel")
        self.status.pack(side="right", padx=12)

        info = ttk.Frame(self)
        info.pack(fill="x", pady=(4, 6))
        self.rule_label = ttk.Label(info, text="", wraplength=800, justify="left",
                                    style="Muted.TLabel")
        self.rule_label.pack(anchor="w")
        self.metrics_label = ttk.Label(info, text="", style="CardHeading.TLabel")
        self.metrics_label.pack(anchor="w")
        self.marking_label = ttk.Label(info, text="", style="Muted.TLabel")
        self.marking_label.pack(anchor="w")

        self.quality_frame = ttk.Frame(self)
        self.quality_frame.pack(fill="x", pady=(2, 6))
        self.quality_vars = {}
        for col, (key, title, hint) in enumerate(QUALITY_ROWS):
            box = ttk.Frame(self.quality_frame, style="Card.TFrame", padding=(10, 4))
            box.grid(row=0, column=col, sticky="nsew", padx=(0, 6))
            self.quality_frame.columnconfigure(col, weight=1)
            ttk.Label(box, text=title, style="CardMuted.TLabel").pack(anchor="w")
            var = tk.StringVar(value="-")
            self.quality_vars[key] = var
            ttk.Label(box, textvariable=var, style="CardHeading.TLabel").pack(anchor="w")
        self.quality_note = ttk.Label(self, text="", wraplength=900, justify="left",
                                      style="Muted.TLabel")
        self.quality_note.pack(anchor="w", pady=(0, 4))

        canvas_frame = ttk.Frame(self)
        self.canvas = tk.Canvas(canvas_frame, background="#ffffff", height=300,
                                highlightthickness=1, highlightbackground="#dde2e8")

        style = ttk.Style()
        style.configure("White.Vertical.TScrollbar", troughcolor="#ffffff", background="#e0e0e0", bordercolor="#ffffff", lightcolor="#e0e0e0", darkcolor="#e0e0e0")
        style.configure("White.Horizontal.TScrollbar", troughcolor="#ffffff", background="#e0e0e0", bordercolor="#ffffff", lightcolor="#e0e0e0", darkcolor="#e0e0e0")

        hscroll = ttk.Scrollbar(canvas_frame, orient="horizontal", command=self.canvas.xview, style="White.Horizontal.TScrollbar")
        vscroll = ttk.Scrollbar(canvas_frame, orient="vertical", command=self.canvas.yview, style="White.Vertical.TScrollbar")

        self.canvas.configure(xscrollcommand=hscroll.set, yscrollcommand=vscroll.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        vscroll.grid(row=0, column=1, sticky="ns")
        hscroll.grid(row=1, column=0, sticky="ew")
        canvas_frame.rowconfigure(0, weight=1)
        canvas_frame.columnconfigure(0, weight=1)

        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind("<ButtonPress-1>", self._on_drag_start)
        self.canvas.bind("<B1-Motion>", self._on_drag_motion)

        self.tree_text = tk.Text(self, height=2, wrap="none", state="disabled",
                                 font=("Courier", 9))
        self.tree_text.pack(fill="x", pady=(6, 0))

        export_row = ttk.Frame(self)
        export_row.pack(fill="x", pady=(6, 0))
        ttk.Button(export_row, text="Fit", command=self.fit_to_canvas).pack(side="left")
        ttk.Button(export_row, text="100%", command=self.reset_zoom).pack(side="left", padx=(6, 0))
        ttk.Button(export_row, text="Simpan PNG...", command=self.export_png).pack(side="right")
        ttk.Button(export_row, text="Simpan SVG...", command=self.export_svg_file).pack(
            side="right", padx=(0, 6))
        ttk.Button(export_row, text="Catat hasil ke CSV...",
                   command=self.export_results).pack(side="right", padx=(0, 6))
        ttk.Button(export_row, text="Salin process tree",
                   command=self.copy_tree).pack(side="right", padx=(0, 6))

        ttk.Button(export_row, text="Arti metrik", command=self.show_metric_help).pack(
            side="left", padx=(6, 0))

        self.tree_text.pack_forget()
        export_row.pack_forget()
        export_row.pack(side="bottom", fill="x", pady=(6, 0))
        self.tree_text.pack(side="bottom", fill="x", pady=(6, 0))
        canvas_frame.pack(side="top", fill="both", expand=True)

        self._toggle_params()

    def show_metric_help(self):
        from tkinter import messagebox
        messagebox.showinfo(
            "Arti metrik",
            "\n\n".join(f"{title}: {hint}" for _key, title, hint in QUALITY_ROWS))

    def _rewrap(self):
        width = max(300, self.winfo_width() - 40)
        for child in self.winfo_children():
            if isinstance(child, ttk.Label):
                child.configure(wraplength=width)
        self.rule_label.configure(wraplength=width)
        self.quality_note.configure(wraplength=width)

    def _toggle_params(self):
        for frame in (self.heur_frame, self.ind_frame):
            frame.pack_forget()
        if self.algo.get() == "heuristics":
            self.heur_frame.pack(side="left", padx=(0, 12))
        elif self.algo.get() == "inductive":
            self.ind_frame.pack(side="left", padx=(0, 12))

    def _on_mousewheel(self, event):
        if self._raw_image is None:
            return

        factor = 1.15 if event.delta > 0 else 1 / 1.15

        x = self.canvas.canvasx(event.x)
        y = self.canvas.canvasy(event.y)

        old_zoom = self.zoom_level
        new_zoom = max(0.05, min(old_zoom * factor, 5.0))

        if old_zoom == new_zoom:
            return

        self.zoom_level = new_zoom

        self._render_current_image()

        ratio = new_zoom / old_zoom
        new_x = x * ratio
        new_y = y * ratio

        bbox = self.canvas.bbox("all")
        if bbox:
            width = bbox[2] - bbox[0]
            height = bbox[3] - bbox[1]

            target_x = new_x - event.x
            target_y = new_y - event.y

            if width > 0:
                self.canvas.xview_moveto(max(0, target_x) / width)
            if height > 0:
                self.canvas.yview_moveto(max(0, target_y) / height)

    def _on_drag_start(self, event):
        self.canvas.scan_mark(event.x, event.y)

    def _on_drag_motion(self, event):
        self.canvas.scan_dragto(event.x, event.y, gain=1)

    def fit_to_canvas(self):
        if self._raw_image is None:
            return
        self.canvas.update_idletasks()
        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        if cw <= 1 or ch <= 1:
            return
        scale_w = cw / self._raw_image.width
        scale_h = ch / self._raw_image.height
        self.zoom_level = max(0.05, min(scale_w, scale_h, 5.0))
        self._render_current_image()
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)

    def reset_zoom(self):
        if self._raw_image is None:
            return
        self.zoom_level = 1.0
        self._render_current_image()
        self.canvas.xview_moveto(0)
        self.canvas.yview_moveto(0)

    def show(self, df):
        self.df = df
        self.reset_result()
        self.summary_label.config(text="Menghitung ringkasan log...")
        self._summary_request = getattr(self, "_summary_request", 0) + 1
        request = self._summary_request
        run_async(
            self, summarize_log, (df,),
            lambda info: self._set_summary(request, info),
            lambda err: self.summary_label.config(text=f"Gagal meringkas log: {err}"))

    def _set_summary(self, request, info):
        if request == getattr(self, "_summary_request", 0):
            self.summary_label.config(text=format_summary(info))

    def reset(self):
        self.df = None
        self._summary_request = getattr(self, "_summary_request", 0) + 1
        self.summary_label.config(text="Belum ada log dimuat.")
        self.reset_result()

    def reset_result(self):
        self._run_id += 1
        self._running = False
        self.run_button.config(state="normal")
        for var in self.quality_vars.values():
            var.set("-")
        self.quality_note.config(text="")
        self.result = None
        self._photo = None
        self._raw_image = None
        self.zoom_level = 1.0
        self.canvas.delete("all")
        self.rule_label.config(text="")
        self.metrics_label.config(text="")
        self.marking_label.config(text="")
        self.status.config(text="")
        self._set_tree_text("")

    def run(self):
        if self.df is None:
            self.status.config(text="Muat file XES terlebih dahulu.")
            return
        if Image is None:
            self.status.config(text="Pillow belum terpasang: pip install Pillow")
            return

        algo = self.algo.get()
        suffix = ".png"
        tmp = NamedTemporaryFile(delete=False, suffix=suffix)
        tmp.close()
        out_png = Path(tmp.name)

        params = {
            "dependency": float(self.dep.get()),
            "and_threshold": float(self.and_t.get()),
            "loop_two": float(self.loop.get()),
            "noise": float(self.noise.get()),
            "soundness_timeout": max(0, int(self.sound_limit.get())),
        }
        self.result = None
        self._photo = None
        self._raw_image = None
        self.canvas.delete("all")
        self.rule_label.config(text="")
        self.metrics_label.config(text="")
        self.marking_label.config(text="")
        self._set_tree_text("")
        self._run_id += 1
        run_id = self._run_id
        for var in self.quality_vars.values():
            var.set("...")
        self.quality_note.config(text="")
        self.status.config(text=f"Menjalankan {algo} + evaluasi kualitas...")
        self.run_button.config(state="disabled")
        self._running = True
        self._stage = "Menyiapkan..."
        started = time.perf_counter()

        def set_stage(text):
            self._stage = text

        def poll():
            if self._running and run_id == self._run_id:
                self.status.config(
                    text=f"[{algo}] {self._stage} ({time.perf_counter() - started:.0f} dtk)")
                self.after(500, poll)

        self.after(500, poll)
        run_async(self, discover_and_evaluate, (algo, self.df, out_png, params, set_stage),
                  lambda r: self._done(run_id, r), lambda e: self._fail(run_id, e))

    def _done(self, run_id, result: DiscoveryResult):
        if run_id != self._run_id:
            return
        self._running = False
        self.result = result
        self._show_quality(result.quality)
        eval_seconds = sum(result.quality.timings.values()) if result.quality else 0.0
        self.status.config(
            text=f"Discovery {result.elapsed_seconds:.2f} dtk · Evaluasi {eval_seconds:.1f} dtk")
        self.run_button.config(state="normal")
        self.rule_label.config(
            text=f"Aturan/parameter: {result.rule} · PM4Py {result.pm4py_version}")
        self.metrics_label.config(
            text=(f"{result.n_cases:,} case · {result.n_events:,} event · "
                  f"{result.n_places} place · {result.n_transitions} transition"
                  ).replace(",", "."))
        self.marking_label.config(
            text=(f"Initial marking: {marking_text(result.im)}  ·  "
                  f"Final marking: {marking_text(result.fm)}"))
        self._load_image(result.image_path)
        self._set_tree_text(result.process_tree or "")

    def _fail(self, run_id, error):
        if run_id != self._run_id:
            return
        self._running = False
        for var in self.quality_vars.values():
            var.set("N/A")
        self.marking_label.config(text="")
        self.quality_note.config(text=f"Discovery gagal, tidak ada hasil baru: {error}")
        self.status.config(text=f"Gagal: {error}")
        self.run_button.config(state="normal")

    def _show_quality(self, quality):
        if quality is None:
            return
        self.quality_vars["soundness"].set(quality.soundness.status)
        notes = []
        if quality.soundness.reason:
            notes.append(f"Soundness: {quality.soundness.reason}")
        for key in ("fitness", "precision", "generalization", "simplicity"):
            metric = getattr(quality, key)
            self.quality_vars[key].set(metric.text())
            if not metric.available:
                notes.append(f"{key} N/A: {metric.error}")
        if quality.timings:
            notes.append("Waktu evaluasi: " + ", ".join(
                f"{name} {sec:.1f}s" for name, sec in quality.timings.items()))
        self.quality_note.config(text="\n".join(notes))

    def _load_image(self, path):
        try:
            self._raw_image = Image.open(path)
            self.zoom_level = 1.0
            self._render_current_image()
        except Exception as e:
            self.status.config(text=f"Gagal memuat gambar: {e}")

    def _render_current_image(self):
        if self._raw_image is None:
            return

        new_w = max(1, int(self._raw_image.width * self.zoom_level))
        new_h = max(1, int(self._raw_image.height * self.zoom_level))
        longest = max(new_w, new_h)
        if longest > 8000:
            factor = 8000 / longest
            self.zoom_level *= factor
            new_w = max(1, int(new_w * factor))
            new_h = max(1, int(new_h * factor))

        image = self._raw_image.resize((new_w, new_h), Image.Resampling.BILINEAR)

        self._photo = ImageTk.PhotoImage(image)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self._photo)
        self.canvas.configure(scrollregion=(0, 0, new_w, new_h))

    def _set_tree_text(self, text):
        self.tree_text.config(state="normal")
        self.tree_text.delete("1.0", "end")
        self.tree_text.insert("1.0", text)
        self.tree_text.config(state="disabled")

    def export_png(self):
        if self.result is None:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".png",
            initialfile=f"petri_{self.result.algorithm}.png",
            filetypes=[("PNG", "*.png")])
        if not path:
            return
        Path(path).write_bytes(Path(self.result.image_path).read_bytes())
        self.status.config(text=f"Tersimpan: {Path(path).name}")

    def export_svg_file(self):
        if self.result is None:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".svg",
            initialfile=f"petri_{self.result.algorithm}.svg",
            filetypes=[("SVG", "*.svg")])
        if not path:
            return
        try:
            export_svg(self.result, path)
            self.status.config(text=f"Tersimpan: {Path(path).name}")
        except Exception as exc:
            self.status.config(text=f"Gagal ekspor SVG: {exc}")

    def export_results(self):
        if self.result is None:
            self.status.config(text="Belum ada hasil untuk dicatat.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", initialfile="hasil_eksperimen.csv",
            filetypes=[("CSV", "*.csv")], confirmoverwrite=False)
        if not path:
            return
        try:
            append_result(path, self.result, self._log_label)
            self.status.config(text=f"Hasil ditambahkan ke {Path(path).name}")
        except Exception as exc:
            self.status.config(text=f"Gagal menyimpan CSV: {exc}")

    def copy_tree(self):
        if self.result and self.result.process_tree:
            self.clipboard_clear()
            self.clipboard_append(self.result.process_tree)


class DiscoveryPanel(ttk.Frame):

    def __init__(self, parent):
        super().__init__(parent)
        self._scroll = tk.Canvas(self, highlightthickness=0, background="#f4f6f8")
        vbar = ttk.Scrollbar(self, orient="vertical", command=self._scroll.yview)
        self._scroll.configure(yscrollcommand=vbar.set)
        self._scroll.pack(side="left", fill="both", expand=True)
        vbar.pack(side="right", fill="y")

        self.body = _DiscoveryBody(self._scroll)
        self._window = self._scroll.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda _e: self._sync())
        self._scroll.bind("<Configure>", lambda _e: self._sync())
        self.bind_all("<MouseWheel>", self._on_wheel, add="+")

    def _sync(self):
        width = self._scroll.winfo_width()
        height = max(self._scroll.winfo_height(), self.body.winfo_reqheight())
        self._scroll.itemconfigure(self._window, width=width, height=height)
        self._scroll.configure(scrollregion=(0, 0, width, height))

    def _on_wheel(self, event):
        if not self.winfo_viewable():
            return
        widget = event.widget
        if widget is self.body.canvas or isinstance(widget, (ttk.Treeview, tk.Text)):
            return
        if self._scroll.yview() == (0.0, 1.0):
            return
        self._scroll.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def show(self, df):
        self.body.show(df)

    def reset(self):
        self.body.reset()

    @property
    def _log_label(self):
        return self.body._log_label

    @_log_label.setter
    def _log_label(self, value):
        self.body._log_label = value