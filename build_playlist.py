#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import json
import os
import re
import ssl
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.environ.get("M3U_CONFIG") or os.path.join(ROOT, "config-my.json")
OUT = os.environ.get("M3U_OUT") or os.path.join(ROOT, "playlist-my.m3u")
STATUS = os.environ.get("M3U_STATUS") or os.path.join(ROOT, "status-my.txt")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
EPG_URL = "http://epg.one" + "/ru2.xml.gz"
GH = "raw." + "githubusercontent.com"

JUNK_URL = re.compile(
    r"^(?:https?://(?:127\.0\.0\.1|localhost|0\.0\.0\.0|\[?::1\]?)(?::\d+)?(?:/|$)"
    r"|https?://(?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3)\.)"
    r"|https?://[^/]*:(?:0|1)/)",
    re.IGNORECASE,
)

RAW_SOURCES = [
    ("https", GH, "/blackbirdstudiorus/IPTVPlay/main/IPTVPlay.m3u"),
    ("https", GH, "/blackbirdstudiorus/IPTVPlay/main/KionPlus.m3u"),
    ("https", "karnei4.github.io", "/Films-FREE-Karnei4.m3u"),
    ("https", "spirt007.github.io", "/Tvru/Rus.m3u"),
    ("https", "ngrch.github.io", "/iptv/ru.m3u"),
    ("https", GH, "/Dimonovich/TV/Dimonovich/FREE/TV"),
    ("https", GH, "/IPTVSHARED/VeronaTV/refs/heads/main/VeronaTV.m3u"),
    ("https", GH, "/artem-art998/IPTVru/refs/heads/main/iptv126.m3u"),
    ("https", "smolnp.github.io", "/IPTVru/IPTVru.m3u"),
    ("https", "satexpresstv.ru", "/apk/setv.m3u"),
    ("https", "gclnk.com", "/lf4JtBLc"),
]
DEFAULT_SOURCES = [f"{p}://{h}{path}" for p, h, path in RAW_SOURCES]

RAW_DIRECT = [
    ("НТВ", "https", "cdn.ntv.ru", "/ntv0_hd/tracks-v1a1/playlist.m3u8"),
    ("НТВ Хит", "https", "cdn.ntv.ru", "/th_hit/tracks-v1a1/playlist.m3u8"),
    ("НТВ Сериал", "https", "cdn.ntv.ru", "/th_serial/tracks-v1a1/playlist.m3u8"),
    ("Неизвестная Россия", "https", "cdn.ntv.ru", "/unknown_russia/tracks-v1a1/playlist.m3u8"),
    ("Домашний", "https", "flussonic.mkpnet.ru", "/tv-b515ccce67923f8a/video.m3u8"),
    ("Советское кино", "https", "stitch.teletarget.ru", "/vintera/sovietmovie/index.m3u8"),
    ("Неизвестная планета", "http", "stitch.teletarget.ru", "/api/v1/hls/vintera/neplaneta/index.m3u8"),
    ("Кино 1 International", "https", "kino-1.catcast.tv", "/content/38617/index.m3u8"),
    ("RT Doc HD", "https", "rttv.com", "/dvr/rtdru/rtdru1080.m3u8"),
    ("Моя Планета", "http", "vod.tuva.ru", "/myplanet/index.m3u8"),
    ("Большая Азия", "https", "live-bigasia.cdnvideo.ru", "/bigasia/bigasia.smil/playlist.m3u8"),
    ("Мосфильм. Золотая коллекция", "http", "185.121.1.163:8083", "/Mosfilm/index.m3u8"),
    ("Мосфильм. Золотая коллекция", "http", "195.64.140.147:10078", "/78"),
    ("Viju Explore", "https", "flussonic.mkpnet.ru", "/tv-7c57a4c3f9a896ea/video.m3u8"),
    ("Viju Explore", "http", "195.64.140.147:10144", "/144"),
    ("Viju History", "http", "flussonic.mkpnet.ru", "/tv-687ba838ca927b9a/video.m3u8"),
    ("Viju History", "http", "195.64.140.147:10145", "/145"),
    ("365 дней", "http", "195.64.140.147:10095", "/95"),
    ("Nat Geo Wild", "http", "78.108.244.134:8899", "/ngw"),
    ("Travel+Adventure", "http", "195.64.140.147:10136", "/136"),
    ("Travel Channel", "http", "195.64.140.147:10137", "/137"),
    ("Deutsche Welle", "https", "dwamdstream110.akamaized.net", "/hls/live/2017971/dwstream110/stream04/streamPlaylist.m3u8"),
]
MY_DIRECT_PARTS = [(name, f"{p}://{h}{path}") for name, p, h, path in RAW_DIRECT]

