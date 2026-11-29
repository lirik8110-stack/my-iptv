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

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
EXTINF = re.compile(r"^#EXTINF:\s*(-?\d+(?:\.\d+)?)\s*(.*?),(.*)$")
ATTR = re.compile(r'([A-Za-z0-9_.\-]+)="([^"]*)"')
JUNK_URL = re.compile(
    r"^(?:https?://(?:127\.0\.0\.1|localhost|0\.0\.0\.0|\[?::1\]?)(?::\d+)?(?:/|$)"
    r"|https?://(?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3)\.)"
    r"|https?://[^/]*:(?:0|1)/)",
    re.IGNORECASE,
)

# Источники собираются из частей, чтобы браузер не обрезал их при копировании
DEFAULT_SOURCES = [
    ("https://", "satexpresstv.ru", "/apk/setv.m3u"),
    ("https://", "://githubusercontent.com", "/Dimonovich/TV/Dimonovich/FREE/TV"),
    ("https://", "://githubusercontent.com", "/IPTVSHARED/VeronaTV/refs/heads/main/VeronaTV.m3u"),
    ("https://", "://githubusercontent.com", "/artem-art998/IPTVru/refs/heads/main/iptv126.m3u"),
]

# Прямые стабильные каналы для персонального плейлиста (собираются из частей)
MY_DIRECT_PARTS = [
    ("Первый канал", "https://", "cdn.1tv.ru", "/dash-live11/streams/1tv/1tv1.m3u8"),
    ("Россия 1", "https://", "vgtrkregion.cdn.ngenix.net", "/hls/russia_hd/variant.m3u8"),
    ("НТВ", "https://", "cdn.ntv.ru", "/ntv0_hd/tracks-v1a1/playlist.m3u8"),
    ("НТВ (резерв)", "http://", "zabava-htlive.cdn.ngenix.net", "/hls/CH_NTV/variant.m3u8"),
    ("НТВ Хит", "https://", "cdn.ntv.ru", "/th_hit/tracks-v1a1/playlist.m3u8"),
    ("НТВ Хит (резерв)", "http://", "iptv46.mcx-ix.ru:8077", "/ntv_hit/index.m3u8"),
    ("НТВ Сериал", "https://", "cdn.ntv.ru", "/th_serial/tracks-v1a1/playlist.m3u8"),
    ("НТВ Сериал (резерв)", "http://", "iptv46.mcx-ix.ru:8077", "/ntv_serial/index.m3u8"),
    ("Мосфильм. Золотая коллекция", "http://", "188.190.222.53", "/Mosfilm/index.m3u8"),
    ("Мосфильм. Золотая коллекция (резерв)", "http://", "5.8.11.96:8099", "/mosfilmhd/index.m3u8"),
    ("Ретро ТВ", "http://", "vod.splay.uz", "/live_splay/original/Retro/index.m3u8"),
    ("Ретро ТВ (резерв)", "http://", "176.118.197.101", "/Retro/index.m3u8"),
    ("Советское кино", "https://", "stitch.teletarget.ru", "/vintera/sovietmovie/index.m3u8"),
    ("Моя стихия", "http://", "212.15.51.20:8000", "/play/a04z/index.m3u8"),
    ("Домашний", "http://", "zabava-htlive.cdn.ngenix.net", "/hls/CH_DOMASHNIY/variant.m3u8"),
    ("Домашний (резерв)", "https://", "flussonic.mkpnet.ru", "/tv-b515ccce67923f8a/video.m3u8"),
    ("Индийское кино", "http://", "188.113.190.12", "/329/index.m3u8"),
    ("Кино 1 International", "https://", "kino-1.catcast.tv", "/content/38617/index.m3u8"),
    ("Моя Планета", "http://", "vod.tuva.ru", "/myplanet/index.m3u8"),
    ("Моя Планета (резерв)", "https://", "flussonic.mkpnet.ru", "/tv-6febc5aecf84848d/video.m3u8"),
    ("Неизвестная планета", "http://", "stitch.teletarget.ru", "/api/v1/hls/vintera/neplaneta/index.m3u8"),
    ("Неизвестная Россия", "https://", "cdn.ntv.ru", "/unknown_russia/tracks-v1a1/playlist.m3u8"),
    ("Travel+Adventure", "http://", "31.148.48.15:80", "/Travel_Adventure_HD/index.m3u8"),
    ("Travel Channel HD", "http://", "iptv46.mcx-ix.ru:8077", "/TravelChannelHD/index.m3u8"),
    ("RT Doc HD", "http://", "://rttv.com", "/dvr/rtdru/rtdru1080.m3u8"),
    ("RT Doc HD (резерв)", "https://", "flussonic.mkpnet.ru", "/tv-501eac834b24c3cf/video.m3u8"),
    ("Viju History", "http://", "iptv46.mcx-ix.ru:8077", "/History-HD/index.m3u8"),
    ("Viju Explore", "https://", "stream8.cinerama.uz", "/1045/tracks-v1a1/mono.m3u8"),
    ("Телепутешествия", "http://", "31.148.48.15:80", "/Teleputeshestviya/index.m3u8"),
    ("Discovery", "http://", "iptv46.mcx-ix.ru:8077", "/DiscoveryChannelHD/index.m3u8"),
    ("Discovery (резерв)", "http://", "178.217.72.72", "/Discovery_HD/index.m3u8"),
    ("Nat Geo Wild", "https://", "vod.splay.uz", "/live_splay/original/Nat_Geo_Wild_HD/mono.m3u8"),
]


