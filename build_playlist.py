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

# Источники (разбиты по частям, чтобы браузер не обрезал при копировании)
SOURCES_PARTS = [
    ("https://", "://githubusercontent.com", "/blackbirdstudiorus/IPTVPlay/main/IPTVPlay.m3u"),
    ("https://", "://githubusercontent.com", "/blackbirdstudiorus/IPTVPlay/main/KionPlus.m3u"),
    ("https://", "karnei4.github.io", "/Films-FREE-Karnei4.m3u"),
    ("https://", "romaxa55.github.io", "/world_ip_tv/output/index.m3u"),
    ("https://", "spirt007.github.io", "/Tvru/Rus.m3u"),
    ("https://", "://githubusercontent.com", "/Dimonovich/TV/Dimonovich/FREE/TV"),
    ("https://", "://githubusercontent.com", "/IPTVSHARED/VeronaTV/refs/heads/main/VeronaTV.m3u"),
]

# Проверенные каналы (без заблокированного ngenix и с исправленным RT Doc)
MY_CHANNELS = [
    ("НТВ", "https://", "cdn.ntv.ru", "/ntv0_hd/tracks-v1a1/playlist.m3u8"),
    ("НТВ Хит", "https://", "cdn.ntv.ru", "/th_hit/tracks-v1a1/playlist.m3u8"),
    ("НТВ Сериал", "https://", "cdn.ntv.ru", "/th_serial/tracks-v1a1/playlist.m3u8"),
    ("Неизвестная Россия", "https://", "cdn.ntv.ru", "/unknown_russia/tracks-v1a1/playlist.m3u8"),
    ("Домашний", "https://", "flussonic.mkpnet.ru", "/tv-b515ccce67923f8a/video.m3u8"),
    ("Советское кино", "https://", "stitch.teletarget.ru", "/vintera/sovietmovie/index.m3u8"),
    ("Неизвестная планета", "http://", "stitch.teletarget.ru", "/api/v1/hls/vintera/neplaneta/index.m3u8"),
    ("Кино 1 International", "https://", "kino-1.catcast.tv", "/content/38617/index.m3u8"),
    ("RT Doc HD", "http://", "rt-doc.rttv.com", "/dvr/rtdru/rtdru1080.m3u8"),
    ("Моя Планета", "http://", "vod.tuva.ru", "/myplanet/index.m3u8"),
    ("Ретро ТВ", "http://", "176.118.197.101", "/Retro/index.m3u8"),
    ("Viju History", "http://", "iptv46.mcx-ix.ru:8077", "/History-HD/index.m3u8"),
]

# Поиск Мосфильма и познавательных каналов в свежих репозиториях
SEARCH_TARGETS = [
    ("мосфильм", "Мосфильм. Золотая коллекция"),
    ("моя стихия", "Моя стихия"),
    ("travel+adventure", "Travel+Adventure"),
    ("travel + adventure", "Travel+Adventure"),
    ("travel channel", "Travel Channel"),
    ("viju explore", "Viju Explore"),
    ("discovery", "Discovery"),
    ("дискавери", "Discovery"),
    ("nat geo wild", "Nat Geo Wild"),
    ("national geographic", "National Geographic"),
]


def load_config() -> dict:
    if not os.path.exists(CONFIG):
        return {}
    with open(CONFIG, "r", encoding="utf-8") as f:
        s = f.read().strip()
        return json.loads(s) if s else {}


def http_get(url: str) -> str:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=8, context=ctx) as r:
            raw = r.read()
        if raw.startswith(b"<!DOCTYPE") or b"<html" in raw[:200].lower():
            return ""
        return raw.decode("utf-8", "replace")
    except Exception:
        return ""


def get_target_label(extinf: str) -> str | None:
    if "," not in extinf:
        return None
    name = extinf.rsplit(",", 1)[-1].strip().lower()
    if any(x in name for x in ("science", "investigation", "id ", "tlc", "animal", "+2", "+4", "+7")):
        return None
    for kw, label in SEARCH_TARGETS:
        if kw in name:
            return label
    return None


def main():
    t0 = time.time()
    cfg = load_config()
    is_my = "config-my" in os.path.basename(CONFIG)

    channels: list[dict] = []
    seen = set()
    sources = [f"{p}{h}{path}" for p, h, path in SOURCES_PARTS]

    if is_my:
        for name, proto, host, path in MY_CHANNELS:
            u = f"{proto}{host}{path}"
            if u not in seen:
                seen.add(u)
                channels.append({"name": name, "group": "ТВ", "url": u})

        counts: dict[str, int] = {}
        for src in sources:
            text = http_get(src)
            cur_label = None
            for line in text.splitlines():
                line = line.strip()
                if not line:
                    continue
                if line.upper().startswith("#EXTINF"):
                    cur_label = get_target_label(line)
                    continue
                if line.startswith("#"):
                    continue
                if cur_label:
                    if line.startswith(("http://", "https://")) and "127.0.0.1" not in line and line not in seen:
                        if counts.get(cur_label, 0) < 3:
                            seen.add(line)
                            counts[cur_label] = counts.get(cur_label, 0) + 1
                            sfx = f" ({counts[cur_label]})" if counts[cur_label] > 1 else ""
                            channels.append({"name": f"{cur_label}{sfx}", "group": "ТВ", "url": line})
                    cur_label = None
    else:
        inc = {n.lower().strip() for n in cfg.get("include_names", []) if n.strip()}
        for src in sources:
            text = http_get(src)
            cur_name = None
            for line in text.splitlines():
                line = line.strip()
                if line.upper().startswith("#EXTINF") and "," in line:
                    cur_name = line.rsplit(",", 1)[-1].strip()
                    if inc and cur_name.lower() not in inc:
                        cur_name = None
                elif line.startswith(("http://", "https://")) and cur_name:
                    if line not in seen:
                        seen.add(line)
                        channels.append({"name": cur_name, "group": "ТВ", "url": line})
                    cur_name = None

    if len(channels) < 3:
        sys.exit("Too few channels")

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")
        for ch in channels:
            f.write(f'#EXTINF:-1 group-title="{ch["group"]}",{ch["name"]}\n')
            if "ntv.ru" in ch["url"]:
                f.write(f"#EXTVLCOPT:http-user-agent={UA}\n")
            f.write(f'{ch["url"]}\n')

    with open(STATUS, "w", encoding="utf-8") as sf:
        sf.write(f"STATUS: OK\nUPDATED: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')} UTC\nTOTAL: {len(channels)}\nTIME: {round(time.time()-t0, 2)}s\n")

    print(f"[+] Готово! Каналов: {len(channels)}")


if __name__ == "__main__":
    main()