SEARCH_KEYWORDS = [
    ("мосфильм", "Мосфильм. Золотая коллекция"),
    ("nat geo wild", "Nat Geo Wild"),
    ("national geo wild", "Nat Geo Wild"),
    ("national geographic", "National Geographic"),
    ("нэшнл географик", "National Geographic"),
    ("discovery", "Discovery"),
    ("дискавери", "Discovery"),
    ("телепутешествия", "Телепутешествия"),
    ("teleputeshestviya", "Телепутешествия"),
    ("большая азия", "Большая Азия"),
    ("big asia", "Большая Азия"),
    ("365 дней", "365 дней"),
    ("365 days", "365 дней"),
    ("travel+adventure", "Travel+Adventure"),
    ("travel + adventure", "Travel+Adventure"),
    ("travel adventure", "Travel+Adventure"),
    ("viju history", "Viju History"),
    ("viasat history", "Viju History"),
    ("viju explore", "Viju Explore"),
    ("viasat explore", "Viju Explore"),
    ("deutsche welle на русском", "Deutsche Welle"),
    ("deutsche welle ru", "Deutsche Welle"),
    ("deutsche welle russian", "Deutsche Welle"),
    ("dw на русском", "Deutsche Welle"),
    ("dw russian", "Deutsche Welle"),
]

DEAD_HOSTS = (
    "127.0.0.1", "localhost", "splay.uz", "cinerama.uz",
    "188.190.222.53", "ott.tricolor.tv", "peers.tv",
    "bl.rutube.ru", "arbiter.bolshoe.tv", "hls.stb.md"
)

BAD_WORDS = (
    "science", "investigation", "tlc", "animal", "kids", "h&h", "polsat",
    "зоо", "zoo", "природа", "nature", "туриста", "tourist",
    "любимое кино", "приключения", "тест", "test", "резерв", "backup"
)

TIME_SHIFT_RE = re.compile(r"(?:^|[\s(\[])[+-]\d{1,2}(?:$|[\s)\]])")
FOREIGN_LANG_RE = re.compile(r"\b(?:pl|de|tr|ro|ua|kz|cz|bg|hu|es|fr|it|arabic|english)\b", re.IGNORECASE)
HD_TAG_RE = re.compile(r"\b(?:HD|FHD|1080p?|UHD|4K)\b", re.IGNORECASE)

TVG_ID_RE = re.compile(r'tvg-id="([^"]*)"', re.IGNORECASE)
TVG_LOGO_RE = re.compile(r'tvg-logo="([^"]*)"', re.IGNORECASE)


def load_config() -> dict:
    if not os.path.exists(CONFIG):
        return {}
    with open(CONFIG, "r", encoding="utf-8") as f:
        content = f.read().strip()
        return json.loads(content) if content else {}


def extract_extinf_meta(extinf_line: str) -> tuple[str, str, str, bool, bool]:
    if "," not in extinf_line:
        return "", "", "", False, False
    meta_part, name_part = extinf_line.rsplit(",", 1)
    is_vpn = "(vpn" in meta_part.lower() or "(vpn" in name_part.lower()
    raw = name_part.strip().strip('"').strip()
    is_hd = bool(HD_TAG_RE.search(raw))
    raw_no_brackets = re.sub(r"\s*\([^)]*\)", "", raw)
    raw_clean = re.sub(r"\b(?:HD|FHD|SD|UHD|4K)\b", "", raw_no_brackets, flags=re.IGNORECASE)
    clean_name = re.sub(r"\s{2,}", " ", raw_clean).strip()
    id_match = TVG_ID_RE.search(meta_part)
    logo_match = TVG_LOGO_RE.search(meta_part)
    tvg_id = id_match.group(1).strip() if id_match else ""
    tvg_logo = logo_match.group(1).strip() if logo_match else ""
    return clean_name, tvg_id, tvg_logo, is_vpn, is_hd


def match_target_channel(raw_name: str) -> str | None:
    cleaned = raw_name.lower()
    if any(w in cleaned for w in BAD_WORDS):
        return None
    if TIME_SHIFT_RE.search(cleaned) or re.search(r"\bid\b", cleaned):
        return None
    if FOREIGN_LANG_RE.search(cleaned):
        return None
    for kw, label in SEARCH_KEYWORDS:
        if kw in cleaned:
            return label
    return None


def is_junk_url(url: str) -> bool:
    u = (url or "").strip()
    if not u or not u.startswith(("http://", "https://")):
        return True
    u_low = u.lower()
    if u_low.endswith((".mp4", ".mkv", ".avi")) or any(bad in u_low for bad in DEAD_HOSTS):
        return True
    return bool(JUNK_URL.match(u))


def http_get(url: str, timeout: int = 8) -> str:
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