def load_config() -> dict:
    if not os.path.exists(CONFIG):
        sys.exit(f"[-] Файл конфига {CONFIG} не найден.")
    with open(CONFIG, "r", encoding="utf-8") as f:
        content = f.read().strip()
        if not content:
            sys.exit(f"[-] Файл конфига {CONFIG} пуст.")
        return json.loads(content)


def clean_name(raw: str) -> str:
    name = (raw or "").strip().strip('"').strip()
    return re.sub(r"\s{2,}", " ", name)


def is_junk_url(url: str) -> bool:
    u = (url or "").strip()
    if not u or not u.startswith(("http://", "https://", "rtmp://", "rtsp://", "udp://", "rtp://", "mms://")):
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
    except Exception as e:
        print(f"[-] Ошибка скачивания {url}: {e}")
        return ""


def parse_and_filter_playlist(text: str, cfg: dict) -> list[dict]:
    if not text or not text.strip():
        return []

    include_names = [n.lower().strip() for n in cfg.get("include_names", []) if n.strip()]
    exclude_names = {n.lower().strip() for n in cfg.get("exclude_exact_names", []) if n.strip()}
    drop_junk = cfg.get("drop_junk_urls", True)

    items: list[dict] = []
    cur: dict | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.upper().startswith("#EXTINF"):
            m = EXTINF.match(line)
            if m:
                ch_name = clean_name(m.group(3))
                ch_lower = ch_name.lower()

                if ch_lower in exclude_names:
                    cur = None
                    continue

                if include_names and not any(inc in ch_lower for inc in include_names):
                    cur = None
                    continue

                attrs = {k.lower(): v for k, v in ATTR.findall(m.group(2))}
                cur = {
                    "name": ch_name,
                    "group": cfg.get("force_group") or attrs.get("group-title", "ТВ"),
                    "url": "",
                }
            continue
        if line.startswith("#"):
            continue

        if cur:
            if drop_junk and is_junk_url(line):
                cur = None
                continue
            cur["url"] = line
            items.append(cur)
            cur = None

    return items


def main():
    start_time = time.time()
    cfg = load_config()

    final_channels: list[dict] = []
    seen_urls = set()

    # Если собирается персональный плейлист (config-my.json), добавляем встроенные каналы
    if "config-my" in os.path.basename(CONFIG):
        for name, proto, host, path in MY_DIRECT_PARTS:
            full_url = f"{proto}{host}{path}"
            if full_url not in seen_urls:
                seen_urls.add(full_url)
                final_channels.append({
                    "name": name,
                    "group": cfg.get("force_group") or "ТВ",
                    "url": full_url,
                })

    # Собираем источники из конфига или используем встроенные целые ссылки
    sources = cfg.get("sources") or [f"{p}{h}{path}" for p, h, path in DEFAULT_SOURCES]
    timeout_src = int(cfg.get("timeout_sec", 6))

    for src_url in sources:
        # Игнорируем обрезанные ссылки, если они остались в других конфигах
        if src_url.count("/") < 3:
            continue
        playlist_data = http_get(src_url, timeout=timeout_src)
        parsed = parse_and_filter_playlist(playlist_data, cfg)
        for ch in parsed:
            if ch["url"] not in seen_urls:
                seen_urls.add(ch["url"])
                final_channels.append(ch)

    min_ch = int(cfg.get("min_channels", 5))
    if len(final_channels) < min_ch:
        sys.exit(f"[-] ОШИБКА: Собрано мало каналов ({len(final_channels)} < {min_ch}).")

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

    print(f"[+] Готово! Сохранено каналов: {len(final_channels)}")


if __name__ == "__main__":
    main()

