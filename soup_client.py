import json
import os
import hashlib
import re
import shutil
import sys
import tempfile
import time
import html
import subprocess
import threading
import tkinter as tk
import uuid
import webbrowser
import xml.etree.ElementTree as ET
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
import minecraft_launcher_lib as mll
import requests
from PIL import Image, ImageTk

APP_NAME = "Soup Client"
APP_VERSION = "v0.7.2"
LAUNCHER_VERSION = "0.7.2"
# Адрес твоего сервера через cloudpub, без / в конце
UPDATE_BASE = "https://soup-client.cloudpub.ru"
FONT = "Segoe UI"

BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ASSETS = BASE_DIR / "assets"

IMG_LOGO = "05_launcher_icon.png"
IMG_BANNER = "01_home.png"
IMG_HOME = "icon_home.png"
IMG_VERSIONS = "icon_versions.png"
IMG_MODS = "icon_mods.png"
IMG_SETTINGS = "icon_settings.png"
IMG_PLAY = "play.png"
IMG_DOWNLOAD = "download.png"
IMG_ERROR = "error_icon.png"
IMG_OK = "ok_icon.png"
IMG_NEWS = "news_default.png"
IMG_VERSION_TILE = "versions_default.png"

MOD_ICONS = {
    "оптимизация": "mod_optimization.png",
    "шейдеры": "mod_shaders.png",
    "библиотека": "mod_library.png",
    "утилиты": "mod_utility.png",
    "карта": "mod_map.png",
}
MOD_ICON_DEFAULT = "mod_default.png"

APPDATA = Path(os.getenv("APPDATA", str(Path.home())))
MC_DIR = APPDATA / ".minecraft"
MODS_DIR = MC_DIR / "mods"
VERSIONS_DIR = MC_DIR / "versions"
SETTINGS_DIR = APPDATA / "SoupClient"
SETTINGS_FILE = SETTINGS_DIR / "settings.json"
SOUP_MOD_JAR = ASSETS / "mods" / "soup-mod-1.0.0.jar"
SOUP_MOD_TARGET = "1.21.1"
BANNER_MC = "01_home.png"
SKIN_DIR = SETTINGS_DIR / "skins"
for d in (MC_DIR, MODS_DIR, SETTINGS_DIR):
    d.mkdir(parents=True, exist_ok=True)

API = "https://api.modrinth.com/v2"
FABRIC_META = "https://meta.fabricmc.net/v2"
NEWS_URL = "https://www.minecraft.net/en-us/feeds/community-content/rss"
HEADERS = {"User-Agent": "SoupClient/1.0 (personal launcher)"}

STARTER_LOADER = "fabric"
STARTER_MODS = [
    ("sodium", "Sodium", "Оптимизация"),
    ("lithium", "Lithium", "Оптимизация"),
    ("indium", "Indium", "Библиотека"),
    ("iris", "Iris Shaders", "Шейдеры"),
    ("fabric-api", "Fabric API", "Библиотека"),
    ("modmenu", "Mod Menu", "Утилиты"),
]

TILE_COLORS = ["#4f7a2e", "#5b3fa0", "#2e6b8f", "#9a4a1f", "#7a3a6b", "#3d7a5c"]

DEFAULTS = {
    "nick": "Steve",
    "ram": 4,
    "java_path": "",
    "jvm_args": "",
    "width": 854,
    "height": 480,
    "custom_res": False,
    "close_on_launch": False,
    "demo": False,
    "selected_version": "",
    "installed_mods": {},
    "skin_path": "",
}

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

BG = "#150e0b"
PANEL = "#241812"
PANEL2 = "#33221a"
SIDEBAR = "#1a110d"
BORDER = "#5a2e1a"
DARK_BTN = "#2b1d15"
TAG_BG = "#4a2e20"
SOUP = "#f0653b"
SOUP_HOVER = "#d6502b"
SOUP_DARK = "#8a3a1e"
SOUP_LIGHT = "#ffa27c"
CREAM = "#f6ead6"
HERB = "#8bc34a"
TEXT_DIM = "#a8937c"
ERR = "#e07a5f"


def load_settings():
    s = dict(DEFAULTS)
    try:
        s.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    s["installed_mods"] = dict(s.get("installed_mods") or {})
    return s


def _ver(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:3])


def fetch_update_info():
    info = api_call("GET", "/api/launcher/version")
    if _ver(info.get("version", "0")) > _ver(LAUNCHER_VERSION):
        return info
    return None


def download_update(info):
    url = UPDATE_BASE + info["url"]
    new_path = Path(tempfile.gettempdir()) / "SoupClient_new.exe"
    code = curl_run(["curl.exe", "-sS", "-L", "--max-time", "300", "-o", str(new_path),
                     "-w", "%{http_code}", url]).strip()
    if code != "200":
        raise RuntimeError(f"обновление не скачалось, код {code}")
    want = (info.get("sha256") or "").lower()
    if want and hashlib.sha256(new_path.read_bytes()).hexdigest() != want:
        raise RuntimeError("файл обновления повреждён (хэш не совпал)")
    return new_path


def apply_update(new_path):
    current = Path(sys.executable)
    name = current.name
    bat = Path(tempfile.gettempdir()) / "soup_update.bat"
    bat.write_text(
        "@echo off\r\n"
        ":wait\r\n"
        f'tasklist /fi "imagename eq {name}" | find /i "{name}" >nul\r\n'
        "if not errorlevel 1 (timeout /t 1 /nobreak >nul & goto wait)\r\n"
        ":retry\r\n"
        f'move /y "{new_path}" "{current}" >nul\r\n'
        "if errorlevel 1 (timeout /t 1 /nobreak >nul & goto retry)\r\n"
        f'start "" "{current}"\r\n'
        'del "%~f0"\r\n',
        encoding="cp866")
    subprocess.Popen(["cmd", "/c", str(bat)], creationflags=subprocess.CREATE_NO_WINDOW)


def curl_run(cmd):
    kwargs = {"capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace"}
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    res = subprocess.run(cmd, **kwargs)
    if res.returncode != 0:
        raise RuntimeError((res.stderr or "").strip() or f"curl, код {res.returncode}")
    return res.stdout


def api_call(method, path, token=None, payload=None):
    # curl.exe: туннель cloudpub не работает с requests (TLS renegotiation), а curl работает
    cmd = ["curl.exe", "-sS", "--max-time", "20", "-X", method,
           f"{UPDATE_BASE}{path}", "-w", "\n%{http_code}"]
    if token:
        cmd += ["-H", f"Authorization: Bearer {token}"]
    if payload is not None:
        cmd += ["-H", "Content-Type: application/json",
                "-d", json.dumps(payload, ensure_ascii=False)]
    body, _, code_text = curl_run(cmd).rpartition("\n")
    code = int(code_text.strip() or 0)
    try:
        data = json.loads(body) if body.strip() else {}
    except ValueError:
        data = {}
    if code >= 400 or code == 0:
        raise RuntimeError(data.get("error", f"ошибка сервера {code}"))
    return data


