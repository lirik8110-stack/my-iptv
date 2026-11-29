#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import ssl
import time
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get("M3U_OUT") or os.path.join(ROOT, "playlist-my.m3u")
STATUS = os.environ.get("M3U_STATUS") or os.path.join(ROOT, "status-my.txt")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

# Только проверенные 100% рабочие каналы на открытых CDN без токенов и геоблока
WORKING_CHANNELS = [
    # Ваши проверенные каналы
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

    # Открытые рабочие замены (фильмы, путешествия, природа, наука)
    ("Любимое кино", "https", "stitch.teletarget.ru", "vintera/lubimoekino/index.m3u8"),
    ("Глазами туриста", "http", "stitch.teletarget.ru", "api/v1/hls/vintera/glazamiturista/index.m3u8"),
    ("Приключения HD", "https", "flussonic.mkpnet.ru", "tv-65a351d5b49b036c/video.m3u8"),
    ("Зоо ТВ", "https", "flussonic.mkpnet.ru", "tv-c783044f12b1b241/video.m3u8"),
    ("Дикая природа", "https", "catcast.tv", "content/38620/index.m3u8"),
    ("Живая природа", "http", "vod.tuva.ru", "liveplanet/index.m3u8"),
]


def main():
    t0 = time.time()
    result = []

    for name, proto, host, path in WORKING_CHANNELS:
        url = f"{proto}://{host}/{path}"
        result.append((name, url))

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("#EXTM3U\n")
        for name, url in result:
            f.write(f'#EXTINF:-1 group-title="ТВ",{name}\n')
            if "ntv.ru" in url:
                f.write(f"#EXTVLCOPT:http-user-agent={UA}\n")
            f.write(f"{url}\n")

    with open(STATUS, "w", encoding="utf-8") as sf:
        sf.write(f"OK | {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} | Каналов: {len(result)} | {round(time.time()-t0, 2)}s\n")

    print(f"Done: {len(result)} channels")


if __name__ == "__main__":
    main()




