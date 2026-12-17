#!/usr/bin/env python3
"""GUI Converter between Yu-Gi-Oh! Master Duel .ydk and .json deck formats."""

import json
import os
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

APP_DIR = Path(__file__).resolve().parent
DEFAULT_YDK_IDS_PATH = APP_DIR / "Data" / "YdkIds.txt"

DEFAULT_DECK_TEMPLATE = {
    "regulation_id": 1065,
    "regulation_name": "IDS_CARDMENU_REGULATION_NORMAL",
    "accessory": {
        "box": 1080001,
        "sleeve": 1070001,
        "field": 1090001,
        "object": 1100001,
        "av_base": 0,
        "avatar_id": -1,
        "coin": 1180001,
        "ex_sleeve": 0,
    },
    "pick_cards": {
        "ids": {"1": 0, "2": 0, "3": 0},
        "r": {"1": 1, "2": 1, "3": 1},
    },
}


def load_id_mappings(ydk_ids_path: Path) -> tuple[dict[str, int], dict[int, str]]:
    """Load YdkIds.txt into (ydk_to_json, json_to_ydk) dictionaries."""
    ydk_to_json: dict[str, int] = {}
    json_to_ydk: dict[int, str] = {}
    with ydk_ids_path.open("r", encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split()
            if len(parts) < 2:
                continue
            ydk_id, json_id_str = parts[0], parts[1]
            try:
                json_id = int(json_id_str)
            except ValueError:
                continue
            ydk_to_json[ydk_id] = json_id
            if json_id not in json_to_ydk:
                json_to_ydk[json_id] = ydk_id
    return ydk_to_json, json_to_ydk


def parse_ydk(ydk_path: Path) -> tuple[list[str], list[str]]:
    """Parse a .ydk file into (main_ids, extra_ids), ignoring !side."""
    main_ids: list[str] = []
    extra_ids: list[str] = []
    section = None

    with ydk_path.open("r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("#main"):
                section = "main"
                continue
            if line.startswith("#extra"):
                section = "extra"
                continue
            if line.startswith("!side"):
                break
            if line.startswith("#") or line.startswith("!"):
                continue
            if section == "main":
                main_ids.append(line)
            elif section == "extra":
                extra_ids.append(line)

    return main_ids, extra_ids


def convert_ydk_to_json(
    ydk_path: Path,
    output_path: Path,
    ydk_to_json: dict[str, int],
    template_path: Path | None = None,
) -> tuple[int, int, list[str]]:
    """Convert .ydk to .json. Returns (main_count, extra_count, missing_ids)."""
    main_ydk, extra_ydk = parse_ydk(ydk_path)
    missing_ids: list[str] = []

    main_json: list[int] = []
    for cid in main_ydk:
        if cid in ydk_to_json:
            main_json.append(ydk_to_json[cid])
        else:
            missing_ids.append(cid)

    extra_json: list[int] = []
    for cid in extra_ydk:
        if cid in ydk_to_json:
            extra_json.append(ydk_to_json[cid])
        else:
            missing_ids.append(cid)

    base = json.loads(json.dumps(DEFAULT_DECK_TEMPLATE))
    if template_path and template_path.is_file():
        with template_path.open("r", encoding="utf-8") as tf:
            tpl_data = json.load(tf)
        for key in ("regulation_id", "regulation_name", "accessory"):
            if key in tpl_data:
                base[key] = tpl_data[key]

    now = int(time.time())
    deck_data = {
        "name": ydk_path.stem,
        "ct": now,
        "et": now,
        "regulation_id": base["regulation_id"],
        "regulation_name": base["regulation_name"],
        "accessory": base["accessory"],
        "pick_cards": base["pick_cards"],
        "m": {"ids": main_json, "r": [1] * len(main_json)},
        "e": {"ids": extra_json, "r": [1] * len(extra_json)},
        "s": {"ids": [], "r": []},
    }

    with output_path.open("w", encoding="utf-8") as out:
        json.dump(deck_data, out, separators=(",", ":"))

    return len(main_json), len(extra_json), missing_ids


def convert_json_to_ydk(
    json_path: Path,
    output_path: Path,
    json_to_ydk: dict[int, str],
) -> tuple[int, int, list[int]]:
    """Convert .json to .ydk. Returns (main_count, extra_count, missing_ids)."""
    with json_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    missing_ids: list[int] = []
    main_ydk: list[str] = []
    for cid in data.get("m", {}).get("ids", []):
        if cid in json_to_ydk:
            main_ydk.append(json_to_ydk[cid])
        else:
            missing_ids.append(cid)

    extra_ydk: list[str] = []
    for cid in data.get("e", {}).get("ids", []):
        if cid in json_to_ydk:
            extra_ydk.append(json_to_ydk[cid])
        else:
            missing_ids.append(cid)

    lines = ["#created by YdkJsonConverter", "#main", *main_ydk, "#extra", *extra_ydk]
    with output_path.open("w", encoding="utf-8") as out:
        out.write("\n".join(lines) + "\n")

    return len(main_ydk), len(extra_ydk), missing_ids


class ConverterApp(tk.Tk):
    """Main Tkinter GUI for YDK <-> JSON conversion."""

    def __init__(self) -> None:
        super().__init__()
        self.title("YGO Master Duel: YDK <-> JSON Converter")
        self.geometry("680x440")
        self.minsize(600, 400)

        self.ydk_ids_var = tk.StringVar(value=str(DEFAULT_YDK_IDS_PATH))
        self.input_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.template_var = tk.StringVar()
        self.mode_var = tk.StringVar(value="auto")

        self.ydk_to_json: dict[str, int] = {}
        self.json_to_ydk: dict[int, str] = {}

        self._build_ui()
        self._load_mappings()

    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 6}
        main_frame = ttk.Frame(self, padding=12)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # YdkIds.txt path
        ttk.Label(main_frame, text="File YdkIds.txt:").grid(row=0, column=0, sticky=tk.W, **pad)
        ttk.Entry(main_frame, textvariable=self.ydk_ids_var, width=52).grid(row=0, column=1, sticky=tk.EW, **pad)
        ttk.Button(main_frame, text="Browse...", command=self._browse_ydk_ids).grid(row=0, column=2, **pad)

        # Input file
        ttk.Label(main_frame, text="File Input (.ydk / .json):").grid(row=1, column=0, sticky=tk.W, **pad)
        ttk.Entry(main_frame, textvariable=self.input_var, width=52).grid(row=1, column=1, sticky=tk.EW, **pad)
        ttk.Button(main_frame, text="Browse...", command=self._browse_input).grid(row=1, column=2, **pad)

        # Output file
        ttk.Label(main_frame, text="File Output:").grid(row=2, column=0, sticky=tk.W, **pad)
        ttk.Entry(main_frame, textvariable=self.output_var, width=52).grid(row=2, column=1, sticky=tk.EW, **pad)
        ttk.Button(main_frame, text="Browse...", command=self._browse_output).grid(row=2, column=2, **pad)

        # Optional template JSON
        ttk.Label(main_frame, text="Template .json (Opsional):").grid(row=3, column=0, sticky=tk.W, **pad)
        ttk.Entry(main_frame, textvariable=self.template_var, width=52).grid(row=3, column=1, sticky=tk.EW, **pad)
        ttk.Button(main_frame, text="Browse...", command=self._browse_template).grid(row=3, column=2, **pad)

        # Mode selection
        mode_frame = ttk.LabelFrame(main_frame, text="Mode Konversi", padding=8)
        mode_frame.grid(row=4, column=0, columnspan=3, sticky=tk.EW, **pad)
        ttk.Radiobutton(mode_frame, text="Auto (berdasarkan ekstensi)", variable=self.mode_var, value="auto").pack(side=tk.LEFT, padx=8)
        ttk.Radiobutton(mode_frame, text=".ydk -> .json", variable=self.mode_var, value="ydk2json").pack(side=tk.LEFT, padx=8)
        ttk.Radiobutton(mode_frame, text=".json -> .ydk", variable=self.mode_var, value="json2ydk").pack(side=tk.LEFT, padx=8)

        # Convert button
        ttk.Button(main_frame, text="Konversi Sekarang", command=self._run_convert).grid(
            row=5, column=0, columnspan=3, pady=10, ipadx=16, ipady=4
        )

        # Log area
        ttk.Label(main_frame, text="Log:").grid(row=6, column=0, sticky=tk.W, padx=10)
        self.log_text = tk.Text(main_frame, height=9, state=tk.DISABLED, wrap=tk.WORD)
        self.log_text.grid(row=7, column=0, columnspan=3, sticky=tk.NSEW, padx=10, pady=(2, 8))

        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(7, weight=1)

    def _log(self, message: str) -> None:
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _load_mappings(self) -> None:
        path = Path(self.ydk_ids_var.get().strip())
        if not path.is_file():
            self._log(f"[WARNING] YdkIds.txt tidak ditemukan di: {path}")
            return
        try:
            self.ydk_to_json, self.json_to_ydk = load_id_mappings(path)
            self._log(f"[OK] Berhasil memuat {len(self.ydk_to_json)} mapping ID dari {path.name}")
        except Exception as exc:
            self._log(f"[ERROR] Gagal memuat YdkIds.txt: {exc}")

    def _browse_ydk_ids(self) -> None:
        path = filedialog.askopenfilename(
            title="Pilih YdkIds.txt",
            initialdir=str(APP_DIR / "Data"),
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if path:
            self.ydk_ids_var.set(path)
            self._load_mappings()

    def _browse_input(self) -> None:
        path = filedialog.askopenfilename(
            title="Pilih File Input (.ydk atau .json)",
            initialdir=str(APP_DIR),
            filetypes=[("Deck files", "*.ydk *.json"), ("YDK files", "*.ydk"), ("JSON files", "*.json"), ("All files", "*.*")],
        )
        if path:
            self.input_var.set(path)
            in_path = Path(path)
            if in_path.suffix.lower() == ".ydk":
                self.output_var.set(str(in_path.with_suffix(".json")))
            elif in_path.suffix.lower() == ".json":
                self.output_var.set(str(in_path.with_suffix(".ydk")))

    def _browse_output(self) -> None:
        in_path = Path(self.input_var.get().strip())
        default_ext = ".json" if in_path.suffix.lower() == ".ydk" else ".ydk"
        path = filedialog.asksaveasfilename(
            title="Simpan File Output",
            initialdir=str(in_path.parent if in_path.parent.exists() else APP_DIR),
            defaultextension=default_ext,
            filetypes=[("JSON files", "*.json"), ("YDK files", "*.ydk"), ("All files", "*.*")],
        )
        if path:
            self.output_var.set(path)

    def _browse_template(self) -> None:
        path = filedialog.askopenfilename(
            title="Pilih Template .json (Opsional)",
            initialdir=str(APP_DIR),
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if path:
            self.template_var.set(path)

    def _run_convert(self) -> None:
        if not self.ydk_to_json:
            self._load_mappings()
            if not self.ydk_to_json:
                messagebox.showerror("Error", "File YdkIds.txt belum dimuat atau tidak valid.")
                return

        in_str = self.input_var.get().strip()
        out_str = self.output_var.get().strip()
        if not in_str or not out_str:
            messagebox.showwarning("Peringatan", "Pilih file input dan output terlebih dahulu.")
            return

        in_path = Path(in_str)
        out_path = Path(out_str)
        if not in_path.is_file():
            messagebox.showerror("Error", f"File input tidak ditemukan:\n{in_path}")
            return

        mode = self.mode_var.get()
        if mode == "auto":
            ext = in_path.suffix.lower()
            if ext == ".ydk":
                mode = "ydk2json"
            elif ext == ".json":
                mode = "json2ydk"
            else:
                messagebox.showerror("Error", "Tidak bisa mendeteksi mode dari ekstensi file. Pilih mode secara manual.")
                return

        tpl_str = self.template_var.get().strip()
        tpl_path = Path(tpl_str) if tpl_str else None

        try:
            if mode == "ydk2json":
                m_cnt, e_cnt, missing = convert_ydk_to_json(in_path, out_path, self.ydk_to_json, tpl_path)
                self._log(f"[SUKSES] {in_path.name} -> {out_path.name} (Main: {m_cnt}, Extra: {e_cnt})")
            else:
                m_cnt, e_cnt, missing = convert_json_to_ydk(in_path, out_path, self.json_to_ydk)
                self._log(f"[SUKSES] {in_path.name} -> {out_path.name} (Main: {m_cnt}, Extra: {e_cnt})")

            if missing:
                self._log(f"[WARNING] {len(missing)} ID tidak ditemukan di YdkIds.txt: {', '.join(map(str, missing[:10]))}")
            messagebox.showinfo("Sukses", f"Konversi selesai!\nOutput: {out_path}")
        except Exception as exc:
            self._log(f"[ERROR] Konversi gagal: {exc}")
            messagebox.showerror("Error", f"Konversi gagal:\n{exc}")


if __name__ == "__main__":
    app = ConverterApp()
    app.mainloop()
