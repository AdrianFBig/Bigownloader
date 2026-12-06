from __future__ import annotations

import base64
import hashlib
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import uuid
import webbrowser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import customtkinter as ctk
import psutil
from PIL import Image
from tkinter import filedialog, messagebox


APP_NAME = "Bigownloader"
APP_CREDIT = "Desenvolvido por Adrian Big"
APP_VERSION = "1.3.10"
GITHUB_REPOSITORY = "AdrianFBig/Bigownloader"
GITHUB_LATEST_RELEASE_API = (
    f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases/latest"
)
GITHUB_RELEASES_API = (
    f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases?per_page=20"
)
GITHUB_RELEASES_PAGE = f"https://github.com/{GITHUB_REPOSITORY}/releases"

# Pares de cores no formato (claro, escuro), reconhecidos pelo CustomTkinter.
COLORS: dict[str, tuple[str, str]] = {
    "window": ("#F4F6FA", "#10151D"),
    "surface": ("#FFFFFF", "#18212D"),
    "surface_alt": ("#F1F5FA", "#202B39"),
    "border": ("#DDE5EF", "#2B394A"),
    "input_border": ("#C9D5E3", "#34465D"),
    "field": ("#FAFBFD", "#0B1422"),
    "card_inset": ("#F5F8FC", "#0D1726"),
    "text": ("#182230", "#EEF3FA"),
    "muted": ("#68778B", "#9BA8BA"),
    "subtle": ("#7A8798", "#8291A6"),
    "accent_text": ("#2457A6", "#A9C7FF"),
    "accent_bg": ("#E7EFFB", "#142641"),
    "primary": ("#2878E5", "#2878E5"),
    "primary_hover": ("#1F65C4", "#1F65C4"),
    "button_secondary": ("#E8EEF6", "#243750"),
    "button_secondary_hover": ("#D8E3F0", "#304966"),
    "format_badge": ("#E4EEFC", "#203D62"),
    "format_text": ("#2457A6", "#B9D7FF"),
    "warning": ("#946200", "#E6BD75"),
    "info": ("#2363B8", "#7DB7FF"),
    "success": ("#1C7C43", "#73D6A0"),
    "danger": ("#C62828", "#FF8585"),
    "neutral": ("#64748B", "#AAB4C2"),
    "pause": ("#DBE7F5", "#294462"),
    "pause_hover": ("#CBDCF0", "#365A7D"),
    "cancel": ("#FCE8EA", "#713B46"),
    "cancel_hover": ("#F8D4D9", "#944A59"),
    "progress_bg": ("#DFE6EF", "#26364B"),
    "scrollbar": ("#CBD5E1", "#2A3D57"),
    "scrollbar_hover": ("#AEBCCD", "#3B5678"),
    "outline_hover": ("#DDE6F2", "#17263A"),
}

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


def runtime_base_dir() -> Path:
    """Diretório do script ou diretório temporário extraído pelo PyInstaller."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent


def executable_folder() -> Path:
    """Pasta onde o .exe final está localizado (ou pasta do script)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent



def find_app_icon() -> Path | None:
    """Localiza o ICO do app; se necessário, reconstrói a partir do asset Base64."""
    candidates = [
        runtime_base_dir() / "assets" / "bigownloader.ico",
        executable_folder() / "assets" / "bigownloader.ico",
        runtime_base_dir() / "bigownloader.ico",
        executable_folder() / "bigownloader.ico",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate

    encoded_candidates = [
        runtime_base_dir() / "assets" / "bigownloader.ico.b64",
        executable_folder() / "assets" / "bigownloader.ico.b64",
    ]
    for encoded_path in encoded_candidates:
        if not encoded_path.is_file():
            continue
        try:
            icon_bytes = base64.b64decode(encoded_path.read_text(encoding="ascii").strip(), validate=True)
            icon_dir = Path(tempfile.gettempdir()) / "Bigownloader_assets"
            icon_dir.mkdir(parents=True, exist_ok=True)
            icon_path = icon_dir / "bigownloader.ico"
            if not icon_path.is_file() or icon_path.stat().st_size != len(icon_bytes):
                icon_path.write_bytes(icon_bytes)
            return icon_path
        except (OSError, ValueError):
            continue
    return None


def powershell_literal(value: str) -> str:
    """Escapa valores para literais de string do PowerShell."""
    return "'" + value.replace("'", "''") + "'"

def find_bundled_executable(filename: str) -> Path | None:
    """Procura primeiro nos binários incorporados e depois ao lado do aplicativo."""
    candidates = [
        runtime_base_dir() / "bin" / filename,
        runtime_base_dir() / filename,
        executable_folder() / "bin" / filename,
        executable_folder() / filename,
    ]
    checked: set[str] = set()
    for candidate in candidates:
        normalized = os.path.normcase(str(candidate))
        if normalized in checked:
            continue
        checked.add(normalized)
        if candidate.is_file():
            return candidate
    return None


def user_settings_path() -> Path:
    """Caminho das preferências do usuário, fora da pasta de instalação."""
    config_root = Path(os.getenv("APPDATA") or (Path.home() / ".config"))
    return config_root / APP_NAME / "settings.json"


def default_download_folder() -> Path:
    downloads = Path.home() / "Downloads"
    try:
        downloads.mkdir(parents=True, exist_ok=True)
        return downloads
    except OSError:
        return Path.home()


def is_valid_http_url(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        return parsed.scheme.lower() in {"http", "https"} and bool(parsed.netloc)
    except ValueError:
        return False


def extract_urls(text: str) -> list[str]:
    """Extrai URLs HTTP(S); aceita uma URL por linha ou várias por linha."""
    found: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        candidates = re.findall(r"https?://[^\s<>\"']+", stripped, flags=re.IGNORECASE)
        if not candidates and is_valid_http_url(stripped):
            candidates = [stripped]
        for candidate in candidates:
            url = candidate.strip().rstrip(".,;)]}>")
            if is_valid_http_url(url):
                found.append(url)
    return found


def shorten(value: str, max_length: int = 150) -> str:
    if len(value) <= max_length:
        return value
    return value[: max_length - 3] + "..."


def version_tuple(value: str) -> tuple[int, ...]:
    numbers = [int(number) for number in re.findall(r"\d+", value)]
    while len(numbers) > 1 and numbers[-1] == 0:
        numbers.pop()
    return tuple(numbers) if numbers else (0,)


def fetch_latest_release_payload(timeout: int = 20) -> dict[str, Any]:
    """Consulta a Release estável mais recente no GitHub, sem cache local."""
    request = Request(
        GITHUB_LATEST_RELEASE_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "Bigownloader-Updater/1.0",
            "X-GitHub-Api-Version": "2022-11-28",
            "Cache-Control": "no-cache",
        },
        method="GET",
    )
    with urlopen(request, timeout=timeout) as response:
        status = getattr(response, "status", 200)
        if status != 200:
            raise RuntimeError(f"GitHub retornou HTTP {status}.")
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("O GitHub retornou uma resposta inválida.")
    if payload.get("draft") or payload.get("prerelease"):
        raise ValueError("A publicação mais recente não é uma Release estável.")
    if not str(payload.get("tag_name") or "").strip():
        raise ValueError("A Release do GitHub não possui uma tag de versão.")
    return payload


def fetch_release_history_payload(timeout: int = 25, limit: int = 12) -> list[dict[str, Any]]:
    """Busca o histórico público de Releases estáveis, da mais recente para a mais antiga."""
    request = Request(
        GITHUB_RELEASES_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "Bigownloader-Updater/1.0",
            "X-GitHub-Api-Version": "2022-11-28",
            "Cache-Control": "no-cache",
        },
        method="GET",
    )
    with urlopen(request, timeout=timeout) as response:
        status = getattr(response, "status", 200)
        if status != 200:
            raise RuntimeError(f"GitHub retornou HTTP {status} ao consultar o histórico.")
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, list):
        raise ValueError("O GitHub retornou um histórico de versões inválido.")
    stable = [
        release for release in payload
        if isinstance(release, dict)
        and not release.get("draft")
        and not release.get("prerelease")
        and str(release.get("tag_name") or "").strip()
    ]
    stable.sort(
        key=lambda release: str(
            release.get("published_at") or release.get("created_at") or ""
        ),
        reverse=True,
    )
    return stable[:max(1, limit)]


