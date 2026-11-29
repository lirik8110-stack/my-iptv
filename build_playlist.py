#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import json
import os
import re
import ssl
import sys
import time
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.environ.get("M3U_CONFIG") or os.path.join(ROOT, "config.json")
OUT = os.environ.get("M3U_OUT") or os.path.join(ROOT, "playlist.m3u")
STATUS = os.environ.get("M3U_STATUS") or os.path.join(ROOT, "status.txt")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
EXTINF = re.compile(r"^#EXTINF:\s*(-?\d+(?:\.\d+)?)\s*(.*?),(.*)$")
ATTR = re.compile(r'([A-Za-z0-9_.\-]+)="([^"]*)"')
JUNK_URL = re.compile(
    r"^(?:https?://(?:127\.0\.0\.1|localhost|0\.0\.0\.0|\[?::1\]?)(?::\d+)?(?:/|$)"
    r"|https?://(?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3)\.)"
    r"|https?://[^/]*:(?:0|1)/)",
    re.IGNORECASE,
)

# Расширенный список источников (старые + новые живые репозитории для РФ)
DEFAULT_SOURCES = [
    ("https://", "raw.githubusercontent.com", "/blackbirdstudiorus/IPTVPlay/main/IPTVPlay.m3u"),
    ("https://", "spirt007.github.io", "/Tvru/Rus.m3u"),
    ("https://", "ngrch.github.io", "/iptv/ru.m3u"),
    ("https://", "raw.githubusercontent.com", "/Dimonovich/TV/Dimonovich/FREE/TV"),
    ("https://", "raw.githubusercontent.com", "/IPTVSHARED/VeronaTV/refs/heads/main/VeronaTV.m3u"),
    ("https://", "raw.githubusercontent.com", "/artem-art998/IPTVru/refs/heads/main/iptv126.m3u"),
    ("https://", "satexpresstv.ru", "/apk/setv.m3u"),
]

# Базовые стабильные каналы
MY_DIRECT_PARTS = [
    ("НТВ", "https://", "cdn.ntv.ru", "/ntv0_hd/tracks-v1a1/playlist.m3u8"),
    ("НТВ (резерв)", "http://", "zabava-htlive.cdn.ngenix.net", "/hls/CH_NTV/variant.m3u8"),
    ("НТВ Хит", "https://", "cdn.ntv.ru", "/th_hit/tracks-v1a1/playlist.m3u8"),
    ("НТВ Сериал", "https://", "cdn.ntv.ru", "/th_serial/tracks-v1a1/playlist.m3u8"),
    ("Неизвестная Россия", "https://", "cdn.ntv.ru", "/unknown_russia/tracks-v1a1/playlist.m3u8"),
    ("Домашний", "http://", "zabava-htlive.cdn.ngenix.net", "/hls/CH_DOMASHNIY/variant.m3u8"),
    ("Советское кино", "https://", "stitch.teletarget.ru", "/vintera/sovietmovie/index.m3u8"),
    ("Неизвестная планета", "http://", "stitch.teletarget.ru", "/api/v1/hls/vintera/neplaneta/index.m3u8"),
    ("Кино 1 International", "https://", "kino-1.catcast.tv", "/content/38617/index.m3u8"),
    ("RT Doc HD", "http://", "://rttv.com", "/dvr/rtdru/rtdru1080.m3u8"),
    ("Моя Планета", "http://", "vod.tuva.ru", "/myplanet/index.m3u8"),
    ("Ретро ТВ", "http://", "176.118.197.101", "/Retro/index.m3u8"),
    ("Viju History", "http://", "iptv46.mcx-ix.ru:8077", "/History-HD/index.m3u8"),
]

# Гибкий поиск по ключевым фразам (находит каналы даже с приписками HD, +2, или на русском)
SEARCH_KEYWORDS = [
    ("мосфильм", "Мосфильм. Золотая коллекция"),
    ("моя стихия", "Моя стихия"),
    ("travel+adventure", "Travel+Adventure"),
    ("travel + adventure", "Travel+Adventure"),
    ("travel channel", "Travel Channel"),
    ("viju explore", "Viju Explore"),
    ("viju history", "Viju History"),
    ("discovery", "Discovery"),
    ("дискавери", "Discovery"),
    ("nat geo wild", "Nat Geo Wild"),
    ("national geographic", "National Geographic"),
    ("нэшнл географик", "National Geographic"),
]

# Отсекаем только 100% локальные или заведомо заблокированные в РФ узбекские домены
DEAD_HOSTS = (
    "127.0.0.1", "localhost", "splay.uz", "cinerama.uz",
    "188.190.222.53", "ott.tricolor.tv", "peers.tv"
)


def load_config() -> dict:
    if not os.path.exists(CONFIG):
        return {}
    with open(CONFIG, "r", encoding="utf-8") as f:
        content = f.read().strip()
        return json.loads(content) if content else {}


