"""
Catalog Manifest Editor
GUI utilitário para gerar e editar catalog_manifest.txt
Integrado com o projeto romsrepository (https://emuladores.pythonanywhere.com)
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import threading
import json
import io
import csv
import requests
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass

# ─────────────────────── Constantes ───────────────────────

API_BASE_DEFAULT = "https://emuladores.pythonanywhere.com"
DEFAULT_SOURCE_ID = 1

_SCRIPT_DIR = Path(__file__).parent
_MNEMONIC_MAP_CANDIDATES = [
    Path(r"e:\projects\lemuroid\Lemuroid\mnemonico_map.json"),
    _SCRIPT_DIR.parent.parent / "projects" / "lemuroid" / "Lemuroid" / "mnemonico_map.json",
    _SCRIPT_DIR / "mnemonico_map.json",
    _SCRIPT_DIR.parent / "mnemonico_map.json",
    _SCRIPT_DIR.parent / "fillromsarchive" / "mnemonico_map.json",
]

MNEMONIC_MAP: Dict[str, str] = {}
for _p in _MNEMONIC_MAP_CANDIDATES:
    if _p.exists():
        with open(_p, "r", encoding="utf-8") as _f:
            MNEMONIC_MAP = json.load(_f)
        break

if not MNEMONIC_MAP:
    # fallback básico para não travar a app
    MNEMONIC_MAP = {"snes": "snes", "nes": "nes", "psx": "psx", "gba": "gba"}

# Mapa inverso: valor do servidor → chave local
REVERSE_MAP: Dict[str, str] = {v: k for k, v in MNEMONIC_MAP.items()}


# ─────────────────────── Modelos de dados ───────────────────────

@dataclass
class ManifestEntry:
    # Formato: manifest_path|título|cover_url|popularityIndex|isRepresentative
    manifest_path: str      # "mnemonic/filename.ext"
    title: str = ""         # campo 1 — título do jogo
    cover_url: str = ""     # campo 2 — URL da capa
    popularity: int = 0     # campo 3
    is_representative: int = 1  # campo 4 (default 1 = representante)

    @property
    def mnemonic(self) -> str:
        return self.manifest_path.split("/", 1)[0]

    @property
    def filename(self) -> str:
        parts = self.manifest_path.split("/", 1)
        return parts[1] if len(parts) > 1 else ""

    def to_line(self) -> str:
        # Pipe é o separador — remover de campos de texto evita corrupção
        title = self.title.replace("|", "").strip()
        cover = self.cover_url.replace("|", "").strip()
        return f"{self.manifest_path}|{title}|{cover}|{self.popularity}|{self.is_representative}"

    @classmethod
    def from_line(cls, line: str) -> Optional["ManifestEntry"]:
        line = line.strip()
        if not line or "|" not in line:
            return None
        parts = line.split("|")
        mp = parts[0].strip()
        if not mp or "/" not in mp:
            return None
        title     = parts[1].strip() if len(parts) > 1 else ""
        cover_url = parts[2].strip() if len(parts) > 2 else ""
        try:
            popularity = int(parts[3].strip()) if len(parts) > 3 else 0
        except (ValueError, IndexError):
            popularity = 0
        try:
            is_rep = int(parts[4].strip()) if len(parts) > 4 else 1
        except (ValueError, IndexError):
            is_rep = 1
        return cls(mp, title, cover_url, popularity, is_rep)


# ─────────────────────── I/O do manifest ───────────────────────

class ManifestFile:
    def __init__(self):
        self.path: Optional[Path] = None
        self.entries: List[ManifestEntry] = []

    def load(self, path: str) -> int:
        self.path = Path(path)
        self.entries = []
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                entry = ManifestEntry.from_line(line)
                if entry:
                    self.entries.append(entry)
        return len(self.entries)

    def save(self, path: Optional[str] = None) -> int:
        save_path = Path(path) if path else self.path
        if not save_path:
            raise ValueError("Nenhum caminho especificado")
        with open(save_path, "w", encoding="utf-8") as f:
            for e in self.entries:
                f.write(e.to_line() + "\n")
        self.path = save_path
        return len(self.entries)

    def get_mnemonics(self) -> List[str]:
        seen: set = set()
        result: List[str] = []
        for e in self.entries:
            if e.mnemonic not in seen:
                seen.add(e.mnemonic)
                result.append(e.mnemonic)
        return result

    def get_entries_by_mnemonic(self, mnemonic: str) -> List[ManifestEntry]:
        return [e for e in self.entries if e.mnemonic == mnemonic]

    def add_entries(self, entries: List[ManifestEntry]):
        self.entries.extend(entries)

    def remove_entry(self, manifest_path: str):
        self.entries = [e for e in self.entries if e.manifest_path != manifest_path]

    def update_entry(self, old_path: str, new_entry: ManifestEntry):
        for i, e in enumerate(self.entries):
            if e.manifest_path == old_path:
                self.entries[i] = new_entry
                return


# ─────────────────────── Cliente da API ───────────────────────

class APIClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "ManifestEditor/1.0"})

    def fetch_entries(self, server_mnemonic: str, source_id: int) -> List[ManifestEntry]:
        """Busca entradas do servidor para um mnemônico. Retorna lista de ManifestEntry."""
        payload = {
            "mnemonicos": [{
                "name": server_mnemonic,
                "source_id": source_id,
                "infos": ["name", "cover2d_url"],
            }]
        }
        resp = self.session.post(
            f"{self.base_url}/api/catalog/manifest",
            json=payload,
            timeout=120,
        )
        resp.raise_for_status()
        data = resp.json()
        entries: List[ManifestEntry] = []
        local_key = REVERSE_MAP.get(server_mnemonic, server_mnemonic)
        for e in data.get("entries", []):
            mp = e.get("manifest_path", "")
            if not mp or "/" not in mp:
                continue
            _, rest = mp.split("/", 1)
            local_mp = f"{local_key}/{rest}"
            entries.append(ManifestEntry(
                manifest_path=local_mp,
                title=e.get("name") or "",
                cover_url=e.get("cover2d_url") or "",
                popularity=0,
                is_representative=1,
            ))
        return entries

    def update_info(self, server_manifest_path: str, fields: Dict[str, str]) -> bool:
        """Atualiza INFO via import_csv (manifest_path no formato do servidor)."""
        row = {"manifest_path": server_manifest_path, **fields}
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=list(row.keys()))
        writer.writeheader()
        writer.writerow(row)
        csv_bytes = buf.getvalue().encode("utf-8")
        try:
            resp = self.session.post(
                f"{self.base_url}/api/info/import_csv",
                files={"file": ("update.csv", csv_bytes, "text/csv")},
                data={"dry_run": "false"},
                timeout=60,
            )
            return resp.status_code == 200
        except Exception:
            return False

    def add_rom(self, server_mnemonic: str, filename: str, link: str,
                size: str, fmt: str, source_id: int) -> Tuple[bool, str]:
        """Insere e/ou atualiza ROM no servidor. Funciona com INSERT IGNORE e ON DUPLICATE KEY."""
        # 1. Resolve console_id
        try:
            r = self.session.get(
                f"{self.base_url}/api/mnemonico/resolve",
                params={"name": server_mnemonic},
                timeout=30,
            )
            if r.status_code != 200:
                return False, f"Mnemônico '{server_mnemonic}' não encontrado (HTTP {r.status_code})"
            console_id = r.json().get("console_id")
            if console_id is None:
                return False, f"Servidor não retornou console_id para '{server_mnemonic}'"
        except Exception as exc:
            return False, str(exc)

        # 2. CSV reutilizado para INSERT e UPDATE
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=["name", "link", "size"])
        writer.writeheader()
        writer.writerow({"name": filename, "link": link, "size": size})
        csv_bytes = buf.getvalue().encode("utf-8")
        form = {"console_id": str(console_id), "source_id": str(source_id)}

        try:
            # 3. INSERT (ON DUPLICATE KEY UPDATE no servidor novo; INSERT IGNORE no antigo)
            r_ins = self.session.post(
                f"{self.base_url}/api/roms/import_csv",
                files={"file": ("roms.csv", csv_bytes, "text/csv")},
                data=form,
                timeout=60,
            )
            if r_ins.status_code != 200:
                return False, f"Erro ao inserir: HTTP {r_ins.status_code} — {r_ins.text[:200]}"

            ins_data = r_ins.json()
            processed = ins_data.get("processed", 0)
            if processed == 0:
                return False, "Nenhuma linha processada — verifique nome do arquivo e link."
            ins = ins_data.get("inserted", 0)

            # 4. Força UPDATE do link/size via endpoint dedicado.
            #    Garante que link correto sobrescreve entrada antiga (INSERT IGNORE não substitui).
            r_upd = self.session.post(
                f"{self.base_url}/api/roms/update_links_csv",
                files={"file": ("upd.csv", csv_bytes, "text/csv")},
                data=form,
                timeout=60,
            )
            if r_upd.status_code != 200:
                action = "inserida" if ins > 0 else "possivelmente já existia"
                return True, (f"ROM {action} (update_links_csv retornou HTTP {r_upd.status_code}"
                              f" — link pode não ter sido atualizado)")

            upd = r_upd.json().get("updated", 0)

            if ins > 0:
                return True, "ROM inserida no servidor"
            if upd > 0:
                return True, "ROM atualizada no servidor (link corrigido)"
            # ins=0 e upd=0: dados já estavam corretos no servidor
            return True, "ROM já existia no servidor com link idêntico"

        except Exception as exc:
            return False, str(exc)

    def delete_rom(self, server_manifest_path: str, source_id: Optional[int] = None) -> Tuple[bool, str]:
        """Remove ROM do servidor."""
        body: Dict = {"manifest_path": server_manifest_path}
        if source_id is not None:
            body["source_id"] = source_id
        try:
            resp = self.session.post(
                f"{self.base_url}/api/rom/delete",
                json=body,
                timeout=30,
            )
            if resp.status_code == 200:
                deleted = resp.json().get("deleted", 0)
                return True, f"{deleted} ROM(s) removida(s) do servidor"
            return False, f"Erro HTTP {resp.status_code}: {resp.text[:200]}"
        except Exception as exc:
            return False, str(exc)


# ─────────────────────── Diálogos auxiliares ───────────────────────

def _center(window: tk.Toplevel, parent: tk.Tk):
    window.update_idletasks()
    px = parent.winfo_x() + parent.winfo_width() // 2
    py = parent.winfo_y() + parent.winfo_height() // 2
    w = window.winfo_width()
    h = window.winfo_height()
    window.geometry(f"+{px - w // 2}+{py - h // 2}")


class EditRomDialog(tk.Toplevel):
    """Diálogo para editar campos de um ROM existente."""

    def __init__(self, parent_window: tk.Tk, entry: ManifestEntry):
        super().__init__(parent_window)
        self.title("Editar ROM")
        self.resizable(False, False)
        self.transient(parent_window)
        self.result: Optional[ManifestEntry] = None

        frame = ttk.Frame(self, padding=14)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Arquivo:", anchor="e").grid(row=0, column=0, sticky="e", pady=4, padx=(0, 6))
        ttk.Label(frame, text=entry.filename, foreground="gray").grid(row=0, column=1, sticky="w")

        ttk.Label(frame, text="Título:", anchor="e").grid(row=1, column=0, sticky="e", pady=4, padx=(0, 6))
        self._title_var = tk.StringVar(value=entry.title)
        ttk.Entry(frame, textvariable=self._title_var, width=56).grid(row=1, column=1, sticky="ew")

        ttk.Label(frame, text="Cover URL:", anchor="e").grid(row=2, column=0, sticky="e", pady=4, padx=(0, 6))
        self._cover_var = tk.StringVar(value=entry.cover_url)
        ttk.Entry(frame, textvariable=self._cover_var, width=56).grid(row=2, column=1, sticky="ew")

        ttk.Label(frame, text="Popularidade:", anchor="e").grid(row=3, column=0, sticky="e", pady=4, padx=(0, 6))
        self._pop_var = tk.StringVar(value=str(entry.popularity))
        ttk.Entry(frame, textvariable=self._pop_var, width=10).grid(row=3, column=1, sticky="w")

        self._is_rep_var = tk.BooleanVar(value=bool(entry.is_representative))
        ttk.Checkbutton(frame, text="Representante do grupo", variable=self._is_rep_var).grid(
            row=4, column=1, sticky="w", pady=2)

        frame.columnconfigure(1, weight=1)

        btn_bar = ttk.Frame(frame)
        btn_bar.grid(row=5, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(btn_bar, text="Cancelar", command=self.destroy).pack(side="left", padx=4)
        ttk.Button(btn_bar, text="Salvar", command=self._on_save).pack(side="left", padx=4)

        self.grab_set()
        _center(self, parent_window)
        self._entry = entry

    def _on_save(self):
        try:
            pop = int(self._pop_var.get() or "0")
        except ValueError:
            pop = 0
        self.result = ManifestEntry(
            manifest_path=self._entry.manifest_path,
            title=self._title_var.get().strip(),
            cover_url=self._cover_var.get().strip(),
            popularity=pop,
            is_representative=1 if self._is_rep_var.get() else 0,
        )
        self.destroy()


class AddRomDialog(tk.Toplevel):
    """Diálogo para adicionar novo ROM ao manifest (e opcionalmente ao servidor)."""

    def __init__(self, parent_window: tk.Tk, mnemonic: str, show_server_fields: bool):
        super().__init__(parent_window)
        self.title("Adicionar ROM")
        self.resizable(False, False)
        self.transient(parent_window)
        self.result: Optional[ManifestEntry] = None
        self.server_data: Optional[Dict] = None  # link, size, format

        frame = ttk.Frame(self, padding=14)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Mnemônico:", anchor="e").grid(row=0, column=0, sticky="e", pady=3, padx=(0, 6))
        ttk.Label(frame, text=mnemonic, foreground="gray").grid(row=0, column=1, sticky="w")

        ttk.Label(frame, text="Arquivo:", anchor="e").grid(row=1, column=0, sticky="e", pady=3, padx=(0, 6))
        self._file_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self._file_var, width=56).grid(row=1, column=1, sticky="ew")

        ttk.Label(frame, text="Título:", anchor="e").grid(row=2, column=0, sticky="e", pady=3, padx=(0, 6))
        self._title_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self._title_var, width=56).grid(row=2, column=1, sticky="ew")

        ttk.Label(frame, text="Cover URL:", anchor="e").grid(row=3, column=0, sticky="e", pady=3, padx=(0, 6))
        self._cover_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self._cover_var, width=56).grid(row=3, column=1, sticky="ew")

        ttk.Label(frame, text="Popularidade:", anchor="e").grid(row=4, column=0, sticky="e", pady=3, padx=(0, 6))
        self._pop_var = tk.StringVar(value="0")
        ttk.Entry(frame, textvariable=self._pop_var, width=10).grid(row=4, column=1, sticky="w")

        self._is_rep_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(frame, text="Representante do grupo", variable=self._is_rep_var).grid(
            row=5, column=1, sticky="w", pady=2)

        next_row = 6
        self._link_var = self._size_var = self._fmt_var = None
        if show_server_fields:
            ttk.Separator(frame, orient="horizontal").grid(
                row=next_row, column=0, columnspan=2, sticky="ew", pady=6)
            next_row += 1
            ttk.Label(frame,
                      text="Dados do servidor  (URL de download obrigatória — ex: https://huggingface.co/...)",
                      foreground="#555", font=("", 9, "italic")).grid(
                row=next_row, column=0, columnspan=2, sticky="w", pady=(0, 4))
            next_row += 1

            ttk.Label(frame, text="Link download\n(https://...):", anchor="e", justify="right").grid(
                row=next_row, column=0, sticky="e", pady=3, padx=(0, 6))
            self._link_var = tk.StringVar()
            link_entry = ttk.Entry(frame, textvariable=self._link_var, width=56)
            link_entry.grid(row=next_row, column=1, sticky="ew")
            # placeholder visual
            link_entry.insert(0, "https://")
            link_entry.bind("<FocusIn>",
                lambda e, w=link_entry: w.delete(0, "end") if w.get() == "https://" else None)
            link_entry.bind("<FocusOut>",
                lambda e, w=link_entry: w.insert(0, "https://") if w.get().strip() == "" else None)
            next_row += 1

            ttk.Label(frame, text="Tamanho:", anchor="e").grid(row=next_row, column=0, sticky="e", pady=3, padx=(0, 6))
            self._size_var = tk.StringVar()
            size_frame = ttk.Frame(frame)
            size_frame.grid(row=next_row, column=1, sticky="w")
            ttk.Entry(size_frame, textvariable=self._size_var, width=16).pack(side="left")
            ttk.Label(size_frame, text="  Formato:").pack(side="left")
            self._fmt_var = tk.StringVar()
            ttk.Entry(size_frame, textvariable=self._fmt_var, width=10).pack(side="left", padx=4)
            next_row += 1

        frame.columnconfigure(1, weight=1)

        btn_bar = ttk.Frame(frame)
        btn_bar.grid(row=next_row, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(btn_bar, text="Cancelar", command=self.destroy).pack(side="left", padx=4)
        ttk.Button(btn_bar, text="Adicionar", command=self._on_add).pack(side="left", padx=4)

        self._mnemonic = mnemonic
        self.grab_set()
        _center(self, parent_window)

    def _on_add(self):
        filename = self._file_var.get().strip()
        if not filename:
            messagebox.showwarning("Aviso", "Nome do arquivo é obrigatório.", parent=self)
            return

        try:
            pop = int(self._pop_var.get() or "0")
        except ValueError:
            pop = 0
        self.result = ManifestEntry(
            manifest_path=f"{self._mnemonic}/{filename}",
            title=self._title_var.get().strip(),
            cover_url=self._cover_var.get().strip(),
            popularity=pop,
            is_representative=1 if self._is_rep_var.get() else 0,
        )
        if self._link_var is not None:
            link = self._link_var.get().strip()
            link_valido = bool(link) and link != "https://" and (
                link.startswith("http://") or link.startswith("https://"))
            if link_valido:
                self.server_data = {
                    "link":   link,
                    "size":   self._size_var.get().strip(),
                    "format": self._fmt_var.get().strip(),
                }
            else:
                # Link ausente/inválido: salva localmente, pula servidor
                self.server_data = None
                messagebox.showinfo(
                    "Salvo apenas localmente",
                    "ROM adicionada ao manifest local.\n\n"
                    "Para refletir no servidor, informe a URL de download completa "
                    "(http:// ou https://).",
                    parent=self,
                )
        self.destroy()


# ─────────────────────── Aplicação principal ───────────────────────

class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Catalog Manifest Editor")
        self.root.geometry("1050x730")
        self.root.minsize(820, 580)

        self.manifest = ManifestFile()
        self.reflect_server = tk.BooleanVar(value=False)
        self.source_id_var = tk.StringVar(value=str(DEFAULT_SOURCE_ID))
        self.api_base_var  = tk.StringVar(value=API_BASE_DEFAULT)

        self._current_mnem_entries: List[ManifestEntry] = []
        self._tree_items: List[ManifestEntry] = []  # índice numérico → entry

        self._build_ui()

    # ── Construção da UI ──────────────────────────────────────────

    def _build_ui(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=6, pady=6)

        gen_frame  = ttk.Frame(self.notebook)
        edit_frame = ttk.Frame(self.notebook)

        self.notebook.add(gen_frame,  text="  Gerar Novo Manifest  ")
        self.notebook.add(edit_frame, text="  Editar Manifest  ")

        self._build_generate_tab(gen_frame)
        self._build_edit_tab(edit_frame)

    # ── Aba Gerar ─────────────────────────────────────────────────

    def _build_generate_tab(self, parent: ttk.Frame):
        # Configurações
        cfg = ttk.LabelFrame(parent, text="Configurações")
        cfg.pack(fill="x", padx=8, pady=4)

        ttk.Label(cfg, text="Source ID:").grid(row=0, column=0, sticky="w", padx=6, pady=4)
        ttk.Entry(cfg, textvariable=self.source_id_var, width=6).grid(row=0, column=1, sticky="w", padx=2)
        ttk.Label(cfg, text="API Base:").grid(row=0, column=2, sticky="w", padx=6)
        ttk.Entry(cfg, textvariable=self.api_base_var, width=44).grid(row=0, column=3, sticky="ew", padx=4)
        cfg.columnconfigure(3, weight=1)

        ttk.Label(cfg, text="Salvar em:").grid(row=1, column=0, sticky="w", padx=6, pady=4)
        self._gen_output_var = tk.StringVar(value=str(Path.cwd() / "catalog_manifest.txt"))
        ttk.Entry(cfg, textvariable=self._gen_output_var, width=52).grid(row=1, column=1, columnspan=2, sticky="ew", padx=2)
        ttk.Button(cfg, text="…", width=3, command=self._gen_browse_output).grid(row=1, column=3, sticky="w", padx=4)

        # Sistemas
        sys_lf = ttk.LabelFrame(parent, text="Sistemas")
        sys_lf.pack(fill="x", padx=8, pady=4)

        ctrl = ttk.Frame(sys_lf)
        ctrl.pack(fill="x", padx=4, pady=(4, 0))
        ttk.Button(ctrl, text="Selecionar Todos", command=self._gen_select_all).pack(side="left", padx=2)
        ttk.Button(ctrl, text="Limpar Todos",     command=self._gen_clear_all).pack(side="left", padx=2)

        cb_outer = ttk.Frame(sys_lf)
        cb_outer.pack(fill="x", padx=4, pady=4)

        self._gen_check_vars: Dict[str, tk.BooleanVar] = {}
        mnems = list(MNEMONIC_MAP.keys())
        cols = 5
        for i, mnem in enumerate(mnems):
            var = tk.BooleanVar(value=False)
            self._gen_check_vars[mnem] = var
            server = MNEMONIC_MAP[mnem]
            label = f"{mnem}  ({server})" if server != mnem else mnem
            ttk.Checkbutton(cb_outer, text=label, variable=var).grid(
                row=i // cols, column=i % cols, sticky="w", padx=8, pady=1)

        # Botão + progresso
        run_bar = ttk.Frame(parent)
        run_bar.pack(fill="x", padx=8, pady=4)

        self._gen_btn = ttk.Button(run_bar, text="▶  Gerar Manifest", command=self._do_generate)
        self._gen_btn.pack(side="left", padx=4)

        self._gen_prog_var = tk.DoubleVar()
        self._gen_prog = ttk.Progressbar(run_bar, variable=self._gen_prog_var, maximum=100, length=200)
        self._gen_prog.pack(side="left", padx=6)

        self._gen_status_var = tk.StringVar(value="Aguardando")
        ttk.Label(run_bar, textvariable=self._gen_status_var, width=28).pack(side="left")

        # Log
        log_lf = ttk.LabelFrame(parent, text="Log")
        log_lf.pack(fill="both", expand=True, padx=8, pady=4)

        self._gen_log = scrolledtext.ScrolledText(log_lf, height=10, state="disabled",
                                                   font=("Consolas", 9), wrap="word")
        self._gen_log.pack(fill="both", expand=True, padx=4, pady=4)

    def _gen_browse_output(self):
        path = filedialog.asksaveasfilename(
            title="Salvar manifest como…",
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            initialfile="catalog_manifest.txt",
        )
        if path:
            self._gen_output_var.set(path)

    def _gen_select_all(self):
        for v in self._gen_check_vars.values():
            v.set(True)

    def _gen_clear_all(self):
        for v in self._gen_check_vars.values():
            v.set(False)

    def _gen_log_line(self, msg: str):
        def _do():
            self._gen_log.configure(state="normal")
            self._gen_log.insert("end", msg + "\n")
            self._gen_log.see("end")
            self._gen_log.configure(state="disabled")
        self.root.after(0, _do)

    def _do_generate(self):
        selected = [m for m, v in self._gen_check_vars.items() if v.get()]
        if not selected:
            messagebox.showwarning("Aviso", "Selecione pelo menos um sistema.")
            return

        try:
            source_id = int(self.source_id_var.get() or "1")
        except ValueError:
            source_id = 1
        output_path = self._gen_output_var.get().strip()
        api_base    = self.api_base_var.get().strip() or API_BASE_DEFAULT

        # Limpa log
        self._gen_log.configure(state="normal")
        self._gen_log.delete("1.0", "end")
        self._gen_log.configure(state="disabled")

        self._gen_btn.configure(state="disabled")
        self.root.after(0, lambda: self._gen_status_var.set("Gerando…"))
        self.root.after(0, lambda: self._gen_prog_var.set(0))

        client = APIClient(api_base)

        def run():
            all_entries: List[ManifestEntry] = []
            try:
                self._gen_log_line(f"Gerando manifest para {len(selected)} sistema(s)…")
                self._gen_log_line(f"Source ID: {source_id} | API: {api_base}\n")

                for i, mnem in enumerate(selected):
                    server_mnem = MNEMONIC_MAP[mnem]
                    self._gen_log_line(f"[{i+1}/{len(selected)}] {mnem}  →  {server_mnem} …")
                    self.root.after(0, lambda v=i/len(selected)*100: self._gen_prog_var.set(v))
                    self.root.after(0, lambda m=mnem: self._gen_status_var.set(f"Buscando {m}…"))

                    try:
                        entries = client.fetch_entries(server_mnem, source_id)
                        all_entries.extend(entries)
                        self._gen_log_line(f"    → {len(entries)} ROMs")
                    except Exception as exc:
                        self._gen_log_line(f"    → ERRO: {exc}")

                # Escreve arquivo
                self._gen_log_line(f"\nEscrevendo {len(all_entries)} entradas…")
                with open(output_path, "w", encoding="utf-8") as f:
                    for e in all_entries:
                        f.write(e.to_line() + "\n")

                self._gen_log_line(f"Salvo em: {output_path}")
                self._gen_log_line(f"\n✓ Concluído — {len(all_entries)} ROMs de {len(selected)} sistemas")
                self.root.after(0, lambda: self._gen_prog_var.set(100))
                self.root.after(0, lambda: self._gen_status_var.set(f"OK — {len(all_entries)} ROMs"))

            except Exception as exc:
                self._gen_log_line(f"\nERRO FATAL: {exc}")
                self.root.after(0, lambda: self._gen_status_var.set("Erro"))
            finally:
                self.root.after(0, lambda: self._gen_btn.configure(state="normal"))

        threading.Thread(target=run, daemon=True).start()

    # ── Aba Editar ────────────────────────────────────────────────

    def _build_edit_tab(self, parent: ttk.Frame):
        # Arquivo
        file_lf = ttk.LabelFrame(parent, text="Arquivo")
        file_lf.pack(fill="x", padx=8, pady=4)

        self._edit_path_var = tk.StringVar()
        ttk.Entry(file_lf, textvariable=self._edit_path_var, width=66).pack(side="left", padx=6, pady=6, fill="x", expand=True)
        ttk.Button(file_lf, text="Browse",   command=self._edit_browse).pack(side="left", padx=2)
        ttk.Button(file_lf, text="Carregar", command=self._edit_load).pack(side="left", padx=2, pady=2)

        # Sistema
        sys_bar = ttk.Frame(parent)
        sys_bar.pack(fill="x", padx=8, pady=2)

        ttk.Label(sys_bar, text="Mnemônico:").pack(side="left")
        self._edit_mnem_var = tk.StringVar()
        self._edit_mnem_combo = ttk.Combobox(sys_bar, textvariable=self._edit_mnem_var,
                                              state="readonly", width=22)
        self._edit_mnem_combo.pack(side="left", padx=6)
        self._edit_mnem_combo.bind("<<ComboboxSelected>>", lambda e: self._on_mnem_select())

        ttk.Button(sys_bar, text="+ Adicionar novo mnemônico",
                   command=self._add_new_mnemonic).pack(side="left", padx=8)

        self._edit_count_var = tk.StringVar(value="")
        ttk.Label(sys_bar, textvariable=self._edit_count_var, foreground="#666").pack(side="left")

        # Filtro
        flt_bar = ttk.Frame(parent)
        flt_bar.pack(fill="x", padx=8, pady=2)
        ttk.Label(flt_bar, text="Filtro:").pack(side="left")
        self._edit_filter_var = tk.StringVar()
        self._edit_filter_var.trace_add("write", lambda *_: self._apply_filter())
        ttk.Entry(flt_bar, textvariable=self._edit_filter_var, width=32).pack(side="left", padx=6)
        ttk.Button(flt_bar, text="Limpar", command=lambda: self._edit_filter_var.set("")).pack(side="left")

        # Tabela
        tree_frame = ttk.Frame(parent)
        tree_frame.pack(fill="both", expand=True, padx=8, pady=2)

        cols = ("filename", "title", "cover_url", "popularity", "rep")
        self._tree = ttk.Treeview(tree_frame, columns=cols, show="headings", height=16,
                                   selectmode="browse")
        self._tree.heading("filename",   text="Arquivo",   anchor="w")
        self._tree.heading("title",      text="Título",    anchor="w")
        self._tree.heading("cover_url",  text="Cover URL", anchor="w")
        self._tree.heading("popularity", text="Pop",       anchor="center")
        self._tree.heading("rep",        text="Rep",       anchor="center")

        self._tree.column("filename",   width=300, minwidth=140, stretch=True)
        self._tree.column("title",      width=200, minwidth=80,  stretch=True)
        self._tree.column("cover_url",  width=260, minwidth=80,  stretch=True)
        self._tree.column("popularity", width=48,  minwidth=40,  stretch=False)
        self._tree.column("rep",        width=36,  minwidth=30,  stretch=False)

        vsb = ttk.Scrollbar(tree_frame, orient="vertical",   command=self._tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=self._tree.xview)
        self._tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self._tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        tree_frame.grid_rowconfigure(0, weight=1)
        tree_frame.grid_columnconfigure(0, weight=1)

        self._tree.bind("<Double-1>", lambda _: self._edit_entry())

        # Botões de ação
        btn_bar = ttk.Frame(parent)
        btn_bar.pack(fill="x", padx=8, pady=4)

        ttk.Button(btn_bar, text="+ Adicionar ROM", command=self._add_entry).pack(side="left", padx=2)
        ttk.Button(btn_bar, text="✎  Editar",       command=self._edit_entry).pack(side="left", padx=2)
        ttk.Button(btn_bar, text="🗑  Remover",      command=self._remove_entry).pack(side="left", padx=2)

        ttk.Separator(btn_bar, orient="vertical").pack(side="left", fill="y", padx=10)
        ttk.Checkbutton(btn_bar, text="Refletir no servidor", variable=self.reflect_server).pack(side="left")

        ttk.Separator(btn_bar, orient="vertical").pack(side="left", fill="y", padx=10)
        ttk.Button(btn_bar, text="💾  Salvar Manifest", command=self._save_manifest).pack(side="right", padx=4)

        # Status
        self._edit_status_var = tk.StringVar(value="Nenhum arquivo carregado")
        ttk.Label(parent, textvariable=self._edit_status_var, foreground="#555").pack(
            padx=10, pady=2, anchor="w")

        self._filtered_entries: List[ManifestEntry] = []

    # ── Ações da aba Editar ───────────────────────────────────────

    def _edit_browse(self):
        path = filedialog.askopenfilename(
            title="Abrir catalog_manifest.txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if path:
            self._edit_path_var.set(path)

    def _edit_load(self):
        path = self._edit_path_var.get().strip()
        if not path:
            messagebox.showwarning("Aviso", "Selecione um arquivo primeiro.")
            return
        try:
            count = self.manifest.load(path)
            mnems = self.manifest.get_mnemonics()
            self._edit_mnem_combo["values"] = mnems
            if mnems:
                self._edit_mnem_combo.set(mnems[0])
                self._on_mnem_select()
            self._edit_status_var.set(f"Carregado: {count} entradas | {len(mnems)} sistemas")
        except Exception as exc:
            messagebox.showerror("Erro", f"Falha ao carregar: {exc}")

    def _on_mnem_select(self):
        mnem = self._edit_mnem_var.get()
        self._current_mnem_entries = self.manifest.get_entries_by_mnemonic(mnem)
        self._edit_count_var.set(f"({len(self._current_mnem_entries)} ROMs)")
        self._edit_filter_var.set("")
        self._apply_filter()

    def _apply_filter(self):
        query = self._edit_filter_var.get().lower()
        if query:
            self._filtered_entries = [e for e in self._current_mnem_entries
                                      if query in e.filename.lower()]
        else:
            self._filtered_entries = list(self._current_mnem_entries)
        self._refresh_tree()

    def _refresh_tree(self):
        self._tree.delete(*self._tree.get_children())
        self._tree_items = list(self._filtered_entries)
        for i, e in enumerate(self._tree_items):
            self._tree.insert("", "end", iid=str(i),
                              values=(e.filename, e.title, e.cover_url,
                                      e.popularity, e.is_representative))

    def _selected_entry(self) -> Optional[ManifestEntry]:
        sel = self._tree.selection()
        if not sel:
            return None
        try:
            return self._tree_items[int(sel[0])]
        except (ValueError, IndexError):
            return None

    def _api_client(self) -> APIClient:
        return APIClient(self.api_base_var.get().strip() or API_BASE_DEFAULT)

    def _source_id(self) -> int:
        try:
            return int(self.source_id_var.get() or "1")
        except ValueError:
            return 1

    # ── Add ROM ──────────────────────────────────────────────────

    def _add_entry(self):
        mnem = self._edit_mnem_var.get()
        if not mnem:
            messagebox.showinfo("Aviso", "Carregue um manifest e selecione um mnemônico primeiro.")
            return
        dlg = AddRomDialog(self.root, mnem, show_server_fields=self.reflect_server.get())
        self.root.wait_window(dlg)
        if dlg.result is None:
            return

        new_entry = dlg.result
        self.manifest.add_entries([new_entry])
        self._on_mnem_select()

        # Rola até o novo item (último da lista filtrada) e o seleciona
        children = self._tree.get_children()
        if children:
            self._tree.see(children[-1])
            self._tree.selection_set(children[-1])

        # Mostra prévia da linha que será gravada no manifest
        line_preview = new_entry.to_line()
        self._edit_status_var.set(f"Local: {line_preview[:100]}{'…' if len(line_preview) > 100 else ''}")

        if self.reflect_server.get() and dlg.server_data:
            server_mnem = MNEMONIC_MAP.get(mnem, mnem)
            sd = dlg.server_data
            # Captura estado na thread principal antes de spawnar
            api = self._api_client()
            src = self._source_id()
            title_val   = new_entry.title
            cover_val   = new_entry.cover_url
            fname       = new_entry.filename
            self._edit_status_var.set(
                f"ROM '{fname}' adicionada localmente. Enviando ao servidor…")

            def _on_server_error(msg: str):
                self._edit_status_var.set("⚠ Erro ao adicionar no servidor")
                messagebox.showerror(
                    "Erro no servidor",
                    f"A ROM foi adicionada ao manifest local, mas o servidor retornou erro:\n\n{msg}",
                )

            def _add_srv():
                ok, msg = api.add_rom(
                    server_mnem, fname,
                    sd.get("link", ""), sd.get("size", ""), sd.get("format", ""), src)
                if not ok:
                    self.root.after(0, lambda m=msg: _on_server_error(m))
                    return
                # Envia título e capa para a tabela INFO
                info_fields: Dict[str, str] = {}
                if title_val:
                    info_fields["name"] = title_val
                if cover_val:
                    info_fields["cover2d_url"] = cover_val
                info_ok = True
                if info_fields:
                    info_ok = api.update_info(f"{server_mnem}/{fname}", info_fields)

                def _on_ok(m=msg, iok=info_ok):
                    detail = m if iok else f"{m}\n⚠ Título/capa não foram enviados para INFO (verifique conexão)."
                    self._edit_status_var.set(f"✓ {detail}")
                    messagebox.showinfo("Servidor", detail)
                self.root.after(0, _on_ok)

            threading.Thread(target=_add_srv, daemon=True).start()
        else:
            self._edit_status_var.set(f"ROM '{new_entry.filename}' adicionada ao manifest.")

    # ── Edit ROM ─────────────────────────────────────────────────

    def _edit_entry(self):
        entry = self._selected_entry()
        if not entry:
            messagebox.showinfo("Aviso", "Selecione um ROM para editar.")
            return
        dlg = EditRomDialog(self.root, entry)
        self.root.wait_window(dlg)
        if dlg.result is None:
            return

        self.manifest.update_entry(entry.manifest_path, dlg.result)

        if self.reflect_server.get():
            mnem = entry.mnemonic
            server_mnem = MNEMONIC_MAP.get(mnem, mnem)
            server_mp = f"{server_mnem}/{entry.filename}"
            changed: Dict[str, str] = {}
            if dlg.result.title     != entry.title:
                changed["title"]     = dlg.result.title
            if dlg.result.cover_url != entry.cover_url:
                changed["cover_url"] = dlg.result.cover_url
            if changed:
                # Traduz nomes locais → colunas da tabela INFO no servidor
                server_fields: Dict[str, str] = {}
                if "title"     in changed: server_fields["name"]       = changed["title"]
                if "cover_url" in changed: server_fields["cover2d_url"] = changed["cover_url"]
                api = self._api_client()
                self._edit_status_var.set("Atualizando INFO no servidor…")
                def _update_srv():
                    ok = api.update_info(server_mp, server_fields)
                    if ok:
                        def _ok():
                            self._edit_status_var.set("✓ INFO atualizada no servidor")
                            messagebox.showinfo("Servidor", "INFO atualizada no servidor com sucesso.")
                        self.root.after(0, _ok)
                    else:
                        def _err():
                            self._edit_status_var.set("⚠ Erro ao atualizar no servidor")
                            messagebox.showerror("Erro no servidor",
                                "Falha ao atualizar a INFO da ROM no servidor.\n"
                                "Verifique a conexão e as configurações de API.")
                        self.root.after(0, _err)
                threading.Thread(target=_update_srv, daemon=True).start()
            else:
                self._edit_status_var.set("Editado localmente (nenhuma mudança de URL para refletir).")

        self._on_mnem_select()

    # ── Remove ROM ───────────────────────────────────────────────

    def _remove_entry(self):
        entry = self._selected_entry()
        if not entry:
            messagebox.showinfo("Aviso", "Selecione um ROM para remover.")
            return
        extra = "\n\nIsto também removerá do servidor." if self.reflect_server.get() else ""
        if not messagebox.askyesno("Confirmar", f"Remover '{entry.filename}'?{extra}"):
            return

        self.manifest.remove_entry(entry.manifest_path)

        if self.reflect_server.get():
            mnem = entry.mnemonic
            server_mnem = MNEMONIC_MAP.get(mnem, mnem)
            server_mp = f"{server_mnem}/{entry.filename}"
            api = self._api_client()
            src = self._source_id()
            self._edit_status_var.set(f"Removendo '{entry.filename}' do servidor…")
            def _del_srv():
                ok, msg = api.delete_rom(server_mp, src)
                if ok:
                    def _ok(m=msg):
                        self._edit_status_var.set(f"✓ {m}")
                        messagebox.showinfo("Servidor", m)
                    self.root.after(0, _ok)
                else:
                    def _err(m=msg):
                        self._edit_status_var.set("⚠ Erro ao remover do servidor")
                        messagebox.showerror("Erro no servidor",
                            f"A ROM foi removida do manifest local, mas o servidor retornou erro:\n\n{m}")
                    self.root.after(0, _err)
            threading.Thread(target=_del_srv, daemon=True).start()
        else:
            self._edit_status_var.set(f"ROM '{entry.filename}' removida do manifest.")

        self._on_mnem_select()

    # ── Save manifest ────────────────────────────────────────────

    def _save_manifest(self):
        if not self.manifest.entries:
            messagebox.showinfo("Aviso", "Nenhuma entrada para salvar.")
            return
        save_path = self._edit_path_var.get().strip() or (str(self.manifest.path) if self.manifest.path else None)
        if not save_path:
            save_path = filedialog.asksaveasfilename(
                title="Salvar manifest",
                defaultextension=".txt",
                filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            )
            if not save_path:
                return
        try:
            count = self.manifest.save(save_path)
            self._edit_path_var.set(save_path)
            self._edit_status_var.set(f"✓ Salvo: {count} entradas → {save_path}")
            messagebox.showinfo("Salvo com sucesso",
                                f"{count} entradas salvas em:\n{save_path}")
        except Exception as exc:
            messagebox.showerror("Erro ao salvar", f"Falha ao salvar o manifest:\n\n{exc}")

    # ── Adicionar novo mnemônico ──────────────────────────────────

    def _add_new_mnemonic(self):
        existing = set(self.manifest.get_mnemonics())
        available = [m for m in MNEMONIC_MAP if m not in existing]
        if not available:
            messagebox.showinfo("Info", "Todos os mnemônicos já estão no manifest.")
            return
        self._show_add_mnemonic_dialog(available)

    def _show_add_mnemonic_dialog(self, available: List[str]):
        dlg = tk.Toplevel(self.root)
        dlg.title("Adicionar Mnemônico ao Manifest")
        dlg.geometry("520x460")
        dlg.transient(self.root)
        dlg.resizable(False, True)

        ttk.Label(dlg, text="Selecione os sistemas a incluir no manifest:",
                  padding=(10, 8)).pack(anchor="w")

        # Scrollable checkboxes
        outer = ttk.Frame(dlg)
        outer.pack(fill="both", expand=True, padx=8, pady=0)

        canvas = tk.Canvas(outer, borderwidth=0, highlightthickness=0)
        vsb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        inner.bind("<Configure>",
                   lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=vsb.set)
        canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        check_vars: Dict[str, tk.BooleanVar] = {}
        cols = 3
        for i, mnem in enumerate(available):
            var = tk.BooleanVar(value=False)
            check_vars[mnem] = var
            server = MNEMONIC_MAP[mnem]
            label = f"{mnem}  ({server})" if server != mnem else mnem
            ttk.Checkbutton(inner, text=label, variable=var).grid(
                row=i // cols, column=i % cols, sticky="w", padx=8, pady=2)

        # Bottom bar
        bottom = ttk.Frame(dlg)
        bottom.pack(fill="x", padx=8, pady=8)

        status_var = tk.StringVar(value="")
        ttk.Label(bottom, textvariable=status_var, foreground="#555").pack(side="left", padx=4)

        add_btn = ttk.Button(bottom, text="Adicionar ao Manifest")
        add_btn.pack(side="right", padx=4)
        ttk.Button(bottom, text="Cancelar", command=dlg.destroy).pack(side="right", padx=4)

        def on_add():
            selected = [m for m, v in check_vars.items() if v.get()]
            if not selected:
                messagebox.showwarning("Aviso", "Selecione pelo menos um sistema.", parent=dlg)
                return
            add_btn.configure(state="disabled")
            src_id  = self._source_id()
            api_url = self.api_base_var.get().strip() or API_BASE_DEFAULT
            client  = APIClient(api_url)

            def run():
                all_new: List[ManifestEntry] = []
                for i, mnem in enumerate(selected):
                    server_mnem = MNEMONIC_MAP[mnem]
                    dlg.after(0, lambda m=mnem, n=i:
                              status_var.set(f"Buscando {m}… ({n+1}/{len(selected)})"))
                    try:
                        entries = client.fetch_entries(server_mnem, src_id)
                        all_new.extend(entries)
                        dlg.after(0, lambda m=mnem, c=len(entries):
                                  status_var.set(f"{m}: {c} ROMs"))
                    except Exception as exc:
                        dlg.after(0, lambda e=str(exc): status_var.set(f"Erro: {e}"))

                self.manifest.add_entries(all_new)
                mnems = self.manifest.get_mnemonics()

                def finish():
                    self._edit_mnem_combo["values"] = mnems
                    if selected:
                        self._edit_mnem_combo.set(selected[-1])
                        self._on_mnem_select()
                    self._edit_status_var.set(
                        f"Adicionados {len(all_new)} ROMs de {len(selected)} sistema(s).")
                    dlg.destroy()

                dlg.after(0, finish)

            threading.Thread(target=run, daemon=True).start()

        add_btn.configure(command=on_add)
        _center(dlg, self.root)
        dlg.grab_set()


# ─────────────────────── Entry point ───────────────────────

def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