def find_release_executable_asset(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Localiza o executável da Release sem depender da ordem dos anexos."""
    assets = payload.get("assets")
    if not isinstance(assets, list):
        return None
    return next(
        (
            asset for asset in assets
            if isinstance(asset, dict)
            and str(asset.get("name", "")).casefold() == "bigownloader.exe"
        ),
        None,
    )


def build_ytdlp_command(
    ytdlp_path: Path,
    ffmpeg_path: Path,
    output_dir: str,
    url: str,
    output_format: str,
) -> list[str]:
    """Monta um comando independente das configurações externas do yt-dlp."""
    command = [
        str(ytdlp_path),
        "--ignore-config",
        "--no-write-thumbnail",
        "--no-write-info-json",
        "--no-write-description",
        "--no-write-playlist-metafiles",
        "--no-embed-thumbnail",
        "--no-embed-metadata",
        "--no-embed-subs",
        "--no-embed-chapters",
        "--no-keep-video",
        "--newline",
        "--progress",
        "--progress-delta", "1",
        "--progress-template",
        "download:%(progress._percent_str)s | %(progress._speed_str)s | ETA %(progress._eta_str)s",
        "--no-playlist",
        "--windows-filenames",
        "--ffmpeg-location", str(ffmpeg_path.parent),
        "-P", output_dir,
        "-o", "%(title)s.%(ext)s",
        "--print", "after_move:BIGOWNLOADER_FILE:%(filepath)s",
    ]
    if output_format.upper() == "MP3":
        # Seleciona só a faixa de áudio do vídeo solicitado e converte para MP3.
        command.extend([
            "-f", "ba/b",
            "-x", "--audio-format", "mp3", "--audio-quality", "0",
        ])
    else:
        command.extend([
            "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
            "--merge-output-format", "mp4",
            "--remux-video", "mp4",
        ])
    command.append(url)
    return command


def expected_output_extension(output_format: str) -> str:
    return ".mp3" if output_format.upper() == "MP3" else ".mp4"


def quote_powershell(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


class BigownloaderApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.appearance_mode = self._load_appearance_mode()
        ctk.set_appearance_mode(self.appearance_mode)
        self.title(APP_NAME)
        self.geometry("1280x860")
        self.minsize(1040, 720)
        self.configure(fg_color=COLORS["window"])

        self.download_dir = default_download_folder()
        self.ytdlp_path = find_bundled_executable("yt-dlp.exe")
        self.ffmpeg_path = find_bundled_executable("ffmpeg.exe")
        self.ffprobe_path = find_bundled_executable("ffprobe.exe")
        self.icon_path = find_app_icon()
        self.app_logo_image = None

        if self.icon_path:
            try:
                self.iconbitmap(default=str(self.icon_path))
            except Exception:
                pass

        self.download_queue: queue.Queue[dict[str, Any] | None] = queue.Queue()
        self.ui_events: queue.Queue[dict[str, Any]] = queue.Queue()
        self.jobs: dict[str, dict[str, Any]] = {}
        self.job_widgets: dict[str, dict[str, Any]] = {}
        self.queued_url_keys: set[str] = set()
        self.selected_job_ids: set[str] = set()

        self._closing = False
        self._smoke_test_result_path = os.environ.get("BIGOWNLOADER_SMOKE_TEST_RESULT", "").strip()
        self._active_process: subprocess.Popen[str] | None = None
        self._active_job_id: str | None = None
        self._process_lock = threading.Lock()
        self._update_check_running = False
        self._update_download_running = False
        self.latest_release: dict[str, Any] | None = None
        self.latest_asset: dict[str, Any] | None = None
        self.release_history: list[dict[str, Any]] = []
        self.expanded_release_tag: str | None = None
        self.release_history_widgets: dict[str, dict[str, Any]] = {}

        self._build_interface()
        self.worker_thread = threading.Thread(
            target=self._download_worker,
            name="BigownloaderDownloadWorker",
            daemon=True,
        )
        self.worker_thread.start()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(100, self._process_ui_events)
        if self._smoke_test_result_path:
            self.after(1800, self._run_ui_smoke_test)
        else:
            self.after(700, self._ensure_desktop_shortcut)
            self.after(1200, self.check_for_updates)
        self._refresh_summary()

    def _load_appearance_mode(self) -> str:
        """Restaura o tema escolhido anteriormente; usa escuro como padrão."""
        try:
            settings = json.loads(user_settings_path().read_text(encoding="utf-8"))
            if isinstance(settings, dict) and settings.get("appearance_mode") == "light":
                return "light"
        except (OSError, ValueError, TypeError):
            pass
        return "dark"

    def _save_appearance_mode(self) -> None:
        """Salva a preferência de tema para as próximas inicializações."""
        try:
            path = user_settings_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps({"appearance_mode": self.appearance_mode}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            # A troca de tema continua funcionando mesmo se não for possível salvar.
            pass

    def _change_appearance_mode(self, selected: str) -> None:
        self.appearance_mode = "light" if "Claro" in selected else "dark"
        ctk.set_appearance_mode(self.appearance_mode)
        self._save_appearance_mode()
        if hasattr(self, "footer_status"):
            self.footer_status.configure(
                text="●  Pronto para baixar!",
                text_color=COLORS["success"],
            )

    def _run_ui_smoke_test(self) -> None:
        """Confere a criação da janela, abas, logo e troca de temas no CI Windows."""
        result: dict[str, Any] = {"success": False, "version": APP_VERSION}
        try:
            self.update_idletasks()
            checks = {
                "window_created": bool(self.winfo_exists()),
                "downloads_page_created": bool(self.downloads_tab.winfo_exists()),
                "updates_page_created": bool(self.updates_tab.winfo_exists()),
                "settings_page_created": bool(self.settings_page.winfo_exists()),
                "about_page_created": bool(self.about_tab.winfo_exists()),
                "sidebar_created": bool(self.nav_buttons["home"].winfo_exists()),
                "home_download_button_created": bool(self.add_button.winfo_exists()),
                "queue_card_created": bool(self.scroll_frame.winfo_exists()),
                "logo_loaded": self.app_logo_image is not None,
                "icon_file_found": self.icon_path is not None and self.icon_path.is_file(),
                "theme_selector_created": self.theme_selector.winfo_exists() == 1,
            }

            self.theme_selector.set("☀  Claro")
            self._change_appearance_mode("Claro")
            self.update_idletasks()
            checks["light_theme_applies"] = self.appearance_mode == "light"

            self.theme_selector.set("☾  Escuro")
            self._change_appearance_mode("Escuro")
            self.update_idletasks()
            checks["dark_theme_applies"] = self.appearance_mode == "dark"

            # Exercita a navegação de todas as páginas como no uso normal.
            for page_name in ("updates", "settings", "about", "home"):
                self._show_page(page_name)
                self.update_idletasks()
            checks["sidebar_navigation_works"] = self.selected_page == "home"
            checks["bulk_controls_created"] = all(
                widget.winfo_exists()
                for widget in (self.bulk_pause_button, self.bulk_resume_button, self.bulk_delete_button)
            )

            # Testa o comando de vídeo e áudio sem iniciar um download externo.
            video_command = build_ytdlp_command(
                Path("yt-dlp.exe"), Path("bin/ffmpeg.exe"), "output",
                "https://example.invalid/video", "MP4",
            )
            audio_command = build_ytdlp_command(
                Path("yt-dlp.exe"), Path("bin/ffmpeg.exe"), "output",
                "https://example.invalid/audio", "MP3",
            )
            checks["yt_dlp_ignores_external_config"] = "--ignore-config" in video_command
            checks["single_video_only_even_for_playlist_url"] = (
                "--no-playlist" in video_command
                and "--yes-playlist" not in video_command
            )
            checks["video_download_disables_thumbnail"] = (
                "--no-write-thumbnail" in video_command
                and "--no-embed-thumbnail" in video_command
            )
            checks["mp3_download_disables_playlist_and_covers"] = (
                "--no-playlist" in audio_command
                and "--no-write-thumbnail" in audio_command
                and "--no-embed-thumbnail" in audio_command
                and "-f" in audio_command
                and audio_command[audio_command.index("-f") + 1] == "ba/b"
            )
            checks["no_extra_metadata_sidecars"] = all(
                option in audio_command for option in (
                    "--no-write-info-json",
                    "--no-write-description",
                    "--no-write-playlist-metafiles",
                )
            )
            checks["video_download_remuxes_mp4"] = (
                "--remux-video" in video_command
                and video_command[video_command.index("--remux-video") + 1] == "mp4"
            )
            checks["audio_download_uses_mp3_extraction"] = (
                "-x" in audio_command and "--audio-format" in audio_command
            )
            checks["expected_extensions_are_correct"] = (
                expected_output_extension("MP4") == ".mp4"
                and expected_output_extension("MP3") == ".mp3"
            )

            # Consulta a API real pelo mesmo código usado pela aba Atualizações.
            self._update_check_worker()
            try:
                update_event = self.ui_events.get_nowait()
            except queue.Empty as exc:
                raise RuntimeError("A verificação do GitHub não retornou um resultado.") from exc
            checks["update_feed_reachable"] = update_event.get("type") == "update_result"
            if update_event.get("type") != "update_result":
                raise RuntimeError(str(update_event.get("message") or "Falha na consulta do GitHub."))
            release_asset = update_event.get("asset")
            checks["update_executable_found"] = bool(release_asset)
            checks["update_sha256_available"] = bool(
                release_asset and str(release_asset.get("digest", "")).lower().startswith("sha256:")
            )
            if not checks["update_executable_found"] or not checks["update_sha256_available"]:
                raise RuntimeError("A Release não contém Bigownloader.exe com SHA-256.")
            self._apply_update_result(update_event)
            checks["update_status_rendered"] = bool(self.latest_version_label.cget("text"))
            history = update_event.get("release_history") or []
            checks["update_history_loaded"] = len(history) > 0
            first_tag = str(history[0].get("tag_name") or "") if history else ""
            checks["latest_release_expanded_by_default"] = (
                bool(first_tag)
                and self.expanded_release_tag == first_tag
                and self.release_history_widgets.get(first_tag, {}).get("body") is not None
            )
            if len(history) > 1:
                older_tag = str(history[1].get("tag_name") or "")
                self._toggle_release_notes(older_tag)
                self.update_idletasks()
                checks["older_release_expands_on_click"] = (
                    self.expanded_release_tag == older_tag
                    and self.release_history_widgets.get(older_tag, {}).get("body") is not None
                    and self.release_history_widgets.get(first_tag, {}).get("body") is None
                )
                # Clicar na versão mais recente recolhe a anterior e reabre a primeira.
                self._toggle_release_notes(first_tag)
                self.update_idletasks()
                checks["latest_release_reopens"] = (
                    self.expanded_release_tag == first_tag
                    and self.release_history_widgets.get(first_tag, {}).get("body") is not None
                    and self.release_history_widgets.get(older_tag, {}).get("body") is None
                )
                self._toggle_release_notes(first_tag)
                checks["latest_release_can_collapse"] = (
                    self.expanded_release_tag is None
                    and self.release_history_widgets.get(first_tag, {}).get("body") is None
                )

            result["checks"] = checks
            failed = [name for name, passed in checks.items() if not passed]
            if failed:
                raise RuntimeError("Falha nas verificações da interface: " + ", ".join(failed))
            result["success"] = True
        except Exception as exc:
            result["error"] = f"{type(exc).__name__}: {exc}"

        try:
            Path(self._smoke_test_result_path).write_text(
                json.dumps(result, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

        self.after(300, self.destroy)

    # ------------------------------------------------------------------
    # Interface
    # ------------------------------------------------------------------
    def _build_interface(self) -> None:
        """Layout principal seguindo a referência Minimalista."""
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(
            self, fg_color=COLORS["surface"], corner_radius=0,
            border_width=1, border_color=COLORS["border"],
        )
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(1, weight=1)

        if self.icon_path:
            try:
                logo = Image.open(self.icon_path).convert("RGBA")
                light_logo = Image.new("RGBA", logo.size, "#2878E5")
                light_logo.putalpha(logo.getchannel("A"))
                self.app_logo_image = ctk.CTkImage(
                    light_image=light_logo, dark_image=logo, size=(48, 48)
                )
                ctk.CTkLabel(header, text="", image=self.app_logo_image).grid(
                    row=0, column=0, padx=(24, 12), pady=10
                )
            except Exception:
                self.app_logo_image = None

        ctk.CTkLabel(
            header, text=APP_NAME,
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=1, sticky="w")

        self.theme_selector = ctk.CTkSegmentedButton(
            header, values=["☀  Claro", "☾  Escuro"],
            width=228, height=38, corner_radius=19,
            selected_color=COLORS["accent_bg"],
            selected_hover_color=COLORS["button_secondary_hover"],
            unselected_color=COLORS["surface_alt"],
            unselected_hover_color=COLORS["button_secondary_hover"],
            text_color=COLORS["text"],
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._change_appearance_mode,
        )
        self.theme_selector.grid(row=0, column=2, padx=24, pady=10, sticky="e")
        self.theme_selector.set("☀  Claro" if self.appearance_mode == "light" else "☾  Escuro")

        body = ctk.CTkFrame(self, fg_color=COLORS["window"], corner_radius=0)
        body.grid(row=1, column=0, sticky="nsew")
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        sidebar = ctk.CTkFrame(
            body, width=238, fg_color=COLORS["surface"],
            corner_radius=0, border_width=1, border_color=COLORS["border"],
        )
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(6, weight=1)

        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        nav_items = [
            ("home", "⌂", "Início"),
            ("downloads", "↓", "Downloads"),
            ("updates", "⟳", "Atualizações"),
            ("settings", "⚙", "Configurações"),
            ("about", "ⓘ", "Sobre"),
        ]
        for index, (key, glyph, label) in enumerate(nav_items):
            button = ctk.CTkButton(
                sidebar, text=f"{glyph}    {label}",
                height=48, corner_radius=12, anchor="w",
                fg_color="transparent", hover_color=COLORS["surface_alt"],
                text_color=COLORS["text"],
                font=ctk.CTkFont(size=14, weight="bold" if key == "home" else "normal"),
                command=lambda page=key: self._show_page(page),
            )
            button.grid(row=index, column=0, sticky="ew", padx=14, pady=(18 if index == 0 else 4, 4))
            self.nav_buttons[key] = button

        sidebar_brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        sidebar_brand.grid(row=7, column=0, sticky="ew", padx=18, pady=20)
        ctk.CTkLabel(
            sidebar_brand, text="♡  Bigownloader",
            font=ctk.CTkFont(size=13, weight="bold"), text_color=COLORS["text"],
        ).pack(anchor="w")
        ctk.CTkLabel(
            sidebar_brand, text="Gratuito para você!",
            font=ctk.CTkFont(size=11), text_color=COLORS["muted"],
        ).pack(anchor="w", padx=(24, 0), pady=(3, 0))

        self.page_host = ctk.CTkFrame(body, fg_color=COLORS["window"], corner_radius=0)
        self.page_host.grid(row=0, column=1, sticky="nsew", padx=22, pady=16)
        self.page_host.grid_columnconfigure(0, weight=1)
        self.page_host.grid_rowconfigure(0, weight=1)

        self.downloads_tab = ctk.CTkScrollableFrame(
            self.page_host, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=COLORS["scrollbar"],
            scrollbar_button_hover_color=COLORS["scrollbar_hover"],
        )
        self.updates_tab = ctk.CTkScrollableFrame(
            self.page_host, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=COLORS["scrollbar"],
            scrollbar_button_hover_color=COLORS["scrollbar_hover"],
        )
        self.settings_page = ctk.CTkFrame(self.page_host, fg_color="transparent", corner_radius=0)
        self.about_tab = ctk.CTkScrollableFrame(
            self.page_host, fg_color="transparent", corner_radius=0,
            scrollbar_button_color=COLORS["scrollbar"],
            scrollbar_button_hover_color=COLORS["scrollbar_hover"],
        )
        self.pages = {
            "home": self.downloads_tab,
            "updates": self.updates_tab,
            "settings": self.settings_page,
            "about": self.about_tab,
        }

        self._build_downloads_tab()
        self._build_updates_tab()
        self._build_settings_page()
        self._build_about_tab()

        footer = ctk.CTkFrame(
            self, fg_color=COLORS["surface"], corner_radius=0,
            border_width=1, border_color=COLORS["border"],
        )
        footer.grid(row=2, column=0, sticky="ew")
        footer.grid_columnconfigure(0, weight=1)
        self.footer_status = ctk.CTkLabel(
            footer, text="●  Pronto para baixar!",
            text_color=COLORS["success"], font=ctk.CTkFont(size=12),
        )
        self.footer_status.grid(row=0, column=0, sticky="w", padx=24, pady=12)
        ctk.CTkLabel(
            footer, text=f"v{APP_VERSION}",
            font=ctk.CTkFont(size=11), text_color=COLORS["muted"],
        ).grid(row=0, column=1, sticky="e", padx=(12, 18))
        self.queue_counter = ctk.CTkLabel(
            footer, text="0 itens na fila", font=ctk.CTkFont(size=11, weight="bold"),
            text_color=COLORS["accent_text"], fg_color=COLORS["accent_bg"],
            corner_radius=14, padx=12, pady=6,
        )
        self.queue_counter.grid(row=0, column=2, padx=(0, 22), pady=7)
        self._show_page("home")

    def _show_page(self, page: str, focus_downloads: bool = False) -> None:
        """Alterna a página ativa da navegação lateral."""
        if page == "downloads":
            page = "home"
            focus_downloads = True
        if page not in self.pages:
            return
        self.selected_page = page
        for key, frame in self.pages.items():
            if key == page:
                frame.grid(row=0, column=0, sticky="nsew")
            else:
                frame.grid_forget()
        active_key = "downloads" if focus_downloads else page
        for key, button in self.nav_buttons.items():
            active = key == active_key
            button.configure(
                fg_color=COLORS["primary"] if active else "transparent",
                hover_color=COLORS["primary_hover"] if active else COLORS["surface_alt"],
                text_color="#FFFFFF" if active else COLORS["text"],
            )
        if focus_downloads:
            self.after(150, self._scroll_to_download_queue)

    def _scroll_to_download_queue(self) -> None:
        try:
            self.downloads_tab._parent_canvas.yview_moveto(1.0)
        except Exception:
            pass

    def _build_downloads_tab(self) -> None:
        page = self.downloads_tab
        page.grid_columnconfigure(0, weight=1)

        hero = ctk.CTkFrame(page, fg_color="transparent")
        hero.grid(row=0, column=0, sticky="ew", padx=18, pady=(4, 18))
        hero.grid_columnconfigure(1, weight=1)
        if self.icon_path:
            try:
                hero_source = Image.open(self.icon_path).convert("RGBA")
                hero_light = Image.new("RGBA", hero_source.size, "#2878E5")
                hero_light.putalpha(hero_source.getchannel("A"))
                self.hero_logo_image = ctk.CTkImage(
                    light_image=hero_light, dark_image=hero_source, size=(118, 118)
                )
                ctk.CTkLabel(hero, text="", image=self.hero_logo_image).grid(
                    row=0, column=0, rowspan=2, padx=(0, 24)
                )
            except Exception:
                self.hero_logo_image = None
        ctk.CTkLabel(
            hero, text=APP_NAME,
            font=ctk.CTkFont(family="Segoe UI", size=36, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=1, sticky="sw")
        ctk.CTkLabel(
            hero, text="Baixe seus vídeos favoritos de forma fácil e rápida!",
            font=ctk.CTkFont(size=18), text_color=COLORS["muted"],
        ).grid(row=1, column=1, sticky="nw", pady=(4, 0))

        separator = ctk.CTkFrame(page, height=1, fg_color=COLORS["border"])
        separator.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 18))

        url_card = ctk.CTkFrame(page, fg_color="transparent", corner_radius=14)
        url_card.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 15))
        url_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            url_card, text="🔗  Cole o link do vídeo aqui...",
            font=ctk.CTkFont(size=16, weight="bold"), text_color=COLORS["text"],
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        self.url_textbox = ctk.CTkTextbox(
            url_card, height=64, corner_radius=12, border_width=1,
            border_color=COLORS["input_border"], fg_color=COLORS["field"],
            text_color=COLORS["text"], font=ctk.CTkFont(size=14), wrap="word",
        )
        self.url_textbox.grid(row=1, column=0, sticky="ew", padx=(0, 12))
        self.url_textbox.insert(
            "1.0", "Cole uma URL por linha. Também é possível importar uma lista .txt."
        )
        self.url_textbox.bind("<FocusIn>", self._clear_url_placeholder)
        self.url_textbox.bind("<KeyRelease>", self._update_url_count)
        ctk.CTkButton(
            url_card, text="Colar", width=84, height=58, corner_radius=12,
            fg_color=COLORS["surface"], hover_color=COLORS["surface_alt"],
            border_width=1, border_color=COLORS["border"],
            text_color=COLORS["text"], font=ctk.CTkFont(size=13, weight="bold"),
            command=self.paste_clipboard_url,
        ).grid(row=1, column=1, sticky="e")

        utility_row = ctk.CTkFrame(url_card, fg_color="transparent")
        utility_row.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        utility_row.grid_columnconfigure(2, weight=1)
        self.import_button = ctk.CTkButton(
            utility_row, text="Importar .TXT", width=120, height=30,
            corner_radius=8, fg_color=COLORS["button_secondary"],
            hover_color=COLORS["button_secondary_hover"], command=self.import_txt_list,
        )
        self.import_button.grid(row=0, column=0, padx=(0, 8))
        self.clear_list_button = ctk.CTkButton(
            utility_row, text="Limpar campo", width=112, height=30,
            corner_radius=8, fg_color=COLORS["button_secondary"],
            hover_color=COLORS["button_secondary_hover"], command=self.clear_url_list,
        )
        self.clear_list_button.grid(row=0, column=1, padx=(0, 12))
        self.url_count_label = ctk.CTkLabel(
            utility_row, text="0 links identificados",
            font=ctk.CTkFont(size=11), text_color=COLORS["muted"],
        )
        self.url_count_label.grid(row=0, column=2, sticky="w")

        options = ctk.CTkFrame(page, fg_color="transparent")
        options.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 14))
        options.grid_columnconfigure(1, weight=1)
        format_card = ctk.CTkFrame(
            options, fg_color=COLORS["surface"], corner_radius=12,
            border_width=1, border_color=COLORS["border"],
        )
        format_card.grid(row=0, column=0, sticky="nsw", padx=(0, 14))
        ctk.CTkLabel(
            format_card, text="FORMATO",
            font=ctk.CTkFont(size=10, weight="bold"), text_color=COLORS["muted"],
        ).pack(anchor="w", padx=15, pady=(11, 4))
        self.format_selector = ctk.CTkOptionMenu(
            format_card, values=["Vídeo (MP4)", "Áudio (MP3)"],
            height=38, width=208, corner_radius=9,
            fg_color=COLORS["surface"], button_color=COLORS["surface_alt"],
            button_hover_color=COLORS["button_secondary_hover"],
            dropdown_fg_color=COLORS["surface"],
            dropdown_hover_color=COLORS["surface_alt"],
            text_color=COLORS["text"], font=ctk.CTkFont(size=13),
        )
        self.format_selector.set("Vídeo (MP4)")
        self.format_selector.pack(fill="x", padx=12, pady=(0, 11))

        folder_card = ctk.CTkFrame(
            options, fg_color=COLORS["surface"], corner_radius=12,
            border_width=1, border_color=COLORS["border"],
        )
        folder_card.grid(row=0, column=1, sticky="nsew")
        folder_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            folder_card, text="PASTA DE DESTINO",
            font=ctk.CTkFont(size=10, weight="bold"), text_color=COLORS["muted"],
        ).grid(row=0, column=0, sticky="w", padx=15, pady=(11, 4))
        folder_row = ctk.CTkFrame(folder_card, fg_color="transparent")
        folder_row.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 11))
        folder_row.grid_columnconfigure(0, weight=1)
        self.folder_label = ctk.CTkLabel(
            folder_row, text=str(self.download_dir), anchor="w",
            font=ctk.CTkFont(size=12), text_color=COLORS["text"],
        )
        self.folder_label.grid(row=0, column=0, sticky="ew", padx=(4, 10))
        self.folder_button = ctk.CTkButton(
            folder_row, text="Escolher pasta", width=132, height=36,
            corner_radius=9, fg_color=COLORS["button_secondary"],
            hover_color=COLORS["button_secondary_hover"], command=self.choose_folder,
        )
        self.folder_button.grid(row=0, column=1, sticky="e")

        self.add_button = ctk.CTkButton(
            page, text="⬇   Baixar", height=62, corner_radius=15,
            font=ctk.CTkFont(size=20, weight="bold"),
            fg_color=COLORS["primary"], hover_color=COLORS["primary_hover"],
            command=self.add_to_queue,
        )
        self.add_button.grid(row=4, column=0, sticky="ew", padx=18, pady=(0, 18))

        list_card = ctk.CTkFrame(
            page, fg_color=COLORS["surface"], corner_radius=16,
            border_width=1, border_color=COLORS["border"],
        )
        list_card.grid(row=5, column=0, sticky="ew", padx=18, pady=(0, 18))
        list_card.grid_columnconfigure(0, weight=1)
        list_header = ctk.CTkFrame(list_card, fg_color="transparent")
        list_header.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 8))
        list_header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            list_header, text="◷  Fila de Downloads",
            font=ctk.CTkFont(size=15, weight="bold"), text_color=COLORS["text"],
        ).grid(row=0, column=0, sticky="w")
        self.list_hint = ctk.CTkLabel(
            list_header,
            text="Aguardando: 0   •   Baixando: 0   •   Concluídos: 0   •   Erros: 0",
            font=ctk.CTkFont(size=10), text_color=COLORS["muted"],
        )
        self.list_hint.grid(row=0, column=1, sticky="e", padx=(8, 8))
        bulk_actions = ctk.CTkFrame(list_header, fg_color="transparent")
        bulk_actions.grid(row=0, column=2, sticky="e")
        self.selection_label = ctk.CTkLabel(
            bulk_actions, text="0 selecionados", font=ctk.CTkFont(size=10),
            text_color=COLORS["muted"],
        )
        self.selection_label.pack(side="left", padx=(0, 5))
        self.bulk_pause_button = ctk.CTkButton(
            bulk_actions, text="Pausar", width=62, height=27,
            fg_color=COLORS["button_secondary"], hover_color=COLORS["button_secondary_hover"],
            command=lambda: self._bulk_job_action("pause"),
        )
        self.bulk_pause_button.pack(side="left", padx=2)
        self.bulk_resume_button = ctk.CTkButton(
            bulk_actions, text="Continuar", width=74, height=27,
            fg_color=COLORS["button_secondary"], hover_color=COLORS["button_secondary_hover"],
            command=lambda: self._bulk_job_action("resume"),
        )
        self.bulk_resume_button.pack(side="left", padx=2)
        self.bulk_delete_button = ctk.CTkButton(
            bulk_actions, text="Apagar", width=64, height=27,
            fg_color=COLORS["cancel"], hover_color=COLORS["cancel_hover"],
            command=lambda: self._bulk_job_action("delete"),
        )
        self.bulk_delete_button.pack(side="left", padx=2)

        self.scroll_frame = ctk.CTkScrollableFrame(
            list_card, fg_color=COLORS["card_inset"], corner_radius=11,
            scrollbar_button_color=COLORS["scrollbar"],
            scrollbar_button_hover_color=COLORS["scrollbar_hover"], height=180,
        )
        self.scroll_frame.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 12))
        self.scroll_frame.grid_columnconfigure(0, weight=1)
        self.empty_label = ctk.CTkLabel(
            self.scroll_frame,
            text="Sua lista está vazia. Cole um link ou importe uma lista .txt.",
            font=ctk.CTkFont(size=13), text_color=COLORS["muted"],
        )
        self.empty_label.grid(row=0, column=0, padx=20, pady=36)

    def paste_clipboard_url(self) -> None:
        try:
            clipboard_text = self.clipboard_get().strip()
        except Exception:
            messagebox.showinfo(APP_NAME, "A área de transferência está vazia ou sem texto.", parent=self)
            return
        if not clipboard_text:
            return
        placeholder = "Cole uma URL por linha. Também é possível importar uma lista .txt."
        if self.url_textbox.get("1.0", "end").strip() == placeholder:
            self.url_textbox.delete("1.0", "end")
        existing = self.url_textbox.get("1.0", "end").strip()
        if existing:
            self.url_textbox.insert("end", "\n" + clipboard_text)
        else:
            self.url_textbox.insert("1.0", clipboard_text)
        self._update_url_count()

    def _build_updates_tab(self) -> None:
        tab = self.updates_tab
        tab.grid_columnconfigure(0, weight=1)

        intro = ctk.CTkFrame(
            tab, fg_color=COLORS["surface"], corner_radius=16,
            border_width=1, border_color=COLORS["border"],
        )
        intro.grid(row=0, column=0, sticky="ew", padx=8, pady=(10, 12))
        intro.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            intro, text="ATUALIZAÇÕES DO BIGOWNLOADER",
            font=ctk.CTkFont(size=14, weight="bold"), text_color=COLORS["text"],
        ).grid(row=0, column=0, sticky="w", padx=18, pady=(17, 5))
        ctk.CTkLabel(
            intro,
            text="Confira a versão instalada, procure novas versões e consulte o histórico de alterações.",
            font=ctk.CTkFont(size=12), text_color=COLORS["muted"],
        ).grid(row=1, column=0, sticky="w", padx=18, pady=(0, 14))

        version_card = ctk.CTkFrame(
            tab, fg_color=COLORS["surface"], corner_radius=16,
            border_width=1, border_color=COLORS["border"],
        )
        version_card.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 12))
        version_card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            version_card, text="VERSÃO INSTALADA",
            font=ctk.CTkFont(size=10, weight="bold"), text_color=COLORS["muted"],
        ).grid(row=0, column=0, sticky="w", padx=18, pady=(15, 3))
        ctk.CTkLabel(
            version_card, text=f"v{APP_VERSION}",
            font=ctk.CTkFont(size=20, weight="bold"), text_color=COLORS["text"],
        ).grid(row=1, column=0, sticky="w", padx=18, pady=(0, 15))
        self.latest_version_label = ctk.CTkLabel(
            version_card, text="Versão disponível: ainda não verificada",
            font=ctk.CTkFont(size=12, weight="bold"), text_color=COLORS["accent_text"],
        )
        self.latest_version_label.grid(row=0, column=1, sticky="w", padx=18, pady=(15, 3))
        self.update_status_label = ctk.CTkLabel(
            version_card,
            text="Verifique se existe uma nova versão publicada no GitHub.",
            font=ctk.CTkFont(size=11), text_color=COLORS["muted"],
            justify="left", wraplength=620,
        )
        self.update_status_label.grid(row=1, column=1, sticky="w", padx=18, pady=(0, 15))

        notes_card = ctk.CTkFrame(
            tab, fg_color=COLORS["surface"], corner_radius=16,
            border_width=1, border_color=COLORS["border"],
        )
        notes_card.grid(row=2, column=0, sticky="ew", padx=8, pady=(0, 12))
        notes_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            notes_card, text="HISTÓRICO DE VERSÕES",
            font=ctk.CTkFont(size=12, weight="bold"), text_color=COLORS["muted"],
        ).grid(row=0, column=0, sticky="w", padx=18, pady=(15, 8))
        self.release_history_frame = ctk.CTkScrollableFrame(
            notes_card, fg_color=COLORS["card_inset"], corner_radius=10,
            scrollbar_button_color=COLORS["scrollbar"],
            scrollbar_button_hover_color=COLORS["scrollbar_hover"],
            height=300,
        )
        self.release_history_frame.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 14))
        self.release_history_frame.grid_columnconfigure(0, weight=1)
        self.release_history_placeholder = ctk.CTkLabel(
            self.release_history_frame,
            text="O histórico de versões será carregado ao verificar atualizações.",
            font=ctk.CTkFont(size=12), text_color=COLORS["muted"],
        )
        self.release_history_placeholder.grid(row=0, column=0, padx=16, pady=24)

        update_actions = ctk.CTkFrame(tab, fg_color="transparent")
        update_actions.grid(row=3, column=0, sticky="ew", padx=8, pady=(0, 5))
        update_actions.grid_columnconfigure(0, weight=1)
        self.check_update_button = ctk.CTkButton(
            update_actions, text="Verificar atualizações", width=190, height=40,
            corner_radius=10, fg_color=COLORS["button_secondary"],
            hover_color=COLORS["button_secondary_hover"],
            command=self.check_for_updates,
        )
        self.check_update_button.grid(row=0, column=0, sticky="w")
        self.install_update_button = ctk.CTkButton(
            update_actions, text="Aguardando verificação",
            width=240, height=40, corner_radius=10,
            fg_color=COLORS["primary"], hover_color=COLORS["primary_hover"],
            state="disabled", command=self.download_and_install_update,
        )
        self.install_update_button.grid(row=0, column=1, sticky="e")
        self.github_release_link = ctk.CTkButton(
            update_actions, text="Abrir GitHub Releases", width=170, height=40,
            corner_radius=10, fg_color="transparent", border_width=1,
            border_color=COLORS["button_secondary_hover"], hover_color=COLORS["outline_hover"],
            command=lambda: webbrowser.open(GITHUB_RELEASES_PAGE),
        )
        self.github_release_link.grid(row=0, column=2, sticky="e", padx=(10, 0))
        ctk.CTkLabel(
            tab, text=APP_CREDIT, font=ctk.CTkFont(size=11), text_color=COLORS["muted"],
        ).grid(row=4, column=0, sticky="w", padx=8, pady=(9, 3))

    def _render_release_history(self) -> None:
        """Mostra só os títulos; expande as notas de uma versão por vez."""
        for child in self.release_history_frame.winfo_children():
            child.destroy()
        self.release_history_widgets.clear()

        if not self.release_history:
            ctk.CTkLabel(
                self.release_history_frame,
                text="Nenhuma versão foi encontrada no histórico do GitHub.",
                font=ctk.CTkFont(size=12), text_color=COLORS["muted"],
            ).grid(row=0, column=0, padx=16, pady=24)
            return

        for index, release in enumerate(self.release_history):
            tag = str(release.get("tag_name") or "versão")
            title = str(release.get("name") or f"Bigownloader {tag}").strip()
            body_text = str(release.get("body") or "Nenhuma alteração foi descrita nesta versão.").strip()
            expanded = tag == self.expanded_release_tag

            card = ctk.CTkFrame(
                self.release_history_frame,
                fg_color=COLORS["surface"], corner_radius=10,
                border_width=1, border_color=COLORS["primary"] if expanded else COLORS["border"],
            )
            card.grid(row=index, column=0, sticky="ew", padx=4, pady=4)
            card.grid_columnconfigure(0, weight=1)
            header = ctk.CTkButton(
                card, text=f"{'⌄' if expanded else '›'}   {title}",
                anchor="w", height=42, corner_radius=8,
                fg_color=COLORS["accent_bg"] if expanded else "transparent",
                hover_color=COLORS["surface_alt"],
                text_color=COLORS["text"],
                font=ctk.CTkFont(size=13, weight="bold"),
                command=lambda selected_tag=tag: self._toggle_release_notes(selected_tag),
            )
            header.grid(row=0, column=0, sticky="ew", padx=5, pady=5)

            body = None
            if expanded:
                body = ctk.CTkLabel(
                    card, text=body_text, anchor="w", justify="left",
                    wraplength=850, font=ctk.CTkFont(size=12),
                    text_color=COLORS["text"],
                )
                body.grid(row=1, column=0, sticky="ew", padx=18, pady=(2, 14))
            self.release_history_widgets[tag] = {
                "card": card, "header": header, "body": body,
            }

    def _toggle_release_notes(self, tag: str) -> None:
        self.expanded_release_tag = None if self.expanded_release_tag == tag else tag
        self._render_release_history()

    def _build_settings_page(self) -> None:
        page = self.settings_page
        page.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            page, text="Configurações",
            font=ctk.CTkFont(size=30, weight="bold"), text_color=COLORS["text"],
        ).grid(row=0, column=0, sticky="w", padx=18, pady=(12, 4))
        ctk.CTkLabel(
            page, text="Personalize o comportamento do Bigownloader.",
            font=ctk.CTkFont(size=14), text_color=COLORS["muted"],
        ).grid(row=1, column=0, sticky="w", padx=18, pady=(0, 18))
        appearance = ctk.CTkFrame(
            page, fg_color=COLORS["surface"], corner_radius=14,
            border_width=1, border_color=COLORS["border"],
        )
        appearance.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 14))
        ctk.CTkLabel(
            appearance, text="Aparência",
            font=ctk.CTkFont(size=16, weight="bold"), text_color=COLORS["text"],
        ).pack(anchor="w", padx=18, pady=(16, 4))
        ctk.CTkLabel(
            appearance, text="Alterne entre os temas Claro e Escuro pelo seletor no topo.",
            font=ctk.CTkFont(size=12), text_color=COLORS["muted"],
        ).pack(anchor="w", padx=18, pady=(0, 16))
        destination = ctk.CTkFrame(
            page, fg_color=COLORS["surface"], corner_radius=14,
            border_width=1, border_color=COLORS["border"],
        )
        destination.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 14))
        destination.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            destination, text="Pasta de destino padrão",
            font=ctk.CTkFont(size=16, weight="bold"), text_color=COLORS["text"],
        ).grid(row=0, column=0, sticky="w", padx=18, pady=(16, 4))
        self.settings_folder_label = ctk.CTkLabel(
            destination, text=str(self.download_dir), font=ctk.CTkFont(size=12),
            text_color=COLORS["muted"], anchor="w",
        )
        self.settings_folder_label.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 14))
        ctk.CTkButton(
            destination, text="Escolher outra pasta", width=180, height=36,
            fg_color=COLORS["button_secondary"], hover_color=COLORS["button_secondary_hover"],
            command=self.choose_folder,
        ).grid(row=0, column=1, rowspan=2, padx=18, pady=14)

    def _build_about_tab(self) -> None:
        tab = self.about_tab
        tab.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            tab, text="Sobre o Bigownloader",
            font=ctk.CTkFont(size=30, weight="bold"), text_color=COLORS["text"],
        ).grid(row=0, column=0, sticky="w", padx=18, pady=(12, 16))
        story = ctk.CTkFrame(
            tab, fg_color=COLORS["surface"], corner_radius=16,
            border_width=1, border_color=COLORS["border"],
        )
        story.grid(row=1, column=0, sticky="ew", padx=18, pady=(0, 14))
        about_text = (
            "Desenvolvi o Bigownloader porque sentia dificuldade em baixar vídeos "
            "sem precisar passar por vários sites cheios de anúncios e clicar em "
            "diferentes páginas. Queria uma forma mais simples, direta e organizada "
            "de fazer isso — e foi assim que este programa nasceu.\n\n"
            "Disponibilizo o Bigownloader gratuitamente, assim como o conhecimento "
            "que recebi e que tornou possível desenvolver este aplicativo também foi "
            "compartilhado comigo. Acredito que compartilhar conhecimento é uma forma "
            "de ajudar outras pessoas a criar e aprender.\n\n"
            "Espero que ele seja útil para você!"
        )
        ctk.CTkLabel(
            story, text=about_text, font=ctk.CTkFont(size=14),
            text_color=COLORS["text"], justify="left", anchor="w", wraplength=820,
        ).pack(fill="x", padx=22, pady=22)
        ctk.CTkLabel(
            tab, text=f"{APP_CREDIT}  •  Versão {APP_VERSION}",
            font=ctk.CTkFont(size=11), text_color=COLORS["muted"],
        ).grid(row=2, column=0, sticky="w", padx=18, pady=(2, 8))


    # ------------------------------------------------------------------
    # Entrada de URLs e downloads em lote
    # ------------------------------------------------------------------
    def _clear_url_placeholder(self, _event: Any = None) -> None:
        placeholder = (
            "Cole uma URL por linha. Também é possível importar uma lista .txt."
        )
        if self.url_textbox.get("1.0", "end").strip() == placeholder:
            self.url_textbox.delete("1.0", "end")

    def _update_url_count(self, _event: Any = None) -> None:
        count = len(extract_urls(self.url_textbox.get("1.0", "end")))
        self.url_count_label.configure(
            text=f"{count} link{'s' if count != 1 else ''} identificado{'s' if count != 1 else ''}"
        )

    def clear_url_list(self) -> None:
        self.url_textbox.delete("1.0", "end")
        self._update_url_count()
        self.url_textbox.focus_set()

    def import_txt_list(self) -> None:
        filename = filedialog.askopenfilename(
            title="Importar lista de links",
            filetypes=[("Arquivos de texto", "*.txt"), ("Todos os arquivos", "*.*")],
        )
        if not filename:
            return
        path = Path(filename)
        try:
            try:
                content = path.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                content = path.read_text(encoding="cp1252")
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"Não foi possível ler o arquivo:\n{exc}", parent=self)
            return

        existing = self.url_textbox.get("1.0", "end").strip()
        placeholder = (
            "Cole uma URL por linha. Você também pode importar um arquivo .txt com vários links."
        )
        if existing == placeholder:
            existing = ""
        combined = f"{existing}\n{content}".strip() if existing else content
        self.url_textbox.delete("1.0", "end")
        self.url_textbox.insert("1.0", combined)
        self._update_url_count()
        count = len(extract_urls(content))
        messagebox.showinfo(
            APP_NAME, f"Arquivo importado. Foram identificados {count} links no TXT.", parent=self
        )

    def choose_folder(self) -> None:
        selected = filedialog.askdirectory(
            title="Escolha a pasta onde os arquivos serão salvos",
            initialdir=str(self.download_dir), mustexist=True,
        )
        if selected:
            self.download_dir = Path(selected)
            if hasattr(self, "folder_label"):
                self.folder_label.configure(text=str(self.download_dir))
            if hasattr(self, "settings_folder_label"):
                self.settings_folder_label.configure(text=str(self.download_dir))

    def add_to_queue(self) -> None:
        urls = extract_urls(self.url_textbox.get("1.0", "end"))
        selected_format = "MP3" if "MP3" in self.format_selector.get().upper() else "MP4"
        if not urls:
            messagebox.showwarning(
                APP_NAME,
                "Cole pelo menos uma URL HTTP/HTTPS válida, uma por linha, ou importe um arquivo .txt.",
                parent=self,
            )
            self.url_textbox.focus_set()
            return

        missing = []
        if self.ytdlp_path is None:
            missing.append("yt-dlp.exe")
        if self.ffmpeg_path is None:
            missing.append("ffmpeg.exe")
        if missing:
            messagebox.showerror(
                "Componentes não encontrados",
                "Não foi possível localizar: " + ", ".join(missing) + ".\n\n"
                "Coloque os executáveis na pasta bin ao lado de bigownloader.py, ou inclua-os "
                "no empacotamento com as opções --add-binary do PyInstaller.",
                parent=self,
            )
            return

        try:
            self.download_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            messagebox.showerror(
                APP_NAME,
                f"Não foi possível acessar a pasta de destino:\n{self.download_dir}\n\n{exc}",
                parent=self,
            )
            return

        added = 0
        duplicates = 0
        for url in urls:
            key = url.casefold()
            if key in self.queued_url_keys:
                duplicates += 1
                continue
            job_id = uuid.uuid4().hex
            job = {
                "id": job_id, "url": url, "format": selected_format,
                "status": "Aguardando", "progress": 0.0,
                "detail": f"Destino: {self.download_dir}",
                "output_dir": str(self.download_dir),
                "cancel_event": threading.Event(),
                "paused": False,
                "can_pause": False,
                "file_path": None,
                "file_paths": [],
            }
            self.queued_url_keys.add(key)
            self.jobs[job_id] = job
            self._create_job_row(job)
            self.download_queue.put(job)
            added += 1

        self.url_textbox.delete("1.0", "end")
        self.url_textbox.focus_set()
        self._update_url_count()
        self._refresh_summary()

        if added:
            message = f"{added} link(s) adicionado(s) à fila."
            if duplicates:
                message += f"\n{duplicates} duplicado(s) ignorado(s)."
            messagebox.showinfo(APP_NAME, message, parent=self)
        elif duplicates:
            messagebox.showinfo(
                APP_NAME,
                f"Nenhum link novo foi adicionado. {duplicates} link(s) já estavam na fila ou no histórico desta sessão.",
                parent=self,
            )

    def _create_job_row(self, job: dict[str, Any]) -> None:
        if self.empty_label.winfo_exists():
            self.empty_label.destroy()
        row_number = len(self.job_widgets)
        card = ctk.CTkFrame(
            self.scroll_frame, fg_color=COLORS["surface_alt"], corner_radius=10,
            border_width=1, border_color=COLORS["border"],
        )
        card.grid(row=row_number, column=0, sticky="ew", padx=4, pady=5)
        card.grid_columnconfigure(0, weight=1)
        card.bind("<Button-1>", lambda event, jid=job["id"]: self._select_job_from_click(event, jid))
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.bind("<Button-1>", lambda event, jid=job["id"]: self._select_job_from_click(event, jid))
        top.grid(row=0, column=0, sticky="ew", padx=13, pady=(10, 5))
        top.grid_columnconfigure(0, weight=1)

        url_label = ctk.CTkLabel(
            top, text=shorten(job["url"], 105), anchor="w",
            font=ctk.CTkFont(size=12, weight="bold"), text_color=COLORS["text"],
        )
        url_label.grid(row=0, column=0, sticky="ew")
        url_label.bind("<Button-1>", lambda event, jid=job["id"]: self._select_job_from_click(event, jid))
        ctk.CTkLabel(
            top, text=job["format"], width=48, height=25, corner_radius=7,
            fg_color=COLORS["format_badge"], text_color=COLORS["format_text"],
            font=ctk.CTkFont(size=10, weight="bold"),
        ).grid(row=0, column=1, padx=(8, 8))
        status_label = ctk.CTkLabel(
            top, text="Aguardando", width=96, anchor="e",
            font=ctk.CTkFont(size=10, weight="bold"), text_color=COLORS["warning"],
        )
        status_label.grid(row=0, column=2, sticky="e", padx=(0, 8))

        pause_button = ctk.CTkButton(
            top, text="Pausar", width=82, height=28, corner_radius=7,
            fg_color=COLORS["pause"], hover_color=COLORS["pause_hover"],
            font=ctk.CTkFont(size=10, weight="bold"),
            state="disabled",
            command=lambda job_id=job["id"]: self._toggle_pause_job(job_id),
        )
        pause_button.grid(row=0, column=3, padx=(0, 6))
        cancel_button = ctk.CTkButton(
            top, text="Cancelar", width=82, height=28, corner_radius=7,
            fg_color=COLORS["cancel"], hover_color=COLORS["cancel_hover"],
            font=ctk.CTkFont(size=10, weight="bold"),
            command=lambda job_id=job["id"]: self._cancel_job(job_id),
        )
        cancel_button.grid(row=0, column=4)
        open_button = ctk.CTkButton(
            top, text="Abrir local", width=88, height=28, corner_radius=7,
            fg_color=COLORS["button_secondary"], hover_color=COLORS["button_secondary_hover"],
            font=ctk.CTkFont(size=10, weight="bold"), state="disabled",
            command=lambda job_id=job["id"]: self._open_job_location(job_id),
        )
        open_button.grid(row=0, column=5, padx=(6, 0))

        progress = ctk.CTkProgressBar(
            card, height=7, corner_radius=5, fg_color=COLORS["progress_bg"],
            progress_color=COLORS["primary"],
        )
        progress.grid(row=1, column=0, sticky="ew", padx=13, pady=(2, 5))
        progress.set(0)
        detail_label = ctk.CTkLabel(
            card, text=job["detail"], anchor="w",
            font=ctk.CTkFont(size=10), text_color=COLORS["muted"],
        )
        detail_label.grid(row=2, column=0, sticky="ew", padx=13, pady=(0, 9))
        self.job_widgets[job["id"]] = {
            "card": card, "status": status_label,
            "progress": progress, "detail": detail_label,
            "pause": pause_button, "cancel": cancel_button,
            "open": open_button,
        }
        self._refresh_selection_controls()

    def _select_job_from_click(self, event: Any, job_id: str) -> None:
        # Ctrl+clique adiciona/remove um item sem perder os demais selecionados.
        ctrl_pressed = bool(int(getattr(event, "state", 0)) & 0x0004)
        if not ctrl_pressed:
            self.selected_job_ids.clear()
        if job_id in self.selected_job_ids and ctrl_pressed:
            self.selected_job_ids.remove(job_id)
        else:
            self.selected_job_ids.add(job_id)
        self._refresh_selection_controls()

    def _refresh_selection_controls(self) -> None:
        selected = [jid for jid in self.selected_job_ids if jid in self.jobs]
        self.selected_job_ids.intersection_update(self.jobs)
        if hasattr(self, "selection_label"):
            self.selection_label.configure(text=f"{len(selected)} selecionados")
        for jid, widgets in self.job_widgets.items():
            is_selected = jid in self.selected_job_ids
            widgets["card"].configure(
                border_width=2 if is_selected else 1,
                border_color=COLORS["primary"] if is_selected else COLORS["border"],
            )
        if hasattr(self, "bulk_pause_button"):
            self.bulk_pause_button.configure(state="normal" if selected else "disabled")
            self.bulk_resume_button.configure(state="normal" if selected else "disabled")
            self.bulk_delete_button.configure(state="normal" if selected else "disabled")

    def _open_job_location(self, job_id: str) -> None:
        job = self.jobs.get(job_id)
        if not job or job.get("status") != "Concluído":
            return
        path_value = job.get("file_path")
        target = Path(path_value) if path_value else Path(job["output_dir"])
        try:
            if path_value and target.is_file():
                subprocess.Popen(["explorer.exe", "/select,", str(target)])
            else:
                target.mkdir(parents=True, exist_ok=True)
                os.startfile(str(target))  # type: ignore[attr-defined]
        except (OSError, FileNotFoundError) as exc:
            messagebox.showerror(APP_NAME, f"Não foi possível abrir o local do arquivo:\\n{exc}", parent=self)

    def _bulk_job_action(self, action: str) -> None:
        selected = [jid for jid in self.selected_job_ids if jid in self.jobs]
        if not selected:
            return
        if action == "delete":
            completed = [jid for jid in selected if self.jobs[jid]["status"] == "Concluído"]
            pending = [jid for jid in selected if jid not in completed]
            prompt = (
                f"Apagar permanentemente {len(completed)} arquivo(s) baixado(s) e remover "
                f"{len(pending)} item(ns) ainda não concluído(s)?\n\n"
                "Esta ação não pode ser desfeita."
            )
            if not messagebox.askyesno(APP_NAME, prompt, parent=self):
                return
            errors = []
            for jid in selected:
                job = self.jobs.get(jid)
                if not job:
                    continue
                if job["status"] == "Concluído":
                    file_values = job.get("file_paths") or ([job["file_path"]] if job.get("file_path") else [])
                    if not file_values:
                        errors.append(f"Não foi possível identificar o arquivo baixado para {shorten(job['url'], 55)}; item mantido.")
                        continue
                    delete_failed = False
                    for file_value in file_values:
                        try:
                            Path(file_value).unlink(missing_ok=True)
                        except OSError as exc:
                            errors.append(f"{Path(file_value).name}: {exc}")
                            delete_failed = True
                    if delete_failed:
                        continue
                else:
                    self._cancel_job(jid)
                widgets = self.job_widgets.pop(jid, None)
                if widgets:
                    widgets["card"].destroy()
                self.queued_url_keys.discard(job["url"].casefold())
                self.jobs.pop(jid, None)
                self.selected_job_ids.discard(jid)
            # Reorganiza as linhas para não sobrepor cartões depois de remover itens.
            for row_index, remaining_id in enumerate(self.job_widgets):
                self.job_widgets[remaining_id]["card"].grid_configure(row=row_index)
            if errors:
                messagebox.showwarning(APP_NAME, "Alguns arquivos não puderam ser apagados:\\n" + "\\n".join(errors), parent=self)
            if not self.jobs:
                self.empty_label = ctk.CTkLabel(
                    self.scroll_frame,
                    text="Sua lista está vazia. Cole vários links ou importe um arquivo .txt.",
                    font=ctk.CTkFont(size=13), text_color=COLORS["muted"],
                )
                self.empty_label.grid(row=0, column=0, padx=20, pady=46)
        else:
            for jid in selected:
                job = self.jobs.get(jid)
                if not job:
                    continue
                if action == "pause" and job["status"] == "Baixando...":
                    self._toggle_pause_job(jid)
                elif action == "resume" and job["status"] == "Pausado":
                    self._toggle_pause_job(jid)
        self._refresh_selection_controls()
        self._refresh_summary()

    def _refresh_summary(self) -> None:
        total = len(self.jobs)
        waiting = sum(1 for job in self.jobs.values() if job["status"] == "Aguardando")
        downloading = sum(1 for job in self.jobs.values() if job["status"] == "Baixando...")
        paused = sum(1 for job in self.jobs.values() if job["status"] == "Pausado")
        completed = sum(1 for job in self.jobs.values() if job["status"] == "Concluído")
        canceled = sum(1 for job in self.jobs.values() if job["status"] == "Cancelado")
        errors = sum(1 for job in self.jobs.values() if job["status"] == "Erro")
        self.queue_counter.configure(text="1 item" if total == 1 else f"{total} itens")
        self.list_hint.configure(
            text=(
                f"Aguardando: {waiting}   •   Baixando: {downloading}   •   "
                f"Pausados: {paused}   •   Concluídos: {completed}   •   "
                f"Cancelados: {canceled}   •   Erros: {errors}"
            )
        )

    def _sync_job_controls(self, job_id: str) -> None:
        job = self.jobs.get(job_id)
        widgets = self.job_widgets.get(job_id)
        if not job or not widgets:
            return
        status = job["status"]
        terminal = status in {"Concluído", "Erro", "Cancelado"}
        if status == "Pausado":
            widgets["pause"].configure(text="Continuar", state="normal")
        elif status == "Baixando..." and job.get("can_pause", False):
            widgets["pause"].configure(text="Pausar", state="normal")
        else:
            widgets["pause"].configure(text="Pausar", state="disabled")
        widgets["cancel"].configure(state="disabled" if terminal else "normal")
        widgets["open"].configure(state="normal" if status == "Concluído" else "disabled")

    # ------------------------------------------------------------------
    # Worker de downloads
    # ------------------------------------------------------------------
    def _download_worker(self) -> None:
        while True:
            job = self.download_queue.get()
            try:
                if job is None or self._closing:
                    return
                cancel_event = job.get("cancel_event")
                if cancel_event is not None and cancel_event.is_set():
                    continue
                self._run_download(job)
            finally:
                self.download_queue.task_done()

    def _run_download(self, job: dict[str, Any]) -> None:
        assert self.ytdlp_path is not None
        assert self.ffmpeg_path is not None
        job_id = job["id"]
        cancel_event: threading.Event = job["cancel_event"]

        if cancel_event.is_set():
            self._emit_job_update(
                job_id, "Cancelado", job.get("progress", 0.0),
                "Download cancelado antes de iniciar.",
            )
            return

        self._emit_job_update(
            job_id, status="Baixando...", progress=0.0,
            detail="Iniciando o yt-dlp...",
        )
        command = build_ytdlp_command(
            self.ytdlp_path,
            self.ffmpeg_path,
            job["output_dir"],
            job["url"],
            job["format"],
        )

        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        last_error = ""
        last_output = ""
        reported_file_paths: list[Path] = []
        process: subprocess.Popen[str] | None = None
        try:
            with self._process_lock:
                self._active_job_id = job_id

            if cancel_event.is_set():
                self._emit_job_update(
                    job_id, "Cancelado", job.get("progress", 0.0),
                    "Download cancelado antes de iniciar.",
                )
                return

            process = subprocess.Popen(
                command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=creation_flags,
            )
            with self._process_lock:
                self._active_process = process
            self.ui_events.put({"type": "process_ready", "id": job_id})

            # Fecha a janela de corrida se o usuário cancelar durante a inicialização.
            if cancel_event.is_set():
                self._terminate_process_tree(process.pid)

            assert process.stdout is not None
            for raw_line in process.stdout:
                if self._closing or cancel_event.is_set():
                    self._terminate_process_tree(process.pid)
                    break
                line = raw_line.strip()
                if not line:
                    continue
                if line.startswith("BIGOWNLOADER_FILE:"):
                    reported_path = Path(line.split(":", 1)[1].strip())
                    reported_file_paths.append(reported_path)
                    job["file_path"] = str(reported_path)
                    self.ui_events.put({"type": "file_path", "id": job_id, "path": str(reported_path)})
                    continue
                last_output = line
                if "ERROR:" in line.upper() or line.upper().startswith("ERROR"):
                    last_error = line

                visible_status = "Pausado" if job.get("paused", False) else "Baixando..."
                match = re.search(r"(\d+(?:[.,]\d+)?)\s*%", line)
                if match:
                    try:
                        value = float(match.group(1).replace(",", "."))
                        progress_value = max(0.0, min(1.0, value / 100.0))
                    except ValueError:
                        progress_value = 0.0
                    self._emit_job_update(
                        job_id, visible_status, progress_value, shorten(line, 135)
                    )
                elif any(token in line.lower() for token in (
                    "merger", "ffmpeg", "post-process", "converting"
                )):
                    self._emit_job_update(
                        job_id, visible_status, None, shorten(line, 135)
                    )

            return_code = process.wait()
            if self._closing:
                return
            if cancel_event.is_set():
                self._emit_job_update(
                    job_id, "Cancelado", job.get("progress", 0.0),
                    "Download cancelado pelo usuário.",
                )
            elif return_code == 0:
                expected_ext = expected_output_extension(job["format"])
                valid_outputs = [
                    path for path in reported_file_paths
                    if path.suffix.casefold() == expected_ext and path.is_file()
                ]
                if not valid_outputs:
                    found = ", ".join(sorted({path.suffix or "(sem extensão)" for path in reported_file_paths}))
                    detail = (
                        f"O yt-dlp terminou, mas não gerou um arquivo {expected_ext} válido. "
                        f"Extensões informadas: {found or 'nenhuma'}. "
                        "O item não será marcado como concluído."
                    )
                    self._emit_job_update(job_id, "Erro", 0.0, shorten(detail, 170))
                else:
                    job["file_path"] = str(valid_outputs[-1])
                    self._emit_job_update(
                        job_id, "Concluído", 1.0, f"Salvo em: {valid_outputs[-1]}"
                    )
            else:
                error_message = last_error or last_output or f"yt-dlp terminou com código {return_code}."
                self._emit_job_update(
                    job_id, "Erro", 0.0, shorten(error_message, 170)
                )
        except FileNotFoundError:
            if cancel_event.is_set():
                self._emit_job_update(
                    job_id, "Cancelado", job.get("progress", 0.0),
                    "Download cancelado pelo usuário.",
                )
            else:
                self._emit_job_update(
                    job_id, "Erro", 0.0,
                    "Não foi possível iniciar yt-dlp.exe. Verifique os arquivos do aplicativo.",
                )
        except Exception as exc:
            if cancel_event.is_set():
                self._emit_job_update(
                    job_id, "Cancelado", job.get("progress", 0.0),
                    "Download cancelado pelo usuário.",
                )
            else:
                self._emit_job_update(
                    job_id, "Erro", 0.0, shorten(f"Falha inesperada: {exc}", 170)
                )
        finally:
            with self._process_lock:
                self._active_process = None
                self._active_job_id = None

    def _process_tree(self, pid: int) -> tuple[psutil.Process, list[psutil.Process]]:
        root = psutil.Process(pid)
        return root, root.children(recursive=True)

    def _suspend_process_tree(self, pid: int) -> None:
        """Suspende yt-dlp e todos os processos filhos (incluindo FFmpeg)."""
        root, children = self._process_tree(pid)
        suspended: list[psutil.Process] = []
        errors: list[str] = []
        for proc in list(reversed(children)) + [root]:
            try:
                proc.suspend()
                suspended.append(proc)
            except psutil.NoSuchProcess:
                continue
            except psutil.Error as exc:
                errors.append(str(exc))
        if errors:
            for proc in reversed(suspended):
                try:
                    proc.resume()
                except psutil.Error:
                    pass
            raise RuntimeError("Não foi possível pausar todos os processos: " + "; ".join(errors))
        if not suspended:
            raise RuntimeError("O processo de download já foi encerrado.")

    def _resume_process_tree(self, pid: int) -> None:
        """Retoma primeiro yt-dlp e depois os processos filhos."""
        root, children = self._process_tree(pid)
        errors: list[str] = []
        for proc in [root] + children:
            try:
                proc.resume()
            except psutil.NoSuchProcess:
                continue
            except psutil.Error as exc:
                errors.append(str(exc))
        if errors:
            raise RuntimeError("Não foi possível continuar todos os processos: " + "; ".join(errors))

    def _terminate_process_tree(self, pid: int) -> None:
        """Encerra yt-dlp e seus descendentes para não deixar FFmpeg em execução."""
        try:
            root, children = self._process_tree(pid)
        except psutil.NoSuchProcess:
            return
        for proc in reversed(children):
            try:
                proc.terminate()
            except psutil.NoSuchProcess:
                pass
            except psutil.Error:
                try:
                    proc.kill()
                except psutil.Error:
                    pass
        try:
            root.terminate()
        except psutil.NoSuchProcess:
            pass
        except psutil.Error:
            try:
                root.kill()
            except psutil.Error:
                pass

    def _toggle_pause_job(self, job_id: str) -> None:
        job = self.jobs.get(job_id)
        if not job or job["status"] in {"Aguardando", "Concluído", "Erro", "Cancelado"}:
            return
        with self._process_lock:
            process = self._active_process if self._active_job_id == job_id else None
        if process is None:
            messagebox.showinfo(
                APP_NAME, "O processo de download ainda está sendo iniciado. Tente novamente.",
                parent=self,
            )
            return
        try:
            if job["status"] == "Pausado":
                self._resume_process_tree(process.pid)
                job["paused"] = False
                self._emit_job_update(
                    job_id, "Baixando...", job.get("progress", 0.0),
                    "Download retomado.",
                )
            elif job["status"] == "Baixando...":
                self._suspend_process_tree(process.pid)
                job["paused"] = True
                self._emit_job_update(
                    job_id, "Pausado", job.get("progress", 0.0),
                    "Download pausado. Clique em Continuar para retomar.",
                )
        except Exception as exc:
            messagebox.showerror(
                APP_NAME, f"Não foi possível alterar o estado do download:\n{exc}", parent=self
            )

    def _cancel_job(self, job_id: str) -> None:
        job = self.jobs.get(job_id)
        if not job or job["status"] in {"Concluído", "Erro", "Cancelado"}:
            return
        job["cancel_event"].set()
        job["paused"] = False
        with self._process_lock:
            process = self._active_process if self._active_job_id == job_id else None
        if process is not None:
            self._terminate_process_tree(process.pid)
        self._emit_job_update(
            job_id, "Cancelado", job.get("progress", 0.0),
            "Download cancelado pelo usuário.",
        )

    def _emit_job_update(
        self, job_id: str, status: str, progress: float | None, detail: str
    ) -> None:
        self.ui_events.put({
            "type": "job_update", "id": job_id, "status": status,
            "progress": progress, "detail": detail,
        })

    # ------------------------------------------------------------------
    # Atualizações via GitHub Releases
    # ------------------------------------------------------------------
    def check_for_updates(self) -> None:
        if self._update_check_running or self._closing:
            return
        self._update_check_running = True
        self.latest_release = None
        self.latest_asset = None
        self.install_update_button.configure(state="disabled", text="Aguardando verificação...")
        self.check_update_button.configure(state="disabled", text="Verificando...")
        self.update_status_label.configure(
            text="Consultando a versão mais recente no GitHub...", text_color=COLORS["accent_text"]
        )
        self.latest_version_label.configure(text="Versão disponível: verificando...")
        threading.Thread(
            target=self._update_check_worker,
            name="BigownloaderUpdateCheck", daemon=True,
        ).start()

    def _update_check_worker(self) -> None:
        try:
            history = fetch_release_history_payload(timeout=25, limit=12)
            if not history:
                history = [fetch_latest_release_payload(timeout=25)]
            payload = history[0]
            tag = str(payload["tag_name"]).strip()
            is_newer = version_tuple(tag) > version_tuple(APP_VERSION)
            executable_asset = find_release_executable_asset(payload)
            self.ui_events.put({
                "type": "update_result", "success": True,
                "latest_version": tag, "is_newer": is_newer,
                "release": payload, "asset": executable_asset,
                "release_history": history,
                "message": (
                    f"Nova versão {tag} disponível."
                    if is_newer else f"Você já está na versão mais recente ({tag})."
                ),
            })
        except HTTPError as exc:
            if exc.code == 404:
                message = "Nenhuma Release estável foi encontrada no GitHub. Confira a página de publicações do projeto."
            elif exc.code == 403:
                remaining = exc.headers.get("X-RateLimit-Remaining", "")
                reset = exc.headers.get("X-RateLimit-Reset", "")
                if remaining == "0" and reset.isdigit():
                    from datetime import datetime
                    reset_text = datetime.fromtimestamp(int(reset)).strftime("%H:%M")
                    message = f"O limite temporário de consultas do GitHub foi atingido. Tente novamente após {reset_text}."
                else:
                    message = "O GitHub recusou a consulta (HTTP 403). Confira sua conexão e tente novamente."
            else:
                message = f"O GitHub respondeu com HTTP {exc.code}."
            self.ui_events.put({"type": "update_error", "message": message})
        except (URLError, TimeoutError) as exc:
            reason = getattr(exc, "reason", exc)
            self.ui_events.put({
                "type": "update_error",
                "message": f"Não foi possível conectar ao GitHub. Verifique sua internet ou tente novamente. Detalhe: {reason}",
            })
        except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
            self.ui_events.put({"type": "update_error", "message": f"Resposta inválida do GitHub: {exc}"})
        except Exception as exc:
            self.ui_events.put({
                "type": "update_error", "message": f"Falha ao verificar atualizações: {type(exc).__name__}: {exc}"
            })

    def _apply_update_result(self, event: dict[str, Any]) -> None:
        self._update_check_running = False
        self.check_update_button.configure(state="normal", text="Verificar atualizações")
        release = event["release"]
        self.latest_release = release
        self.latest_asset = event.get("asset")
        latest_version = event["latest_version"]
        self.latest_version_label.configure(text=f"Versão disponível: {latest_version}")

        self.release_history = event.get("release_history") or [release]
        if not self.release_history:
            self.release_history = [release]
        self.expanded_release_tag = str(self.release_history[0].get("tag_name") or "")
        self._render_release_history()

        if not event["is_newer"]:
            self.update_status_label.configure(
                text=(
                    f"Você já está na versão mais recente (v{APP_VERSION}). "
                    "Quando uma nova versão for publicada, ela aparecerá aqui."
                ),
                text_color=COLORS["success"],
            )
            self.install_update_button.configure(
                state="disabled", text="Já está atualizado"
            )
            return

        if self.latest_asset is None:
            self.update_status_label.configure(
                text=(
                    "Há uma versão nova, mas a Release não contém Bigownloader.exe. "
                    "Publique o executável como ativo da Release."
                ),
                text_color=COLORS["warning"],
            )
            self.install_update_button.configure(
                state="disabled", text="Executável não disponível"
            )
            return

        digest = str(self.latest_asset.get("digest") or "")
        if not digest.lower().startswith("sha256:"):
            self.update_status_label.configure(
                text=(
                    "A versão nova foi encontrada, mas o GitHub não informou o SHA-256 do executável. "
                    "Por segurança, a instalação automática ficará desativada para este arquivo."
                ),
                text_color=COLORS["warning"],
            )
            self.install_update_button.configure(
                state="disabled", text="Verificação de integridade indisponível"
            )
            return

        if not getattr(sys, "frozen", False) or os.name != "nt":
            self.update_status_label.configure(
                text=(
                    "Nova versão disponível. A instalação automática funciona na versão .exe do Windows; "
                    "esta execução pelo código-fonte pode abrir a página da Release."
                ),
                text_color=COLORS["accent_text"],
            )
            self.install_update_button.configure(
                state="normal", text=f"Abrir versão {latest_version} no GitHub"
            )
            return

        self.update_status_label.configure(
            text="Nova versão verificada. O executável será validado por SHA-256 antes da instalação.",
            text_color=COLORS["success"],
        )
        self.install_update_button.configure(
            state="normal", text=f"Baixar e instalar v{latest_version}"
        )

    def _apply_update_error(self, event: dict[str, Any]) -> None:
        self._update_check_running = False
        self.check_update_button.configure(state="normal", text="Verificar atualizações")
        self.latest_release = None
        self.latest_asset = None
        self.latest_version_label.configure(text="Versão disponível: não encontrada")
        self.update_status_label.configure(text=event["message"], text_color=COLORS["warning"])
        self.install_update_button.configure(
            state="disabled", text="Não foi possível verificar"
        )

    def download_and_install_update(self) -> None:
        if not self.latest_release:
            return
        if not getattr(sys, "frozen", False) or os.name != "nt":
            release_url = str(self.latest_release.get("html_url") or GITHUB_RELEASES_PAGE)
            webbrowser.open(release_url)
            return
        if self._update_download_running or not self.latest_asset:
            return

        busy_jobs = any(
            job["status"] in {"Aguardando", "Baixando..."} for job in self.jobs.values()
        )
        if busy_jobs:
            messagebox.showwarning(
                APP_NAME,
                "Termine ou interrompa os downloads antes de atualizar o aplicativo.",
                parent=self,
            )
            return

        asset_url = self.latest_asset.get("browser_download_url")
        expected_digest = str(self.latest_asset.get("digest") or "")
        if not asset_url or not expected_digest.lower().startswith("sha256:"):
            messagebox.showerror(
                APP_NAME,
                "A Release não possui um executável e SHA-256 válidos para atualização segura.",
                parent=self,
            )
            return

        self._update_download_running = True
        self.install_update_button.configure(state="disabled", text="Baixando atualização...")
        self.update_status_label.configure(
            text="Baixando o executável e verificando a integridade...", text_color=COLORS["accent_text"]
        )
        threading.Thread(
            target=self._update_download_worker,
            args=(str(asset_url), expected_digest.split(":", 1)[1]),
            name="BigownloaderUpdateDownload", daemon=True,
        ).start()

    def _update_download_worker(self, asset_url: str, expected_sha256: str) -> None:
        temp_path = Path(tempfile.gettempdir()) / f"Bigownloader_update_{uuid.uuid4().hex}.exe"
        request = Request(
            asset_url,
            headers={"User-Agent": "Bigownloader-Updater", "Accept": "application/octet-stream"},
        )
        try:
            digest = hashlib.sha256()
            with urlopen(request, timeout=45) as response, temp_path.open("wb") as output:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    output.write(chunk)
                    digest.update(chunk)
            actual = digest.hexdigest().lower()
            if actual != expected_sha256.lower():
                temp_path.unlink(missing_ok=True)
                raise ValueError("O SHA-256 do arquivo baixado não corresponde ao publicado pelo GitHub.")
            self.ui_events.put({
                "type": "update_downloaded",
                "path": str(temp_path),
                "version": self.latest_release.get("tag_name", "nova versão") if self.latest_release else "nova versão",
            })
        except Exception as exc:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
            self.ui_events.put({"type": "update_download_error", "message": str(exc)})

    def _launch_update_installer(self, downloaded_exe: Path) -> None:
        if os.name != "nt" or not getattr(sys, "frozen", False):
            messagebox.showinfo(
                APP_NAME, f"Atualização baixada e validada em:\n{downloaded_exe}", parent=self
            )
            return

        target_exe = Path(sys.executable).resolve()
        script_path = Path(tempfile.gettempdir()) / f"Bigownloader_install_update_{uuid.uuid4().hex}.ps1"
        pid = os.getpid()
        script = f"""
$ErrorActionPreference = 'Stop'
$bigownProcessId = {pid}
$source = {quote_powershell(str(downloaded_exe))}
$target = {quote_powershell(str(target_exe))}
$tempTarget = $target + '.new'
try {{
    while (Get-Process -Id $bigownProcessId -ErrorAction SilentlyContinue) {{ Start-Sleep -Milliseconds 500 }}
    Copy-Item -LiteralPath $source -Destination $tempTarget -Force
    $installed = $false
    for ($attempt = 0; $attempt -lt 15 -and -not $installed; $attempt++) {{
        try {{
            Move-Item -LiteralPath $tempTarget -Destination $target -Force
            $installed = $true
        }} catch {{ Start-Sleep -Milliseconds 700 }}
    }}
    if (-not $installed) {{ throw 'Não foi possível substituir o executável atual.' }}
    Start-Process -FilePath $target
    Remove-Item -LiteralPath $source -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue
}} catch {{
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show('Falha ao instalar a atualização: ' + $_.Exception.Message, 'Bigownloader') | Out-Null
}}
""".strip()
        try:
            script_path.write_text(script, encoding="utf-8")
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
            subprocess.Popen(
                [
                    "powershell.exe", "-NoProfile", "-ExecutionPolicy",
                    "Bypass", "-File", str(script_path),
                ],
                creationflags=flags,
                close_fds=True,
            )
        except Exception as exc:
            messagebox.showerror(
                APP_NAME, f"Não foi possível iniciar o instalador da atualização:\n{exc}", parent=self
            )
            return

        self._closing = True
        with self._process_lock:
            active = self._active_process
        if active is not None:
            try:
                active.terminate()
            except OSError:
                pass
        self.destroy()

    # ------------------------------------------------------------------
    # Eventos da interface
    # ------------------------------------------------------------------
    def _process_ui_events(self) -> None:
        if self._closing:
            return
        try:
            while True:
                event = self.ui_events.get_nowait()
                event_type = event.get("type")
                if event_type == "job_update":
                    self._apply_job_update(event)
                elif event_type == "file_path":
                    job = self.jobs.get(event["id"])
                    widgets = self.job_widgets.get(event["id"])
                    if job:
                        job["file_path"] = event["path"]
                    job.setdefault("file_paths", []).append(event["path"])
                    if widgets:
                        widgets["open"].configure(state="normal")
                elif event_type == "process_ready":
                    job = self.jobs.get(event["id"])
                    if job:
                        job["can_pause"] = True
                        self._sync_job_controls(event["id"])
                elif event_type == "update_result":
                    self._apply_update_result(event)
                elif event_type == "update_error":
                    self._apply_update_error(event)
                elif event_type == "update_downloaded":
                    self._update_download_running = False
                    self.update_status_label.configure(
                        text=(
                            f"Download da versão {event['version']} concluído e SHA-256 validado. "
                            "O aplicativo será reiniciado para concluir a instalação."
                        ),
                        text_color=COLORS["success"],
                    )
                    self._launch_update_installer(Path(event["path"]))
                elif event_type == "update_download_error":
                    self._update_download_running = False
                    self.install_update_button.configure(state="normal", text="Tentar novamente")
                    self.update_status_label.configure(
                        text=f"Falha ao baixar/verificar atualização: {event['message']}",
                        text_color=COLORS["danger"],
                    )
        except queue.Empty:
            pass
        self.after(100, self._process_ui_events)

    def _apply_job_update(self, event: dict[str, Any]) -> None:
        job_id = event["id"]
        if job_id not in self.jobs or job_id not in self.job_widgets:
            return
        job = self.jobs[job_id]
        widgets = self.job_widgets[job_id]
        terminal_statuses = {"Concluído", "Erro", "Cancelado"}
        if job["status"] in terminal_statuses and event["status"] not in terminal_statuses:
            return
        job["status"] = event["status"]
        job["detail"] = event["detail"]
        if event["progress"] is not None:
            job["progress"] = event["progress"]
            widgets["progress"].set(event["progress"])
        status_colors = {
            "Aguardando": COLORS["warning"],
            "Baixando...": COLORS["info"],
            "Concluído": COLORS["success"],
            "Erro": COLORS["danger"],
            "Pausado": COLORS["warning"],
            "Cancelado": COLORS["neutral"],
        }
        widgets["status"].configure(
            text=event["status"],
            text_color=status_colors.get(event["status"], COLORS["text"]),
        )
        widgets["detail"].configure(text=event["detail"])
        self._sync_job_controls(job_id)
        self._refresh_summary()


    # ------------------------------------------------------------------
    # Atalho automático na Área de Trabalho do Windows
    # ------------------------------------------------------------------
    def _ensure_desktop_shortcut(self) -> None:
        """Cria ou atualiza o atalho do Bigownloader na Área de Trabalho."""
        if os.name != "nt" or self._closing:
            return
        try:
            if getattr(sys, "frozen", False):
                target = str(Path(sys.executable).resolve())
                arguments = ""
                working_directory = str(Path(sys.executable).resolve().parent)
                icon_location = f"{target},0"
            else:
                pythonw = Path(sys.executable).with_name("pythonw.exe")
                if not pythonw.is_file():
                    pythonw = Path(sys.executable)
                target = str(pythonw.resolve())
                script_path = str(Path(__file__).resolve())
                arguments = f'"{script_path}"'
                working_directory = str(Path(script_path).parent)
                icon_location = f"{self.icon_path},0" if self.icon_path else target

            ps_script = (
                "$desktop = [Environment]::GetFolderPath('Desktop'); "
                "$shortcutPath = Join-Path $desktop 'Bigownloader.lnk'; "
                "$shell = New-Object -ComObject WScript.Shell; "
                "$shortcut = $shell.CreateShortcut($shortcutPath); "
                f"$shortcut.TargetPath = {powershell_literal(target)}; "
                f"$shortcut.Arguments = {powershell_literal(arguments)}; "
                f"$shortcut.WorkingDirectory = {powershell_literal(working_directory)}; "
                f"$shortcut.IconLocation = {powershell_literal(icon_location)}; "
                "$shortcut.Description = 'Bigownloader - Desenvolvido por Adrian Big'; "
                "$shortcut.Save();"
            )
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.run(
                [
                    "powershell.exe", "-NoProfile", "-NonInteractive",
                    "-ExecutionPolicy", "Bypass", "-Command", ps_script,
                ],
                check=True, timeout=15,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=flags,
            )
        except Exception:
            # O aplicativo continua funcionando mesmo se o Windows bloquear atalhos.
            pass

    # ------------------------------------------------------------------
    # Encerramento
    # ------------------------------------------------------------------
    def _on_close(self) -> None:
        if self._closing:
            return
        has_active_or_waiting = any(
            job["status"] in {"Aguardando", "Baixando...", "Pausado"} for job in self.jobs.values()
        )
        if has_active_or_waiting:
            should_close = messagebox.askyesno(
                APP_NAME,
                "Há downloads em andamento ou aguardando.\n\n"
                "Deseja fechar o Bigownloader e interromper o processamento?",
                parent=self,
            )
            if not should_close:
                return
        self._closing = True
        with self._process_lock:
            process = self._active_process
        if process is not None:
            self._terminate_process_tree(process.pid)
        for job in self.jobs.values():
            cancel_event = job.get("cancel_event")
            if cancel_event is not None:
                cancel_event.set()
        self.download_queue.put(None)
        self.destroy()


if __name__ == "__main__":
    app = BigownloaderApp()
    app.mainloop()
