import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import tkinter as tk
from tkinter import ttk

from about import get_about_info
from case_explorer_panel import CaseExplorerPanel
from filter_builder_panel import FilterBuilderPanel
from discovery_panel import DiscoveryPanel
from import_panel import ImportPanel
from overview_panel import OverviewPanel
from theme import (ACCENT, ACCENT_SOFT, FONT, HOVER, MUTED, SIDEBAR, TEXT, apply_theme)


class AboutPanel(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=14)
        ttk.Label(self, text="Tentang aplikasi", style="PageTitle.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        for row, (key, value) in enumerate(get_about_info().items(), start=1):
            ttk.Label(self, text=key, style="Muted.TLabel").grid(
                row=row, column=0, sticky="nw", padx=(0, 20), pady=2)
            ttk.Label(self, text=value, wraplength=560, justify="left").grid(
                row=row, column=1, sticky="w", pady=2)


def main():
    sys.setswitchinterval(0.001)  # beri Tk kesempatan lebih sering saat PM4Py menghitung
    root = tk.Tk()
    root.title("Process Mining Event Log Analyzer")
    width = min(1180, root.winfo_screenwidth() - 40)
    height = min(820, root.winfo_screenheight() - 150)
    root.geometry(f"{width}x{height}+10+10")
    root.minsize(900, 520)
    apply_theme(root)

    shell = ttk.Frame(root, style="App.TFrame")
    shell.pack(fill="both", expand=True)

    sidebar = ttk.Frame(shell, style="Sidebar.TFrame", width=220)
    sidebar.pack(side="left", fill="y")
    sidebar.pack_propagate(False)

    main_area = ttk.Frame(shell, style="App.TFrame")
    main_area.pack(side="left", fill="both", expand=True)

    header = ttk.Frame(main_area, style="Header.TFrame", padding=(24, 10, 24, 8))
    header.pack(fill="x")
    ttk.Label(header, text="Process Mining Event Log Analyzer",
              style="Title.TLabel").pack(side="left")
    ttk.Separator(main_area, orient="horizontal").pack(fill="x")

    content = ttk.Frame(main_area, style="App.TFrame", padding=(20, 8, 20, 10))
    content.rowconfigure(0, weight=1)
    content.columnconfigure(0, weight=1)
    content.grid_propagate(False)

    overview = OverviewPanel(content)
    explorer = CaseExplorerPanel(content)
    builder = FilterBuilderPanel(
        content, on_open_case=lambda cid: open_case(cid),
        on_filtered=lambda df, run: apply_active(df, run))
    discovery = DiscoveryPanel(content)
    about = AboutPanel(content)
    data_panels = [overview, builder, explorer, discovery]
    pages = data_panels + [about]
    for page in pages:
        page.grid(row=0, column=0, sticky="nsew")

    nav_buttons = {}
    current = {"page": overview}

    def show_page(panel):
        panel.tkraise()
        current["page"] = panel
        for page, button in nav_buttons.items():
            selected = page is panel
            button.configure(
                bg=ACCENT_SOFT if selected else SIDEBAR,
                fg=ACCENT if selected else TEXT,
                font=(FONT, 10, "bold") if selected else (FONT, 10),
            )

    def open_case(case_id):
        show_page(explorer)
        explorer.open_case(case_id)

    def add_section(text):
        ttk.Label(sidebar, text=text, style="SidebarSection.TLabel").pack(
            fill="x", padx=24, pady=(18, 6))

    def add_nav(text, panel):
        button = tk.Button(
            sidebar, text=text, anchor="w", relief="flat", bd=0,
            bg=SIDEBAR, fg=TEXT, activebackground=HOVER, activeforeground=TEXT,
            highlightthickness=0, font=(FONT, 10), padx=22, pady=8,
            cursor="hand2", command=lambda p=panel: show_page(p),
        )
        button.pack(fill="x", padx=10, pady=1)
        button.bind(
            "<Enter>",
            lambda _e, p=panel, b=button: b.config(bg=HOVER) if current["page"] is not p else None,
        )
        button.bind(
            "<Leave>",
            lambda _e, p=panel, b=button: b.config(
                bg=ACCENT_SOFT if current["page"] is p else SIDEBAR),
        )
        nav_buttons[panel] = button

    brand = ttk.Frame(sidebar, style="Sidebar.TFrame")
    brand.pack(fill="x", padx=22, pady=(22, 4))
    ttk.Label(brand, text="Process Mining", style="Brand.TLabel").pack(anchor="w")
    ttk.Label(brand, text="Event Log Analyzer", style="BrandSub.TLabel").pack(anchor="w")

    add_section("RINGKASAN")
    add_nav("Overview", overview)
    add_section("ANALISIS LOG")
    add_nav("Filter Builder", builder)
    add_nav("Case Explorer", explorer)
    add_section("PROCESS DISCOVERY")
    add_nav("Discovery", discovery)
    add_section("LAINNYA")
    add_nav("About", about)

    footer = ttk.Frame(sidebar, style="Sidebar.TFrame")
    footer.pack(side="bottom", fill="x", padx=10, pady=(8, 14))
    ttk.Label(footer, text="Tahap 1 dan 2", style="SidebarMuted.TLabel").pack(
        anchor="w", padx=14, pady=(0, 8))
    close_button = tk.Button(
        footer, text="Tutup aplikasi", anchor="w", relief="flat", bd=0,
        bg=SIDEBAR, fg=MUTED, activebackground=HOVER, activeforeground=TEXT,
        highlightthickness=0, font=(FONT, 9), padx=14, pady=7,
        cursor="hand2", command=root.destroy,
    )
    close_button.pack(fill="x")
    close_button.bind("<Enter>", lambda _e: close_button.config(fg=TEXT))
    close_button.bind("<Leave>", lambda _e: close_button.config(fg=MUTED))

    import_card = ttk.Frame(main_area, style="Card.TFrame", padding=(16, 8))
    import_card.pack(fill="x", padx=20, pady=(8, 0))

    def apply_active(df, run):
        """Log aktif = hasil filter. Overview dan Case Explorer memakainya."""
        full = state["df"]
        total = full["case:concept:name"].nunique() if full is not None else 0
        filtered = run is not None and bool(run.steps)
        note = (f"Log hasil filter: {df['case:concept:name'].nunique()} dari {total} case"
                if filtered else "")
        overview.show(df)
        explorer.show(df)
        overview.set_note(note)
        explorer.set_note(note)

    def on_loaded(df, info):
        state["df"] = df
        discovery._log_label = import_panel.file_label.cget("text")
        discovery.show(df)       # Discovery (Tahap 2) tetap memakai log penuh
        builder.show(df)         # memicu apply_active -> Overview dan Case Explorer

    def rerun():
        if state["df"] is None:
            return
        discovery.show(state["df"])
        builder.reapply()

    def reset():
        state["df"] = None
        for panel in data_panels:
            panel.reset()
        import_panel.reset()
        show_page(overview)

    state = {"df": None}
    import_panel = ImportPanel(import_card, on_loaded=on_loaded)
    import_panel.pack(fill="x")

    actions = ttk.Frame(header, style="Header.TFrame")
    actions.pack(side="right")
    ttk.Button(actions, text="Hitung ulang", command=rerun).pack(side="right")
    ttk.Button(actions, text="Reset", command=reset).pack(side="right", padx=(0, 6))

    content.pack(fill="both", expand=True)
    show_page(overview)
    root.mainloop()


if __name__ == "__main__":
    main()