def clean_name(raw: str) -> str:
    name = (raw or "").strip().strip('"').strip()
    name = re.sub(r"\s*\([^)]*\)", "", name)
    name = re.sub(r"\bHD\b|\bFHD\b|\bSD\b|\b4K\b", "", name, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", name).strip()


def match_target_channel(raw_name: str) -> str | None:
    cleaned = clean_name(raw_name).lower()
    # Исключаем лишние вариации Discovery (Science, Investigation и др.)
    if any(skip in cleaned for skip in ("science", "investigation", "id ", "tlc", "animal", "+2", "+4", "+7")):
        return None
    for kw, label in SEARCH_KEYWORDS:
        if kw in cleaned:
            return label
    return None


def is_junk_url(url: str) -> bool:
    u = (url or "").strip()
    if not u or not u.startswith(("http://", "https://")):
        return True
    if any(bad in u.lower() for bad in DEAD_HOSTS):
        return True
    return bool(JUNK_URL.match(u))


def http_get(url: str, timeout: int) -> str:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read()
        if raw.startswith(b"<!DOCTYPE") or b"<html" in raw[:200].lower():
            return ""
        for enc in ("utf-8", "cp1251", "latin-1"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                continue
        return raw.decode("utf-8", "replace")
    except Exception:
        return ""


def parse_for_my_playlist(text: str) -> list[dict]:
    items: list[dict] = []
    cur_label: str | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.upper().startswith("#EXTINF"):
            m = EXTINF.match(line)
            if m:
                cur_label = match_target_channel(m.group(3))
            continue
        if line.startswith("#"):
            continue

        if cur_label:
            if not is_junk_url(line):
                items.append({"name": cur_label, "group": "ТВ", "url": line})
            cur_label = None

    return items


def parse_general_playlist(text: str, cfg: dict) -> list[dict]:
    include_names = {n.lower().strip() for n in cfg.get("include_names", []) if n.strip()}
    exclude_names = {n.lower().strip() for n in cfg.get("exclude_exact_names", []) if n.strip()}
    items: list[dict] = []
    cur: dict | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.upper().startswith("#EXTINF"):
            m = EXTINF.match(line)
            if m:
                raw_name = (m.group(3) or "").strip()
                ch_lower = raw_name.lower()
                if ch_lower in exclude_names or (include_names and ch_lower not in include_names):
                    cur = None
                    continue
                attrs = {k.lower(): v for k, v in ATTR.findall(m.group(2))}
                cur = {
                    "name": raw_name,
                    "group": cfg.get("force_group") or attrs.get("group-title", "ТВ"),
                    "url": "",
                }
            continue
        if line.startswith("#"):
            continue
        if cur:
            if not is_junk_url(line):
                cur["url"] = line
                items.append(cur)
            cur = None
    return items


def main():
    start_time = time.time()
    cfg = load_config()
    is_my_playlist = "config-my" in os.path.basename(CONFIG)

    final_channels: list[dict] = []
    seen_urls = set()
    sources = [f"{p}{h}{path}" for p, h, path in DEFAULT_SOURCES]
    timeout_src = int(cfg.get("timeout_sec", 8))

    if is_my_playlist:
        for name, proto, host, path in MY_DIRECT_PARTS:
            full_url = f"{proto}{host}{path}"
            if full_url not in seen_urls:
                seen_urls.add(full_url)
                final_channels.append({"name": name, "group": "ТВ", "url": full_url})

        # Берем до 3 ссылок из новых и старых источников для Мосфильма и познавательных каналов
        counts: dict[str, int] = {}
        for src_url in sources:
            playlist_data = http_get(src_url, timeout=timeout_src)
            found = parse_for_my_playlist(playlist_data)
            for ch in found:
                lbl = ch["name"]
                if ch["url"] not in seen_urls and counts.get(lbl, 0) < 3:
                    seen_urls.add(ch["url"])
                    counts[lbl] = counts.get(lbl, 0) + 1
                    suffix = f" ({counts[lbl]})" if counts[lbl] > 1 else ""
                    final_channels.append({
                        "name": f"{lbl}{suffix}",
                        "group": "ТВ",
                        "url": ch["url"],
                    })
    else:
        seen_names = set()
        for src_url in sources:
            playlist_data = http_get(src_url, timeout=timeout_src)
            for ch in parse_general_playlist(playlist_data, cfg):
                name_key = ch["name"].lower()
                if ch["url"] not in seen_urls and name_key not in seen_names:
                    seen_urls.add(ch["url"])
                    seen_names.add(name_key)
                    final_channels.append(ch)

    if len(final_channels) < 3:
        sys.exit(f"[-] ОШИБКА: Собрано мало каналов ({len(final_channels)}).")

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")
        for ch in final_channels:
            f.write(f'#EXTINF:-1 group-title="{ch["group"]}",{ch["name"]}\n')
            if "ntv.ru" in ch["url"] or "ngenix.net" in ch["url"]:
                f.write(f"#EXTVLCOPT:http-user-agent={UA}\n")
            f.write(f'{ch["url"]}\n')

    elapsed = round(time.time() - start_time, 2)
    with open(STATUS, "w", encoding="utf-8") as sf:
        sf.write(f"STATUS: OK\nUPDATED: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC\nTOTAL: {len(final_channels)}\nTIME: {elapsed}s\n")



