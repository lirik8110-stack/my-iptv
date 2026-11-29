#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import asyncio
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
    r"|https?://(?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.)"
    r"|https?://[^/]*:(?:0|1)/)",
    re.IGNORECASE,
)


import base64

def load_config() -> dict:
    if not os.path.exists(CONFIG):
        sys.exit(f"[-] Файл конфига {CONFIG} не найден.")
    with open(CONFIG, "r", encoding="utf-8") as f:
        content = f.read().strip()
        if not content:
            sys.exit(f"[-] Файл конфига {CONFIG} пуст.")
        data = json.loads(content)
        if "b64" in data:
            decoded = base64.b64decode(data["b64"]).decode("utf-8")
            return json.loads(decoded)
        return data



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
                    "is_direct": False,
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

    # 1. Добавляем прямые ссылки (direct_links) без изменений
    for dl in cfg.get("direct_links", []):
        url = (dl.get("url") or "").strip()
        if url and url not in seen_urls:
            seen_urls.add(url)
            final_channels.append({
                "name": clean_name(dl.get("name")),
                "group": cfg.get("force_group") or dl.get("group", "ТВ"),
                "url": url,
                "is_direct": True,
            })

    # 2. Ищем дополнительные ссылки в источниках
    timeout_src = int(cfg.get("timeout_sec", 6))
    for src_url in cfg.get("sources", []):
        playlist_data = http_get(src_url, timeout=timeout_src)
        parsed = parse_and_filter_playlist(playlist_data, cfg)
        for ch in parsed:
            if ch["url"] not in seen_urls:
                seen_urls.add(ch["url"])
                final_channels.append(ch)

    min_ch = int(cfg.get("min_channels", 5))
    if len(final_channels) < min_ch:
        sys.exit(f"[-] ОШИБКА: Собрано мало каналов ({len(final_channels)} < {min_ch}).")

    # 3. Записываем чистый M3U-файл с полными ссылками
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