def persist_settings(s):
    try:
        SETTINGS_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def load_icon(name, size=(24, 24)):
    if not name:
        return None
    path = ASSETS / name
    if not path.exists():
        return None
    try:
        return ctk.CTkImage(Image.open(path), size=size)
    except OSError:
        return None


def make_tile(parent, text, size, color, image_name=None):
    img = load_icon(image_name, (size, size)) if image_name else None
    if img is not None:
        return ctk.CTkLabel(parent, text="", image=img, width=size, height=size)
    return ctk.CTkLabel(parent, text=text, width=size, height=size, corner_radius=12,
                        fg_color=color, text_color=CREAM,
                        font=ctk.CTkFont(size=int(size * 0.42), weight="bold"))


def fmt_num(n):
    if n is None:
        return ""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


class SoupClient(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(APP_NAME)
        self.geometry("1120x720")
        self.minsize(980, 640)
        self.configure(fg_color=BG)

        icon_path = ASSETS / IMG_LOGO
        if icon_path.exists():
            try:
                self._win_icon = tk.PhotoImage(file=str(icon_path))
                self.iconphoto(True, self._win_icon)
            except tk.TclError:
                pass

        self.settings = load_settings()
        self.busy = False
        self.game_proc = None
        self.selected = None
        self.installed = []
        self.pages = {}
        self.nav_buttons = {}
        self.starter_loaded = False
        self.play_text = "Играть"
        self.play_enabled = True
        self.status_text = ""
        self.logo_small = load_icon(IMG_LOGO, (34, 34))

        self.banner_src = self._load_banner()
        self._banner_tk = None

        self._build_topbar()
        body = ctk.CTkFrame(self, fg_color=BG, corner_radius=0, border_width=1,
                            border_color=BORDER)
        body.pack(fill="both", expand=True)
        self._build_sidebar(body)

        self.container = ctk.CTkFrame(body, fg_color=BG, corner_radius=0)
        self.container.pack(side="left", fill="both", expand=True)

        self.pages["home"] = self._build_home()
        self.pages["versions"] = self._build_versions()
        self.pages["mods"] = self._build_mods()
        self.pages["friends"] = self._build_friends()
        self.pages["settings"] = self._build_settings()

        self.show_page("home")
        self.refresh_installed()
        self.load_manifest()
        self.fetch_news()
        self.after(2000, self.check_updates)
        self.after(500, self.start_social)
        self._presence_started = False

    def check_updates(self):
        def worker():
            try:
                info = fetch_update_info()
            except Exception:
                return  # нет сети или сервер недоступен: молча пропускаем
            if info:
                self.after(0, lambda: self._offer_update(info))
        threading.Thread(target=worker, daemon=True).start()

    def _offer_update(self, info):
        notes = info.get("notes", "")
        text = f"Вышла новая версия лаунчера: {info['version']}\n\n{notes}\n\nОбновить сейчас?"
        if not messagebox.askyesno("Обновление Soup Client", text):
            return
        if not getattr(sys, "frozen", False):
            messagebox.showinfo("Обновление", "Обновление ставится только из собранного .exe.")
            return
        self.ver_status.configure(text="Скачиваю обновление...")
        self.show_page("versions")

        def worker():
            try:
                new_path = download_update(info)
                self.after(0, lambda: self._install_update(new_path))
            except Exception as e:
                self.after(0, lambda e=e: self.ver_status.configure(text=f"Обновление не скачалось: {e}"))
        threading.Thread(target=worker, daemon=True).start()

    def _install_update(self, new_path):
        apply_update(new_path)
        self.destroy()

    def _load_banner(self):
        path = ASSETS / BANNER_MC
        if not path.exists():
            return None
        try:
            return Image.open(path).convert("RGB")
        except OSError:
            return None

    # ---------- общие элементы ----------
    def _card(self, parent):
        return ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=18)

    def _header(self, parent, title, subtitle):
        ctk.CTkLabel(parent, text=title, text_color=CREAM,
                     font=ctk.CTkFont(size=26, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(parent, text=subtitle, text_color=TEXT_DIM).pack(anchor="w", pady=(0, 14))

    def _build_topbar(self):
        top = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=0, height=56)
        top.pack(fill="x")
        top.pack_propagate(False)

        left = ctk.CTkFrame(top, fg_color="transparent")
        left.pack(side="left", padx=18)
        ctk.CTkLabel(left, text="", image=self.logo_small).pack(side="left", padx=(0, 10))
        ctk.CTkLabel(left, text=APP_NAME, text_color=CREAM,
                     font=ctk.CTkFont(size=16, weight="bold")).pack(side="left")

        right = ctk.CTkFrame(top, fg_color="transparent")
        right.pack(side="right", padx=20)
        ctk.CTkLabel(right, text="● Лаунчер готов", text_color=HERB).pack(side="left",
                                                                         padx=(0, 18))
        self.top_nick = ctk.CTkLabel(right, text=f"Ник: {self.settings['nick']}",
                                     text_color=TEXT_DIM)
        self.top_nick.pack(side="left")

    def _build_sidebar(self, parent):
        side = ctk.CTkFrame(parent, width=190, corner_radius=0, fg_color=SIDEBAR)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        items = (("home", IMG_HOME, "Главная"), ("versions", IMG_VERSIONS, "Версии"),
                 ("mods", IMG_MODS, "Моды"), ("friends", None, "Друзья"),
                 ("settings", IMG_SETTINGS, "Настройки"))
        for key, icon, text in items:
            btn = ctk.CTkButton(side, text="  " + text, image=load_icon(icon, (22, 22)),
                                compound="left", anchor="w", width=166, height=46,
                                corner_radius=12, fg_color="transparent",
                                text_color=CREAM, hover_color=PANEL2,
                                font=ctk.CTkFont(size=14),
                                command=lambda k=key: self.show_page(k))
            btn.pack(pady=4, padx=12)
            self.nav_buttons[key] = btn

        ctk.CTkLabel(side, text=APP_VERSION, text_color=TEXT_DIM,
                     font=ctk.CTkFont(size=10)).pack(side="bottom", pady=14)

    def show_page(self, name):
        for key, page in self.pages.items():
            page.pack_forget()
            btn = self.nav_buttons[key]
            if key == name:
                btn.configure(fg_color="#3b2316", border_width=1, border_color=SOUP,
                              text_color=SOUP_LIGHT)
            else:
                btn.configure(fg_color="transparent", border_width=0, text_color=CREAM)
        self.pages[name].pack(fill="both", expand=True, padx=26, pady=20)
        if name == "mods" and not self.starter_loaded:
            self.load_starter()

    # ---------- страница «Главная» ----------
    def _build_home(self):
        page = ctk.CTkFrame(self.container, fg_color="transparent")

        self.hero = tk.Canvas(page, height=300, bg=BG, highlightthickness=0, bd=0)
        self.hero.pack(fill="x")
        self.hero.bind("<Configure>", self._draw_hero)

        head = ctk.CTkFrame(page, fg_color="transparent")
        head.pack(fill="x", pady=(18, 8))
        ctk.CTkLabel(head, text="Новости Minecraft", text_color=CREAM,
                     font=ctk.CTkFont(size=17, weight="bold")).pack(side="left")
        ctk.CTkButton(head, text="Обновить", width=120, height=30, fg_color=PANEL2,
                      hover_color=PANEL, text_color=CREAM,
                      command=self.fetch_news).pack(side="right")

        self.news_box = ctk.CTkScrollableFrame(page, fg_color=PANEL, corner_radius=18)
        self.news_box.pack(fill="both", expand=True)
        return page

    def _draw_hero(self, e=None):
        c = self.hero
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 50 or h < 50:
            return

        if self.banner_src is not None:
            self._banner_tk = ImageTk.PhotoImage(self.banner_src.resize((w, h), Image.LANCZOS))
            c.create_image(0, 0, anchor="nw", image=self._banner_tk)

        c.create_text(38, 38, anchor="nw", text=APP_NAME, fill="#120a07",
                      font=(FONT, 36, "bold"))
        c.create_text(36, 36, anchor="nw", text=APP_NAME, fill=CREAM,
                      font=(FONT, 36, "bold"))
        c.create_text(36, 100, anchor="nw", text="Лучший Minecraft лаунчер",
                      fill=CREAM, font=(FONT, 14))
        c.create_text(36, 122, anchor="nw", text="для комфортной игры",
                      fill=CREAM, font=(FONT, 14))

        self._pill(36, 166, 200, 52, "▶  " + self.play_text, SOUP, SOUP_HOVER, self.on_play)
        self._pill(246, 166, 52, 52, "▾", SOUP_DARK, SOUP_HOVER,
                   lambda: self.show_page("versions"))

        tag = f"  Версия: {self.selected}  " if self.selected else "  Сначала скачайте версию  "
        tid = c.create_text(w - 24, 24, anchor="ne", text=tag, fill=CREAM, font=(FONT, 11))
        x1, y1, x2, y2 = c.bbox(tid)
        rid = c.create_rectangle(x1 - 6, y1 - 4, x2 + 6, y2 + 4, fill=DARK_BTN, outline="")
        c.tag_lower(rid, tid)

        if self.status_text:
            c.create_text(36, 236, anchor="nw", text=self.status_text, fill=CREAM,
                          font=(FONT, 12))

    def _pill(self, x, y, w, h, text, color, hover, cmd):
        c = self.hero
        tag = f"pill{x}_{y}"
        shape = tag + "s"
        r = h // 2
        c.create_oval(x, y, x + h, y + h, fill=color, outline="", tags=(tag, shape))
        c.create_oval(x + w - h, y, x + w, y + h, fill=color, outline="", tags=(tag, shape))
        c.create_rectangle(x + r, y, x + w - r, y + h, fill=color, outline="",
                           tags=(tag, shape))
        c.create_text(x + w / 2, y + h / 2, text=text, fill=CREAM,
                      font=(FONT, 15, "bold"), tags=(tag,))
        c.tag_bind(tag, "<Button-1>", lambda e: cmd())
        c.tag_bind(tag, "<Enter>", lambda e: (c.itemconfig(shape, fill=hover),
                                              c.config(cursor="hand2")))
        c.tag_bind(tag, "<Leave>", lambda e: (c.itemconfig(shape, fill=color),
                                              c.config(cursor="")))

    def _set_play(self, text, enabled):
        self.play_text = text
        self.play_enabled = enabled
        self._draw_hero()

    def _set_home_status(self, text):
        self.status_text = text
        self._draw_hero()

    def _update_home(self):
        self._draw_hero()

    def fetch_news(self):
        def worker():
            try:
                r = requests.get(NEWS_URL, headers=HEADERS, timeout=15)
                r.raise_for_status()
                root = ET.fromstring(r.content)
                items = []
                for it in root.iter("item"):
                    title = (it.findtext("title") or "").strip()
                    link = (it.findtext("link") or "").strip()
                    desc = html.unescape(it.findtext("description") or "")
                    desc = re.sub(r"<[^>]+>", "", desc).strip()
                    date = (it.findtext("pubDate") or "")[:16]
                    items.append((title, link, desc[:140], date))
                self.after(0, lambda: self._show_news(items[:6]))
            except Exception as e:
                self.after(0, lambda e=e: self._news_msg(f"Новости не загрузились: {e}"))

        self._news_msg("Загрузка новостей...")
        threading.Thread(target=worker, daemon=True).start()

    def _news_msg(self, text):
        for w in self.news_box.winfo_children():
            w.destroy()
        ctk.CTkLabel(self.news_box, text=text, text_color=TEXT_DIM,
                     wraplength=640).pack(pady=40)

    def _show_news(self, items):
        for w in self.news_box.winfo_children():
            w.destroy()
        if not items:
            self._news_msg("Новостей пока нет")
            return
        for i, (title, link, desc, date) in enumerate(items):
            card = ctk.CTkFrame(self.news_box, fg_color=PANEL2, corner_radius=14)
            card.pack(fill="x", padx=10, pady=6)
            make_tile(card, "N", 52, TILE_COLORS[i % len(TILE_COLORS)],
                      IMG_NEWS).pack(side="left", padx=14, pady=12)
            text_col = ctk.CTkFrame(card, fg_color="transparent")
            text_col.pack(side="left", fill="x", expand=True, pady=10)
            ctk.CTkLabel(text_col, text=title, text_color=CREAM, wraplength=560,
                         justify="left", anchor="w",
                         font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w")
            ctk.CTkLabel(text_col, text=f"{date}   {desc}", text_color=TEXT_DIM,
                         wraplength=560, justify="left", anchor="w").pack(anchor="w")
            if link:
                ctk.CTkButton(card, text="›", width=36, height=36, corner_radius=18,
                              fg_color=DARK_BTN, hover_color=SOUP_HOVER, text_color=CREAM,
                              font=ctk.CTkFont(size=18),
                              command=lambda l=link: webbrowser.open(l)).pack(side="right",
                                                                              padx=14)

    # ---------- страница «Версии» ----------
    def _build_versions(self):
        page = ctk.CTkFrame(self.container, fg_color="transparent")
        self._header(page, "Версии", "Установленные версии и загрузка новых из официального списка")

        # ---- блок Minecraft ----
        self.mc_block = ctk.CTkFrame(page, fg_color="transparent")
        ctk.CTkLabel(self.mc_block, text="Установленные версии", text_color=CREAM,
                     font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w", pady=(0, 6))
        self.installed_frame = ctk.CTkScrollableFrame(self.mc_block, fg_color=PANEL, corner_radius=18)
        self.installed_frame.pack(fill="both", expand=True)

        dl = self._card(self.mc_block)
        dl.pack(fill="x", pady=(14, 0))

        row1 = ctk.CTkFrame(dl, fg_color="transparent")
        row1.pack(fill="x", padx=18, pady=(14, 6))
        ctk.CTkLabel(row1, text="⬇  Скачать версию", text_color=CREAM,
                     font=ctk.CTkFont(size=14, weight="bold")).pack(side="left", padx=(0, 14))

        self.loader_pick = ctk.CTkComboBox(row1, values=["Vanilla", "Fabric"], width=130,
                                           height=38, button_color=SOUP,
                                           button_hover_color=SOUP_HOVER,
                                           command=lambda _: self.load_manifest())
        self.loader_pick.set("Vanilla")
        self.loader_pick.pack(side="left", padx=(0, 10))

        self.dl_box = ctk.CTkComboBox(row1, values=["Загрузка списка..."], height=38,
                                      width=200, button_color=SOUP,
                                      button_hover_color=SOUP_HOVER)
        self.dl_box.pack(side="left", padx=(0, 10))

        self.show_snap = tk.BooleanVar(value=False)
        self.snap_cb = ctk.CTkCheckBox(row1, text="Снапшоты", variable=self.show_snap,
                                       command=self.load_manifest, fg_color=SOUP,
                                       hover_color=SOUP_HOVER)
        self.snap_cb.pack(side="left", padx=12)

        self.dl_btn = ctk.CTkButton(row1, text="  Скачать", width=170, height=40,
                                    fg_color=SOUP, hover_color=SOUP_HOVER,
                                    image=load_icon(IMG_DOWNLOAD, (18, 18)),
                                    command=self.on_download)
        self.dl_btn.pack(side="right")

        self.progress = ctk.CTkProgressBar(dl, progress_color=SOUP)
        self.progress.set(0)
        self.progress.pack(fill="x", padx=18, pady=(0, 6))

        self.ver_status = ctk.CTkLabel(dl, text="", text_color=TEXT_DIM)
        self.ver_status.pack(anchor="w", padx=18, pady=(0, 12))

        self.mc_block.pack(fill="both", expand=True)
        return page

    def refresh_installed(self):
        try:
            self.installed = [v["id"] for v in mll.utils.get_installed_versions(str(MC_DIR))]
        except Exception as e:
            self.installed = []
            self.ver_status.configure(text=f"Ошибка чтения папки: {e}")

        if self.selected not in self.installed:
            saved = self.settings.get("selected_version", "")
            if saved in self.installed:
                self.selected = saved
            else:
                self.selected = self.installed[0] if self.installed else None
        self._render_installed()
        self._update_home()

    def _render_installed(self):
        for w in self.installed_frame.winfo_children():
            w.destroy()
        if not self.installed:
            ctk.CTkLabel(self.installed_frame,
                         text="Пока ничего не скачано. Выберите версию снизу и нажмите «Скачать».",
                         text_color=TEXT_DIM, wraplength=600).pack(pady=30)
            return

        for v in self.installed:
            row = ctk.CTkFrame(self.installed_frame, fg_color=PANEL2, corner_radius=14)
            row.pack(fill="x", padx=8, pady=5)

            cb = ctk.CTkCheckBox(row, text="", width=24, fg_color=SOUP,
                                 hover_color=SOUP_HOVER,
                                 command=lambda x=v: self.select_version(x))
            if v == self.selected:
                cb.select()
            cb.pack(side="left", padx=(16, 10), pady=14)

            make_tile(row, "⛏", 40, TILE_COLORS[0], IMG_VERSION_TILE).pack(
                side="left", padx=(0, 12), pady=10)
            ctk.CTkLabel(row, text=v, text_color=CREAM,
                         font=ctk.CTkFont(size=15, weight="bold")).pack(side="left")
            if v == self.selected:
                ctk.CTkLabel(row, text=" Текущая ", text_color=CREAM, fg_color=SOUP,
                             corner_radius=6, font=ctk.CTkFont(size=11)).pack(side="left",
                                                                             padx=12)

            ctk.CTkButton(row, text="▶ Играть", width=130, height=36, fg_color=SOUP,
                          hover_color=SOUP_HOVER,
                          command=lambda x=v: self.select_and_play(x)).pack(side="right",
                                                                           padx=16)
            ctk.CTkButton(row, text="⚙", width=38, height=36, fg_color=DARK_BTN,
                          hover_color=PANEL, text_color=CREAM,
                          command=lambda x=v: self.open_version_folder(x)).pack(side="right",
                                                                               padx=(0, 8))

    def open_version_folder(self, version):
        path = VERSIONS_DIR / version
        if path.exists():
            os.startfile(path)
        else:
            self.ver_status.configure(text=f"Папка не найдена: {path}")

    def _remember_version(self, version):
        self.selected = version
        self.settings["selected_version"] = version
        persist_settings(self.settings)

    def select_version(self, version):
        self._remember_version(version)
        self._render_installed()
        self._update_home()
        self.show_page("home")

    def select_and_play(self, version):
        self._remember_version(version)
        self._render_installed()
        self._update_home()
        self.on_play()

    def load_manifest(self):
        snap = self.show_snap.get()
        fabric = self.loader_pick.get() == "Fabric"

        def worker():
            try:
                if fabric:
                    # Fabric: список версий игры, для которых есть загрузчик
                    r = requests.get(f"{FABRIC_META}/versions/game", headers=HEADERS, timeout=15)
                    r.raise_for_status()
                    ids = [v["version"] for v in r.json()
                           if snap or v.get("stable")]
                else:
                    allv = mll.utils.get_version_list()
                    wanted = {"release", "snapshot"} if snap else {"release"}
                    ids = [v["id"] for v in allv if v["type"] in wanted]
                self.after(0, lambda: self._set_dl_list(ids))
            except Exception as e:
                self.after(0, lambda e=e: self.ver_status.configure(
                    text=f"Не удалось получить список: {e}"))

        threading.Thread(target=worker, daemon=True).start()

    def _set_dl_list(self, ids):
        if ids:
            self.dl_box.configure(values=ids)
            self.dl_box.set(ids[0])

    def on_download(self):
        version = self.dl_box.get()
        if self.busy or not version or version.startswith("Загрузка"):
            return
        fabric = self.loader_pick.get() == "Fabric"
        self.busy = True
        self.dl_btn.configure(state="disabled", text="Качается...")
        threading.Thread(target=self._download, args=(version, fabric), daemon=True).start()

    def _download(self, version, fabric):
        prog = {"max": 1}
        cb = {
            "setStatus": lambda t: self.after(0, lambda: self.ver_status.configure(text=t)),
            "setMax": lambda m: prog.update(max=max(m, 1)),
            "setProgress": lambda val: self.after(
                0, lambda: self.progress.set(min(val / prog["max"], 1))),
        }
        try:
            if fabric:
                # Берём последний стабильный загрузчик Fabric для этой версии игры
                r = requests.get(f"{FABRIC_META}/versions/loader/{version}",
                                 headers=HEADERS, timeout=15)
                r.raise_for_status()
                loaders = r.json()
                if not loaders:
                    raise RuntimeError(f"Fabric для {version} не найден")
                loader_ver = loaders[0]["loader"]["version"]
                self.after(0, lambda: self.ver_status.configure(
                    text=f"Установка Fabric {loader_ver} для {version}..."))
                mll.fabric.install_fabric(version, str(MC_DIR),
                                          loader_version=loader_ver, callback=cb)
                installed_id = f"fabric-loader-{loader_ver}-{version}"
            else:
                self.after(0, lambda: self.ver_status.configure(
                    text=f"Скачивание {version}..."))
                mll.install.install_minecraft_version(version, str(MC_DIR), callback=cb)
                installed_id = version

            status = f"Установлено: {installed_id}"
            if fabric and version == SOUP_MOD_TARGET:
                if SOUP_MOD_JAR.exists():
                    dest = MODS_DIR / SOUP_MOD_JAR.name
                    shutil.copy2(SOUP_MOD_JAR, dest)
                    self.settings["installed_mods"]["soup-mod"] = dest.name
                    persist_settings(self.settings)
                    status += " · Soup Mod добавлен в моды"
                else:
                    status += " · файл Soup Mod не найден в assets\\mods"
            self.after(0, lambda: self.ver_status.configure(text=status))
            self.after(0, self.refresh_installed)
        except Exception as e:
            self.after(0, lambda e=e: self.ver_status.configure(text=f"Ошибка: {e}"))
        finally:
            self.after(0, self._reset_busy_download)

    def _reset_busy_download(self):
        self.busy = False
        self.dl_btn.configure(state="normal", text="  Скачать")
        self.progress.set(0)

    # ---------- запуск ----------
    def build_options(self):
        s = self.settings
        opts = {
            "username": s["nick"] or "Steve",
            "uuid": uuid.uuid4().hex,
            "token": "",
            "jvmArguments": [f"-Xmx{int(s['ram'])}G"],
        }
        if s["jvm_args"].strip():
            opts["jvmArguments"] += s["jvm_args"].split()
        if s["java_path"].strip():
            opts["executablePath"] = s["java_path"].strip()
        if s["custom_res"]:
            opts["customResolution"] = True
            opts["resolutionWidth"] = str(s["width"])
            opts["resolutionHeight"] = str(s["height"])
        if s["demo"]:
            opts["demo"] = True
        return opts

    def _ensure_soup_mod(self):
        if not SOUP_MOD_JAR.exists():
            return
        dest = MODS_DIR / SOUP_MOD_JAR.name
        if not dest.exists():
            shutil.copy2(SOUP_MOD_JAR, dest)
        self.settings["installed_mods"]["soup-mod"] = dest.name
        persist_settings(self.settings)

    def on_play(self):
        if self.game_proc is not None and self.game_proc.poll() is None:
            self._set_home_status("Игра уже запущена")
            return
        if self.selected and self.selected.startswith("fabric-loader-") \
                and self.selected.endswith("-" + SOUP_MOD_TARGET):
            self._ensure_soup_mod()
        if self.busy or not self.play_enabled:
            return
        if not self.selected:
            self.show_page("versions")
            return
        self.busy = True
        self._set_play("Варится...", False)
        threading.Thread(target=self._launch, args=(self.selected,), daemon=True).start()

    def _launch(self, version):
        try:
            cmd = mll.command.get_minecraft_command(version, str(MC_DIR), self.build_options())
            proc = subprocess.Popen(cmd, cwd=str(MC_DIR))
        except Exception as e:
            self.after(0, lambda e=e: self._set_home_status(f"Пригорело: {e}"))
            self.after(0, self._reset_play)
            return
        self.game_proc = proc
        self.busy = False
        self.after(0, lambda: self._set_play("Запущено", False))
        self.after(0, lambda: self._set_home_status("Игра запущена ✓"))
        if self.settings["close_on_launch"]:
            self.after(1500, self.destroy)
            return
        proc.wait()
        self.after(0, self._game_closed)

    def _game_closed(self):
        self.game_proc = None
        self._set_home_status("Игра закрыта")
        self._set_play("Играть", True)

    def _reset_play(self):
        self.busy = False
        self._set_play("Играть", True)

    # ---------- страница «Друзья» ----------
    def _build_friends(self):
        page = ctk.CTkFrame(self.container, fg_color="transparent")
        self._header(page, "Друзья", "Кто в сети и на каком сервере играет")

        me = self._card(page)
        me.pack(fill="x")
        mrow = ctk.CTkFrame(me, fg_color="transparent")
        mrow.pack(fill="x", padx=18, pady=16)
        self.my_code_lbl = ctk.CTkLabel(mrow, text="Ваш код: загрузка...", text_color=CREAM,
                                        font=ctk.CTkFont(size=15, weight="bold"))
        self.my_code_lbl.pack(side="left")
        ctk.CTkButton(mrow, text="Копировать", width=130, height=36, fg_color=DARK_BTN,
                      hover_color=PANEL, text_color=CREAM,
                      command=self.copy_my_code).pack(side="right")

        add = self._card(page)
        add.pack(fill="x", pady=(14, 0))
        arow = ctk.CTkFrame(add, fg_color="transparent")
        arow.pack(fill="x", padx=18, pady=14)
        self.add_entry = ctk.CTkEntry(arow, height=40, placeholder_text="Код друга, например SOUP-4F2K",
                                      fg_color=PANEL2, border_color=PANEL2)
        self.add_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkButton(arow, text="Добавить", width=140, height=40, fg_color=SOUP,
                      hover_color=SOUP_HOVER, command=self.friend_request).pack(side="left")

        self.friends_status = ctk.CTkLabel(page, text="", text_color=TEXT_DIM)
        self.friends_status.pack(anchor="w", pady=(12, 4), padx=4)
        self.friends_list = ctk.CTkScrollableFrame(page, fg_color=PANEL, corner_radius=18)
        self.friends_list.pack(fill="both", expand=True)
        return page

    def copy_my_code(self):
        code = self.settings.get("code", "")
        if code:
            self.clipboard_clear()
            self.clipboard_append(code)
            self.friends_status.configure(text="Код скопирован")

    def start_social(self):
        def worker():
            try:
                if not self.settings.get("token"):
                    data = api_call("POST", "/api/register", payload={"nick": self.settings["nick"]})
                    self.settings["token"] = data["token"]
                    self.settings["code"] = data["code"]
                    persist_settings(self.settings)
                self.after(0, self._social_ready)
            except Exception as e:
                self.after(0, lambda e=e: self.friends_status.configure(
                    text=f"Сервер друзей недоступен: {e}"))
        threading.Thread(target=worker, daemon=True).start()

    def _social_ready(self):
        self.my_code_lbl.configure(text=f"Ваш код: {self.settings.get('code', '')}")
        if not self._presence_started:
            self._presence_started = True
            self._presence_loop()
        self.refresh_friends()
        self.after(30000, self._friends_tick)

    def _friends_tick(self):
        self.refresh_friends()
        self.after(30000, self._friends_tick)

    def _presence_loop(self):
        def worker():
            while True:
                playing = self.game_proc is not None and self.game_proc.poll() is None
                try:
                    api_call("POST", "/api/presence", token=self.settings["token"],
                             payload={"status": "playing" if playing else "online"})
                except Exception:
                    pass
                time.sleep(60)
        threading.Thread(target=worker, daemon=True).start()

    def refresh_friends(self):
        if not self.settings.get("token"):
            return
        def worker():
            try:
                data = api_call("GET", "/api/friends", token=self.settings["token"])
                self.after(0, lambda: self._render_friends(data))
            except Exception as e:
                self.after(0, lambda e=e: self.friends_status.configure(text=f"Не обновилось: {e}"))
        threading.Thread(target=worker, daemon=True).start()

    def _render_friends(self, data):
        for w in self.friends_list.winfo_children():
            w.destroy()
        friends = data.get("friends", [])
        online = sum(1 for f in friends if f["status"] != "offline")
        self.friends_status.configure(text=f"В сети: {online} из {len(friends)}", text_color=TEXT_DIM)

        for inc in data.get("incoming", []):
            self._friend_row(inc["nick"], "хочет добавить вас в друзья", [
                ("Принять", SOUP, lambda c=inc["code"]: self._friend_action(
                    "/api/friends/accept", c, "Друг добавлен")),
                ("Отклонить", DARK_BTN, lambda c=inc["code"]: self._friend_action(
                    "/api/friends/remove", c, "Заявка отклонена")),
            ], HERB)
        for out in data.get("outgoing", []):
            self._friend_row(out["nick"], "заявка отправлена", [
                ("Отменить", DARK_BTN, lambda c=out["code"]: self._friend_action(
                    "/api/friends/remove", c, "Заявка отменена")),
            ], TEXT_DIM)
        for f in friends:
            if f["status"] == "playing":
                text = f"играет на {f['server']}" if f.get("server") else "играет"
                color = HERB
            elif f["status"] == "online":
                text, color = "в лаунчере", SOUP_LIGHT
            else:
                text, color = "не в сети", TEXT_DIM
            self._friend_row(f["nick"], text, [
                ("Удалить", DARK_BTN, lambda c=f["code"]: self._friend_action(
                    "/api/friends/remove", c, "Друг удалён")),
            ], color)
        if not friends and not data.get("incoming") and not data.get("outgoing"):
            ctk.CTkLabel(self.friends_list, text="Пока никого. Отправь свой код другу.",
                         text_color=TEXT_DIM).pack(pady=30)

    def _friend_row(self, nick, text, buttons, color):
        row = ctk.CTkFrame(self.friends_list, fg_color=PANEL2, corner_radius=14)
        row.pack(fill="x", padx=8, pady=5)
        info = ctk.CTkFrame(row, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True, padx=16, pady=12)
        ctk.CTkLabel(info, text=nick, text_color=CREAM,
                     font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w")
        ctk.CTkLabel(info, text=text, text_color=color).pack(anchor="w")
        for label, fg, cmd in reversed(buttons):
            ctk.CTkButton(row, text=label, width=110, height=34, fg_color=fg,
                          hover_color=PANEL, text_color=CREAM,
                          command=cmd).pack(side="right", padx=(0, 10))

    def friend_request(self):
        code = self.add_entry.get().strip().upper()
        if code:
            self._friend_action("/api/friends/request", code, "Заявка отправлена")
            self.add_entry.delete(0, "end")

    def _friend_action(self, path, code, ok_text):
        def worker():
            try:
                api_call("POST", path, token=self.settings["token"], payload={"code": code})
                self.after(0, lambda: self.friends_status.configure(text=ok_text, text_color=HERB))
                self.after(0, self.refresh_friends)
            except Exception as e:
                self.after(0, lambda e=e: self.friends_status.configure(text=f"Ошибка: {e}", text_color=ERR))
        threading.Thread(target=worker, daemon=True).start()

    # ---------- страница «Моды» ----------
    def _build_mods(self):
        page = ctk.CTkFrame(self.container, fg_color="transparent")
        self._header(page, "Моды", "Поиск на Modrinth. Файлы сохраняются в .minecraft\\mods")

        bar = self._card(page)
        bar.pack(fill="x")
        inner = ctk.CTkFrame(bar, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=14)

        self.mod_query = ctk.CTkEntry(inner, placeholder_text="Например: sodium, jei, lithium",
                                      height=44, fg_color=PANEL2, border_color=PANEL2)
        self.mod_query.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.mod_query.bind("<Return>", lambda e: self.search_mods())

        self.loader_box = ctk.CTkComboBox(inner, values=["fabric", "forge", "neoforge", "quilt"],
                                          width=130, height=44, button_color=SOUP,
                                          button_hover_color=SOUP_HOVER)
        self.loader_box.set("fabric")
        self.loader_box.pack(side="left", padx=(0, 10))

        self.mc_ver = ctk.CTkEntry(inner, width=110, height=44, placeholder_text="1.21.1",
                                   fg_color=PANEL2, border_color=PANEL2)
        self.mc_ver.insert(0, "1.21.1")
        self.mc_ver.pack(side="left", padx=(0, 10))

        ctk.CTkButton(inner, text="Найти", width=130, height=44, fg_color=SOUP,
                      hover_color=SOUP_HOVER, command=self.search_mods).pack(side="left")

        self.mod_status = ctk.CTkLabel(page, text="", text_color=TEXT_DIM)
        self.mod_status.pack(anchor="w", pady=(12, 4), padx=4)

        self.results = ctk.CTkScrollableFrame(page, fg_color="transparent")
        self.results.pack(fill="both", expand=True)
        self.results.grid_columnconfigure(0, weight=1, uniform="col")
        self.results.grid_columnconfigure(1, weight=1, uniform="col")
        return page

    def _mod_msg(self, text):
        self.after(0, lambda: self.mod_status.configure(text=text))

    def _clear_results(self):
        for w in self.results.winfo_children():
            w.destroy()

    def load_starter(self):
        self.starter_loaded = True
        self.mod_status.configure(text="Подборка для Fabric")
        self._clear_results()
        gv = self.mc_ver.get().strip() or "1.21.1"
        for i, (slug, title, note) in enumerate(STARTER_MODS):
            hit = {"title": title, "description": f"{note} для Fabric",
                   "downloads": None, "follows": None,
                   "project_id": slug, "categories": [note]}
            self._mod_card(i, hit, STARTER_LOADER, gv)

    def search_mods(self):
        q = self.mod_query.get().strip()
        if not q:
            self.mod_status.configure(text="Введите название мода")
            return
        loader = self.loader_box.get()
        gv = self.mc_ver.get().strip() or "1.21.1"
        self._clear_results()
        self.mod_status.configure(text="Ищу...")
        threading.Thread(target=self._search_worker, args=(q, loader, gv), daemon=True).start()

    def _search_worker(self, q, loader, gv):
        try:
            facets = [["project_type:mod"], [f"categories:{loader}"], [f"versions:{gv}"]]
            r = requests.get(f"{API}/search",
                             params={"query": q, "facets": json.dumps(facets), "limit": 20},
                             headers=HEADERS, timeout=15)
            r.raise_for_status()
            hits = r.json()["hits"]
            self.after(0, lambda: self._show_results(hits, loader, gv))
        except Exception as e:
            self._mod_msg(f"Ошибка поиска: {e}")

    def _show_results(self, hits, loader, gv):
        if hits:
            self.mod_status.configure(text=f"Найдено: {len(hits)}")
        else:
            self.mod_status.configure(text="Ничего не найдено. Проверьте версию и загрузчик.")
        for i, hit in enumerate(hits):
            self._mod_card(i, hit, loader, gv)

    def _mod_icon_name(self, categories):
        for c in categories or []:
            key = str(c).lower()
            if key in MOD_ICONS:
                return MOD_ICONS[key]
        return MOD_ICON_DEFAULT

    def _mod_card(self, idx, hit, loader, gv):
        card = ctk.CTkFrame(self.results, fg_color=PANEL, corner_radius=16)
        card.grid(row=idx // 2, column=idx % 2, padx=8, pady=8, sticky="nsew")

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(16, 6))
        title = hit.get("title", "мод")
        cats = hit.get("categories") or []
        make_tile(top, title[:1].upper() or "M", 52,
                  TILE_COLORS[idx % len(TILE_COLORS)],
                  self._mod_icon_name(cats)).pack(side="left")

        info = ctk.CTkFrame(top, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True, padx=12)
        ctk.CTkLabel(info, text=title, text_color=CREAM,
                     font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w")
        tag = cats[0] if cats else "мод"
        ctk.CTkLabel(info, text=f" {tag} ", text_color=SOUP_LIGHT, fg_color=TAG_BG,
                     corner_radius=6, font=ctk.CTkFont(size=11)).pack(anchor="w", pady=(4, 0))

        ctk.CTkLabel(card, text=hit.get("description", "")[:130], text_color=TEXT_DIM,
                     wraplength=380, justify="left", anchor="w").pack(fill="x", padx=16)

        if hit.get("downloads") is not None:
            stats = f"⬇ {fmt_num(hit['downloads'])}    ♥ {fmt_num(hit.get('follows', 0))}"
        else:
            stats = "Подборка для старта"
        ctk.CTkLabel(card, text=stats, text_color=TEXT_DIM,
                     font=ctk.CTkFont(size=12)).pack(anchor="w", padx=16, pady=(8, 10))

        btn = ctk.CTkButton(card, text="  Скачать", height=38, fg_color=SOUP,
                            hover_color=SOUP_HOVER,
                            image=load_icon(IMG_DOWNLOAD, (16, 16)))
        pid = hit["project_id"]
        rec = self.settings["installed_mods"].get(pid)
        if rec and (MODS_DIR / rec).exists():
            btn.configure(text="Установлено ✓", fg_color=HERB, state="disabled")
        btn.configure(command=lambda p=pid, b=btn: self.install_mod(p, loader, gv, b))
        btn.pack(fill="x", padx=16, pady=(0, 16))

    def install_mod(self, project_id, loader, gv, btn):
        btn.configure(state="disabled", text="...")
        threading.Thread(target=self._install_worker,
                         args=(project_id, loader, gv, btn), daemon=True).start()

    def _install_worker(self, project_id, loader, gv, btn):
        try:
            r = requests.get(f"{API}/project/{project_id}/version",
                             params={"loaders": json.dumps([loader]),
                                     "game_versions": json.dumps([gv])},
                             headers=HEADERS, timeout=15)
            r.raise_for_status()
            versions = r.json()
            if not versions:
                raise RuntimeError("нет файла для этой версии и загрузчика")

            files = versions[0]["files"]
            f = next((x for x in files if x.get("primary")), files[0])
            self._mod_msg(f"Скачиваю {f['filename']}...")

            dest = MODS_DIR / f["filename"]
            with requests.get(f["url"], headers=HEADERS, stream=True, timeout=60) as d:
                d.raise_for_status()
                with open(dest, "wb") as out:
                    for chunk in d.iter_content(65536):
                        out.write(chunk)

            self.settings["installed_mods"][project_id] = f["filename"]
            persist_settings(self.settings)
            self._mod_msg(f"Скачано: {f['filename']}")
            self.after(0, lambda: btn.configure(text="Готово ✓", fg_color=HERB,
                                                state="disabled"))
        except Exception as e:
            self._mod_msg(f"Ошибка: {e}")
            self.after(0, lambda: btn.configure(text="Повторить", state="normal"))

    # ---------- страница «Настройки» ----------
    def _row(self, parent, icon, label):
        frame = ctk.CTkFrame(parent, fg_color=PANEL2, corner_radius=14)
        frame.pack(fill="x", padx=10, pady=6)
        ctk.CTkLabel(frame, text=f"{icon}  {label}", text_color=CREAM,
                     font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=16,
                                                                   pady=(12, 6))
        return frame

    def _build_settings(self):
        s = self.settings
        page = ctk.CTkFrame(self.container, fg_color="transparent")
        self._header(page, "Настройки", f"Сохраняются в {SETTINGS_FILE}")

        card = self._card(page)
        card.pack(fill="both", expand=True)
        scroll = ctk.CTkScrollableFrame(card, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=8, pady=8)

        f = self._row(scroll, "👤", "Никнейм")
        self.e_nick = ctk.CTkEntry(f, height=40, placeholder_text="Steve",
                                   fg_color=DARK_BTN, border_color=DARK_BTN)
        self.e_nick.insert(0, s["nick"])
        self.e_nick.pack(fill="x", padx=16, pady=(0, 12))

        f = self._row(scroll, "🎨", "Скин (PNG 64×64 или 64×32)")
        srow = ctk.CTkFrame(f, fg_color="transparent")
        srow.pack(fill="x", padx=16, pady=(0, 12))
        self.skin_label = ctk.CTkLabel(srow, text="", width=112, height=112)
        self.skin_label.pack(side="left")
        ctk.CTkButton(srow, text="Загрузить скин", width=170, height=40, fg_color=SOUP,
                      hover_color=SOUP_HOVER, command=self.pick_skin).pack(side="left", padx=14)
        self.skin_status = ctk.CTkLabel(srow, text="", text_color=TEXT_DIM)
        self.skin_status.pack(side="left")
        self.refresh_skin_preview()

        f = self._row(scroll, "🧠", "Оперативная память")
        row = ctk.CTkFrame(f, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(0, 12))
        self.ram_slider = ctk.CTkSlider(
            row, from_=2, to=16, number_of_steps=14, progress_color=SOUP,
            button_color=SOUP, button_hover_color=SOUP_HOVER,
            command=lambda v: self.ram_label.configure(text=f"{int(v)} ГБ"))
        self.ram_slider.set(s["ram"])
        self.ram_slider.pack(side="left", fill="x", expand=True)
        self.ram_label = ctk.CTkLabel(row, text=f"{s['ram']} ГБ", width=60, text_color=CREAM,
                                      font=ctk.CTkFont(size=14, weight="bold"))
        self.ram_label.pack(side="left", padx=14)

        f = self._row(scroll, "☕", "Путь к Java (пусто = определить автоматически)")
        jrow = ctk.CTkFrame(f, fg_color="transparent")
        jrow.pack(fill="x", padx=16, pady=(0, 12))
        self.e_java = ctk.CTkEntry(jrow, height=40, fg_color=DARK_BTN, border_color=DARK_BTN)
        self.e_java.insert(0, s["java_path"])
        self.e_java.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(jrow, text="📁", width=44, height=40, fg_color=DARK_BTN,
                      hover_color=PANEL, command=self.pick_java).pack(side="left")

        f = self._row(scroll, "⚙", "Доп. аргументы JVM (через пробел)")
        self.e_jvm = ctk.CTkEntry(f, height=40, fg_color=DARK_BTN, border_color=DARK_BTN,
                                  placeholder_text="-XX:+UseG1GC -XX:MaxGCPauseMillis=50")
        self.e_jvm.insert(0, s["jvm_args"])
        self.e_jvm.pack(fill="x", padx=16, pady=(0, 12))

        f = self._row(scroll, "🖥", "Разрешение окна")
        rrow = ctk.CTkFrame(f, fg_color="transparent")
        rrow.pack(fill="x", padx=16, pady=(0, 12))
        self.e_w = ctk.CTkEntry(rrow, width=100, height=40, fg_color=DARK_BTN, border_color=DARK_BTN)
        self.e_w.insert(0, str(s["width"]))
        self.e_w.pack(side="left")
        ctk.CTkLabel(rrow, text="×", text_color=TEXT_DIM).pack(side="left", padx=8)
        self.e_h = ctk.CTkEntry(rrow, width=100, height=40, fg_color=DARK_BTN, border_color=DARK_BTN)
        self.e_h.insert(0, str(s["height"]))
        self.e_h.pack(side="left")
        self.v_custom_res = tk.BooleanVar(value=s["custom_res"])
        ctk.CTkCheckBox(rrow, text="Использовать своё", variable=self.v_custom_res,
                        fg_color=SOUP, hover_color=SOUP_HOVER).pack(side="left", padx=18)

        f = self._row(scroll, "🎮", "Поведение")
        self.v_close = tk.BooleanVar(value=s["close_on_launch"])
        self.v_demo = tk.BooleanVar(value=s["demo"])
        ctk.CTkCheckBox(f, text="Закрывать лаунчер после запуска игры", variable=self.v_close,
                        fg_color=SOUP, hover_color=SOUP_HOVER).pack(anchor="w", padx=16,
                                                                    pady=4)
        ctk.CTkCheckBox(f, text="Демо-режим Minecraft", variable=self.v_demo,
                        fg_color=SOUP, hover_color=SOUP_HOVER).pack(anchor="w", padx=16,
                                                                    pady=(4, 12))

        btns = ctk.CTkFrame(scroll, fg_color="transparent")
        btns.pack(fill="x", padx=12, pady=14)
        ctk.CTkButton(btns, text="Сохранить", width=170, height=42, fg_color=SOUP,
                      hover_color=SOUP_HOVER, command=self.save_settings).pack(side="left")
        ctk.CTkButton(btns, text="Открыть .minecraft", width=190, height=42,
                      fg_color="transparent", border_width=1, border_color=SOUP,
                      text_color=SOUP, hover_color=PANEL2,
                      command=lambda: os.startfile(MC_DIR)).pack(side="left", padx=12)
        self.settings_status = ctk.CTkLabel(btns, text="", text_color=HERB)
        self.settings_status.pack(side="left", padx=10)
        return page

    def _card(self, parent):
        return ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=18)

    def refresh_skin_preview(self):
        path = self.settings.get("skin_path", "")
        self._skin_img = None
        if path and Path(path).exists():
            try:
                img = Image.open(path).convert("RGBA")
                face = img.crop((8, 8, 16, 16)).resize((112, 112), Image.NEAREST)
                self._skin_img = ctk.CTkImage(face, size=(112, 112))
                self.skin_label.configure(image=self._skin_img, text="")
                self.skin_status.configure(text=f"Скин: {Path(path).name}", text_color=TEXT_DIM)
                return
            except OSError:
                pass
        self.skin_label.configure(image=None, text="Нет скина")
        self.skin_status.configure(text="", text_color=TEXT_DIM)

    def pick_skin(self):
        path = filedialog.askopenfilename(title="Выберите скин",
                                          filetypes=[("PNG", "*.png")])
        if not path:
            return
        try:
            img = Image.open(path)
            if img.size not in ((64, 64), (64, 32)):
                self.skin_status.configure(
                    text=f"Размер {img.size[0]}×{img.size[1]}, нужен 64×64 или 64×32", text_color=ERR)
                return
            SKIN_DIR.mkdir(parents=True, exist_ok=True)
            dest = SKIN_DIR / "skin.png"
            img.convert("RGBA").save(dest)
        except OSError as e:
            self.skin_status.configure(text=f"Не загрузилось: {e}", text_color=ERR)
            return
        self.settings["skin_path"] = str(dest)
        persist_settings(self.settings)
        self.refresh_skin_preview()

    def pick_java(self):
        path = filedialog.askopenfilename(
            title="Выберите java.exe",
            filetypes=[("Java", "java.exe javaw.exe"), ("Все файлы", "*.*")])
        if path:
            self.e_java.delete(0, "end")
            self.e_java.insert(0, path)

    @staticmethod
    def _to_int(text, default):
        try:
            return int(text)
        except ValueError:
            return default

    def save_settings(self):
        s = self.settings
        s["nick"] = self.e_nick.get().strip() or "Steve"
        s["ram"] = int(self.ram_slider.get())
        s["java_path"] = self.e_java.get().strip()
        s["jvm_args"] = self.e_jvm.get().strip()
        s["width"] = self._to_int(self.e_w.get(), 854)
        s["height"] = self._to_int(self.e_h.get(), 480)
        s["custom_res"] = bool(self.v_custom_res.get())
        s["close_on_launch"] = bool(self.v_close.get())
        s["demo"] = bool(self.v_demo.get())
        try:
            SETTINGS_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
            self.top_nick.configure(text=f"Ник: {s['nick']}")
            self.settings_status.configure(text="Сохранено ✓", text_color=HERB)
        except OSError as e:
            self.settings_status.configure(text=f"Не сохранилось: {e}", text_color=ERR)


if __name__ == "__main__":
    SoupClient().mainloop()