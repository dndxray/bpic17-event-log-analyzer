import tkinter as tk
from pathlib import Path
from tempfile import NamedTemporaryFile
from tkinter import filedialog, ttk

from discovery import (DiscoveryResult, discover_alpha, discover_heuristics,
                       discover_inductive)
from worker import run_async

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = ImageTk = None


class DiscoveryPanel(ttk.Frame):

    def __init__(self, parent):
        super().__init__(parent, padding=10)
        self.df = None
        self.result: DiscoveryResult | None = None
        self._photo = None
        self._raw_image = None
        self.zoom_level = 1.0

        self.heading = ttk.Label(
            self, text="Process Discovery: Alpha, Heuristics, Inductive Miner",
            style="PageTitle.TLabel", wraplength=800, justify="left")
        self.heading.pack(anchor="w", pady=(0, 4))
        ttk.Label(
            self,
            text=("Discovery dijalankan pada log aktif. Filter level case dari latihan "
                  "lain TIDAK diterapkan otomatis; gunakan log penuh atau filter manual."),
            wraplength=800, justify="left", style="Muted.TLabel",
        ).pack(anchor="w", pady=(0, 8))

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

        canvas_frame = ttk.Frame(self)
        canvas_frame.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(canvas_frame, background="#ffffff",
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

        self.tree_text = tk.Text(self, height=4, wrap="none", state="disabled",
                                 font=("Courier", 9))
        self.tree_text.pack(fill="x", pady=(6, 0))

        export_row = ttk.Frame(self)
        export_row.pack(fill="x", pady=(6, 0))
        ttk.Button(export_row, text="Fit", command=self.fit_to_canvas).pack(side="left")
        ttk.Button(export_row, text="100%", command=self.reset_zoom).pack(side="left", padx=(6, 0))
        ttk.Button(export_row, text="Simpan PNG...", command=self.export_png).pack(side="right")
        ttk.Button(export_row, text="Salin process tree",
                   command=self.copy_tree).pack(side="right", padx=(0, 6))

        self._toggle_params()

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

    def reset(self):
        self.df = None
        self.reset_result()

    def reset_result(self):
        self.result = None
        self._photo = None
        self._raw_image = None
        self.zoom_level = 1.0
        self.canvas.delete("all")
        self.rule_label.config(text="")
        self.metrics_label.config(text="")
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

        if algo == "alpha":
            fn, args = discover_alpha, (self.df, out_png)
        elif algo == "heuristics":
            fn, args = discover_heuristics, (
                self.df, out_png,
                float(self.dep.get()), float(self.and_t.get()), float(self.loop.get()),
            )
        else:
            fn, args = discover_inductive, (self.df, out_png, float(self.noise.get()))

        self.status.config(text=f"Menjalankan {algo}...")
        self.run_button.config(state="disabled")
        run_async(self, fn, args, self._done, self._fail)

    def _done(self, result: DiscoveryResult):
        self.result = result
        self.status.config(text=f"Selesai dalam {result.elapsed_seconds:.1f}s")
        self.run_button.config(state="normal")
        self.rule_label.config(
            text=f"Aturan/parameter: {result.rule} · PM4Py {result.pm4py_version}")
        self.metrics_label.config(
            text=(f"{result.n_cases:,} case · {result.n_events:,} event · "
                  f"{result.n_places} place · {result.n_transitions} transition"
                  ).replace(",", "."))
        self._load_image(result.image_path)
        self._set_tree_text(result.process_tree or "")

    def _fail(self, error):
        self.status.config(text=f"Gagal: {error}")
        self.run_button.config(state="normal")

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

        image = self._raw_image.resize((new_w, new_h), Image.Resampling.LANCZOS)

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

    def copy_tree(self):
        if self.result and self.result.process_tree:
            self.clipboard_clear()
            self.clipboard_append(self.result.process_tree)