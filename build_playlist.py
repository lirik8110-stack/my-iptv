#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import re
import ssl
import time
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get("M3U_OUT") or os.path.join(ROOT, "playlist-my.m3u")
STATUS = os.environ.get("M3U_STATUS") or os.path.join(ROOT, "status-my.txt")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

# 1. Твои базовые каналы (прямые официальные потоки для РФ)
BASE_CHANNELS = [
    ("НТВ", "https", "cdn.ntv.ru", "ntv0_hd/tracks-v1a1/playlist.m3u8"),
    ("НТВ Хит", "https", "cdn.ntv.ru", "th_hit/tracks-v1a1/playlist.m3u8"),
    ("НТВ Сериал", "https", "cdn.ntv.ru", "th_serial/tracks-v1a1/playlist.m3u8"),
    ("Неизвестная Россия", "https", "cdn.ntv.ru", "unknown_russia/tracks-v1a1/playlist.m3u8"),
    ("Домашний", "https", "flussonic.mkpnet.ru", "tv-b515ccce67923f8a/video.m3u8"),
    ("Советское кино", "https", "stitch.teletarget.ru", "vintera/sovietmovie/index.m3u8"),
    ("Неизвестная планета", "http", "stitch.teletarget.ru", "api/v1/hls/vintera/neplaneta/index.m3u8"),
    ("Кино 1 International", "https", "kino-1.catcast.tv", "content/38617/index.m3u8"),
    ("RT Doc HD", "http", "://rttv.com", "dvr/rtdru/rtdru1080.m3u8"),
    ("Моя Планета", "http", "vod.tuva.ru", "myplanet/index.m3u8"),
    ("Ретро ТВ", "http", "176.118.197.101", "Retro/index.m3u8"),
    ("Viju History", "http", "iptv46.mcx-ix.ru:8077", "History-HD/index.m3u8"),
]

# 2. Свежие репозитории для поиска Мосфильма и познавательных каналов
SOURCES = [
    ("https", "raw." + "githubusercontent" + ".com", "blackbirdstudiorus/IPTVPlay/main/IPTVPlay.m3u"),
    ("https", "raw." + "githubusercontent" + ".com", "blackbirdstudiorus/IPTVPlay/main/KionPlus.m3u"),
    ("https", "karnei4." + "github" + ".io", "Films-FREE-Karnei4.m3u"),
    ("https", "romaxa55." + "github" + ".io", "world_ip_tv/output/index.m3u"),
    ("https", "spirt007." + "github" + ".io", "Tvru/Rus.m3u"),
    ("https", "raw." + "githubusercontent" + ".com", "Dimonovich/TV/Dimonovich/FREE/TV"),
    ("https", "raw." + "githubusercontent" + ".com", "IPTVSHARED/VeronaTV/refs/heads/main/VeronaTV.m3u"),


# 3. Каналы, которые ищем автоматически (до 3 свежих ссылок на каждый)
SEARCH_LIST = [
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
]

STOP_WORDS = ("127.0.0.1", "localhost", "splay.uz", "cinerama.uz", "ott.tricolor.tv", "peers.tv", "188.190.222.53")


def download(url: str) -> str:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=10, context=ctx) as r:
            raw = r.read()
        if b"<html" in raw[:300].lower():
            return ""
        return raw.decode("utf-8", "replace")
    except Exception:
        return ""


def find_label(extinf_line: str):
    if "," not in extinf_line:
        return None
    title = extinf_line.rsplit(",", 1)[-1].strip().lower()
    if any(bad in title for bad in ("science", "investigation", "id ", "tlc", "animal", "+2", "+4", "+7")):
        return None
    for key, label in SEARCH_LIST:
        if key in title:
            return label
    return None


def main():
    t0 = time.time()
    result = []
    seen_urls = set()

    # Добавляем базовые каналы
    for name, proto, host, path in BASE_CHANNELS:
        url = f"{proto}://{host}/{path}"
        seen_urls.add(url)
        result.append((name, url))

    # Ищем Мосфильм и познавательные каналы в источниках
    counts = {}
    for proto, host, path in SOURCES:
        src_url = f"{proto}://{host}/{path}"
        content = download(src_url)
        current_label = None

        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.upper().startswith("#EXTINF"):
                current_label = find_label(line)
                continue
            if line.startswith("#"):
                continue

            if current_label:
                if line.startswith(("http://", "https://")) and not any(sw in line for sw in STOP_WORDS):
                    if line not in seen_urls and counts.get(current_label, 0) < 3:
                        seen_urls.add(line)
                        counts[current_label] = counts.get(current_label, 0) + 1
                        num = f" ({counts[current_label]})" if counts[current_label] > 1 else ""
                        result.append((f"{current_label}{num}", line))
                current_label = None

    # Записываем чистый M3U файл
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")
        for name, url in result:
            f.write(f'#EXTINF:-1 group-title="ТВ",{name}\n')
            if "ntv.ru" in url:
                f.write(f"#EXTVLCOPT:http-user-agent={UA}\n")
            f.write(f"{url}\n")

    with open(STATUS, "w", encoding="utf-8") as sf:
        sf.write(f"OK | {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} | Каналов: {len(result)} | {round(time.time()-t0, 1)}s\n")

    print(f"Done: {len(result)} channels")


if __name__ == "__main__":
    main()