def check_stream_alive(item: dict) -> dict | None:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    url = item["url"]
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": UA, "Range": "bytes=0-1024"})
        with urllib.request.urlopen(req, timeout=5, context=ctx) as r:
            if r.status not in (200, 206, 301, 302, 307, 308):
                return None
            chunk = r.read(512)
            if not chunk:
                return None
            head_low = chunk[:200].lower()
            if b"<!doctype" in head_low or b"<html" in head_low or b"error" in head_low:
                return None
            if ".m3u8" in url.lower() and b"#extm3u" not in head_low:
                return None
            return item
    except urllib.error.HTTPError as e:
        if e.code in (403, 451, 405):
            return item
    except Exception:
        pass
    return None


def parse_for_my_playlist(text: str) -> list[dict]:
    items: list[dict] = list()
    cur_meta: tuple[str, str, str, bool] | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.upper().startswith("#EXTINF"):
            ch_name, tvg_id, tvg_logo, is_vpn, is_hd = extract_extinf_meta(line)
            if is_vpn:
                cur_meta = None
                continue
            label = match_target_channel(ch_name)
            cur_meta = (label, tvg_id, tvg_logo, is_hd) if label else None
        elif not line.startswith("#") and cur_meta:
            label, tvg_id, tvg_logo, is_hd = cur_meta
            cur_meta = None
            if not is_junk_url(line):
                items.append({
                    "name": label,
                    "tvg_id": tvg_id,
                    "tvg_logo": tvg_logo,
                    "url": line,
                    "priority": 1 if is_hd else 2,
                })
    return items


def run_builder() -> None:
    t0 = time.time()
    cfg = load_config()
    sources = cfg.get("sources") or DEFAULT_SOURCES
    only_alive = bool(cfg.get("only_alive", False))
    max_per_channel = int(cfg.get("max_per_channel", 3))

    candidates: list[dict] = list()
    meta_by_name: dict[str, dict[str, str]] = {}

    for name, url in MY_DIRECT_PARTS:
        candidates.append({
            "name": name,
            "tvg_id": "",
            "tvg_logo": "",
            "url": url,
            "priority": 0,
        })

    status_lines = [f"Updated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}"]

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(http_get, sources))

    for src, text in zip(sources, results):
        if not text:
            status_lines.append(f"FAIL | {src}")
            continue
        parsed = parse_for_my_playlist(text)
        status_lines.append(f"OK ({len(parsed)}) | {src}")
        for item in parsed:
            candidates.append(item)
            nm = item["name"]
            if nm not in meta_by_name:
                meta_by_name[nm] = {"tvg_id": "", "tvg_logo": ""}
            if item["tvg_id"] and not meta_by_name[nm]["tvg_id"]:
                meta_by_name[nm]["tvg_id"] = item["tvg_id"]
            if item["tvg_logo"] and not meta_by_name[nm]["tvg_logo"]:
                meta_by_name[nm]["tvg_logo"] = item["tvg_logo"]

    seen_urls: set[str] = set()
    unique_candidates: list[dict] = list()
    candidates.sort(key=lambda x: x["priority"])

    for item in candidates:
        u = item["url"]
        if u in seen_urls:
            continue
        seen_urls.add(u)
        nm = item["name"]
        if nm in meta_by_name:
            if not item["tvg_id"]:
                item["tvg_id"] = meta_by_name[nm]["tvg_id"]
            if not item["tvg_logo"]:
                item["tvg_logo"] = meta_by_name[nm]["tvg_logo"]
        unique_candidates.append(item)

    if only_alive:
        with ThreadPoolExecutor(max_workers=32) as pool:
            checked = list(pool.map(check_stream_alive, unique_candidates))
        alive_items = [x for x in checked if x is not None]
    else:
        alive_items = unique_candidates

    per_channel_counts: Counter[str] = Counter()
    final_items: list[dict] = list()
    for item in alive_items:
        nm = item["name"]
        if max_per_channel > 0 and per_channel_counts[nm] >= max_per_channel:
            continue
        per_channel_counts[nm] += 1
        final_items.append(item)

    lines = [f'#EXTM3U x-tvg-url="{EPG_URL}"']
    for item in final_items:
        attrs: list[str] = list()
        if item["tvg_id"]:
            attrs.append(f'tvg-id="{item["tvg_id"]}"')
        if item["tvg_logo"]:
            attrs.append(f'tvg-logo="{item["tvg_logo"]}"')
        attrs.append('group-title="Избранное"')
        attr_str = (" " + " ".join(attrs)) if attrs else ""
        lines.append(f'#EXTINF:-1{attr_str},{item["name"]}')
        lines.append(item["url"])

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    elapsed = round(time.time() - t0, 2)
    status_lines.insert(1, f"Total channels: {len(final_items)} | Unique channels: {len(per_channel_counts)} | Time: {elapsed}s")
    with open(STATUS, "w", encoding="utf-8") as f:
        f.write("\n".join(status_lines) + "\n")


if __name__ == "__main__":
    run_builder()

