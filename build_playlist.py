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
EPG_URL = "http://epg.one"

JUNK_URL = re.compile(
    r"^(?:https?://(?:127\.0\.0\.1|localhost|0\.0\.0\.0|\[?::1\]?)(?::\d+)?(?:/|$)"
    r"|https?://(?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3)\.)"
    r"|https?://[^/]*:(?:0|1)/)",
    re.IGNORECASE,
)

# Актуальные источники (включая ваши из config-tv-check.json и стабильные GitHub-листы)
DEFAULT_SOURCES = [
    ("https://", "raw.githubusercontent.com", "/blackbirdstudiorus/IPTVPlay/main/IPTVPlay.m3u"),
    ("https://", "raw.githubusercontent.com", "/blackbirdstudiorus/IPTVPlay/main/KionPlus.m3u"),
    ("https://", "karnei4.github.io", "/Films-FREE-Karnei4.m3u"),
    ("https://", "romaxa55.github.io", "/world_ip_tv/output/index.m3u"),
    ("https://", "spirt007.github.io", "/Tvru/Rus.m3u"),
    ("https://", "ngrch.github.io", "/iptv/ru.m3u"),
    ("https://", "raw.githubusercontent.com", "/Dimonovich/TV/Dimonovich/FREE/TV"),
    ("https://", "raw.githubusercontent.com", "/IPTVSHARED/VeronaTV/refs/heads/main/VeronaTV.m3u"),
    ("https://", "raw.githubusercontent.com", "/artem-art998/IPTVru/refs/heads/main/iptv126.m3u"),
    ("https://", "iptv-org.github.io", "/iptv/countries/ru.m3u"),
    ("https://", "smolnp.github.io", "/IPTVru/IPTVru.m3u"),
    ("https://", "satexpresstv.ru", "/apk/setv.m3u"),
    ("https://", "gclnk.com", "/lf4JtBLc"),
]

# Базовые 100% рабочие каналы в РФ (не проверяются с IP GitHub Actions)
MY_DIRECT_PARTS = [
    # Базовые эфирные и кино
    ("НТВ", "https://", "cdn.ntv.ru", "/ntv0_hd/tracks-v1a1/playlist.m3u8"),
    ("НТВ Хит", "https://", "cdn.ntv.ru", "/th_hit/tracks-v1a1/playlist.m3u8"),
    ("НТВ Сериал", "https://", "cdn.ntv.ru", "/th_serial/tracks-v1a1/playlist.m3u8"),
    ("Неизвестная Россия", "https://", "cdn.ntv.ru", "/unknown_russia/tracks-v1a1/playlist.m3u8"),
    ("Домашний", "https://", "flussonic.mkpnet.ru", "/tv-b515ccce67923f8a/video.m3u8"),
    ("Советское кино", "https://", "stitch.teletarget.ru", "/vintera/sovietmovie/index.m3u8"),
    ("Неизвестная планета", "http://", "stitch.teletarget.ru", "/api/v1/hls/vintera/neplaneta/index.m3u8"),
    ("Кино 1 International", "https://", "kino-1.catcast.tv", "/content/38617/index.m3u8"),
    ("RT Doc HD", "https://", "rttv.com", "/dvr/rtdru/rtdru1080.m3u8"),
    ("Моя Планета", "http://", "vod.tuva.ru", "/myplanet/index.m3u8"),
    ("Ретро ТВ", "http://", "176.118.197.101", "/Retro/index.m3u8"),

    # Новый список каналов (прямые потоки без старых каналов)
    ("Мосфильм. Золотая коллекция", "http://", "5.8.11.96:8099", "/mosfilmhd/index.m3u8"),
    ("Мосфильм. Золотая коллекция", "http://", "178.134.1.158:8081", "/mosfilm/index.m3u8"),
    ("Nat Geo Wild", "http://", "178.217.72.72", "/Nat_Geo_Wild_HD/index.m3u8"),
    ("Nat Geo Wild", "http://", "91.194.191.241:8081", "/chid112/tracks-v1a1/mono.m3u8"),
    ("National Geographic", "http://", "178.217.72.72", "/National_Geographic_HD/index.m3u8"),
    ("National Geographic", "http://", "46.8.46.14", "/National_Geographic/index.m3u8"),
    ("Discovery", "http://", "178.217.72.72", "/Discovery_HD/index.m3u8"),
    ("Discovery", "http://", "iptv46.mcx-ix.ru:8077", "/DiscoveryChannelHD/index.m3u8"),
    ("Телепутешествия", "http://", "31.148.48.15", "/Teleputeshestviya/index.m3u8"),
    ("Большая Азия", "https://", "live-bigasia.cdnvideo.ru", "/bigasia/bigasia.smil/playlist.m3u8"),
    ("365 дней", "http://", "45.11.139.43:8555", "/365dney/index.m3u8"),
    ("Viju History", "http://", "iptv46.mcx-ix.ru:8077", "/History-HD/index.m3u8"),
    ("Viju History", "http://", "91.194.191.241:8081", "/chid105/tracks-v1a1/mono.m3u8"),
]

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
]

# Домены с мертвыми/протухающими токенами и геоблоком (из анализа ваших источников)
DEAD_HOSTS = (
    "127.0.0.1", "localhost", "splay.uz", "cinerama.uz",
    "188.190.222.53", "ott.tricolor.tv", "peers.tv",
    "bl.rutube.ru", "arbiter.bolshoe.tv", "hls.stb.md"
)

SKIP_WORDS_RE = re.compile(r"(?:\b(?:science|investigation|id|tlc|animal)\b|\+[247])", re.IGNORECASE)
TVG_ID_RE = re.compile(r'tvg-id="([^"]*)"', re.IGNORECASE)
TVG_LOGO_RE = re.compile(r'tvg-logo="([^"]*)"', re.IGNORECASE)


def load_config() -> dict:
    if not os.path.exists(CONFIG):
        return {}
    with open(CONFIG, "r", encoding="utf-8") as f:
        content = f.read().strip()
        return json.loads(content) if content else {}


def extract_extinf_meta(extinf_line: str) -> tuple[str, str, str, bool]:
    """Возвращает (очищенное_имя, tvg_id, tvg_logo, is_vpn_group)."""
    if "," not in extinf_line:
        return "", "", "", False
    meta_part, name_part = extinf_line.rsplit(",", 1)

    is_vpn = "(vpn" in meta_part.lower()

    raw = name_part.strip().strip('"').strip()
    raw = re.sub(r"\s*\([^)]*\)", "", raw)
    raw = re.sub(r"\b(?:HD|FHD|SD|4K)\b", "", raw, flags=re.IGNORECASE)
    clean_name = re.sub(r"\s{2,}", " ", raw).strip()

    id_match = TVG_ID_RE.search(meta_part)
    logo_match = TVG_LOGO_RE.search(meta_part)
    tvg_id = id_match.group(1).strip() if id_match else ""
    tvg_logo = logo_match.group(1).strip() if logo_match else ""

    return clean_name, tvg_id, tvg_logo, is_vpn


def match_target_channel(raw_name: str) -> str | None:
    cleaned = raw_name.lower()
    if SKIP_WORDS_RE.search(cleaned):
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
    # Отсекаем рекламные mp4-заглушки
    if u_low.endswith(".mp4"):
        return True
    if any(bad in u_low for bad in DEAD_HOSTS):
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
    try:
        req = urllib.request.Request(item["url"], method="GET", headers={"User-Agent": UA, "Range": "bytes=0-512"})
        with urllib.request.urlopen(req, timeout=4, context=ctx) as r:
            if r.status in (200, 206, 301, 302, 307, 308):
                return item
    except urllib.error.HTTPError as e:
        if e.code in (403, 451, 405):
            return item
    except Exception:
        pass
    return None


def parse_for_my_playlist(text: str) -> list[dict]:
    items: list[dict] = []
    cur_meta: tuple[str, str, str] | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.upper().startswith("#EXTINF"):
            ch_name, tvg_id, tvg_logo, is_vpn = extract_extinf_meta(line)
            if is_vpn:
                cur_meta = None
                continue
            label = match_target_channel(ch_name)
            cur_meta = (label, tvg_id, tvg_logo) if label else None
            continue
        if line.startswith("#"):
            continue
        if cur_meta:
            if not is_junk_url(line):
                items.append({
                    "name": cur_meta[0],
                    "tvg_id": cur_meta[1],
                    "tvg_logo": cur_meta[2],
                    "group": "ТВ",
                    "url": line,
                })
            cur_meta = None
    return items


def parse_general_playlist(text: str, cfg: dict) -> list[dict]:
    include_names = {n.lower().strip() for n in cfg.get("include_names", []) if n.strip()}
    exclude_names = {n.lower().strip() for n in cfg.get("exclude_exact_names", []) if n.strip()}
    items: list[dict] = []
    cur_meta: tuple[str, str, str] | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.upper().startswith("#EXTINF"):
            ch_name, tvg_id, tvg_logo, is_vpn = extract_extinf_meta(line)
            ch_lower = ch_name.lower()
            if is_vpn or ch_lower in exclude_names or (include_names and ch_lower not in include_names):
                cur_meta = None
                continue
            cur_meta = (ch_name, tvg_id, tvg_logo)
            continue
        if line.startswith("#"):
            continue
        if cur_meta:
            if not is_junk_url(line):
                items.append({
                    "name": cur_meta[0],
                    "tvg_id": cur_meta[1],
                    "tvg_logo": cur_meta[2],
                    "group": cfg.get("force_group") or "ТВ",
                    "url": line,
                })
            cur_meta = None
    return items


def format_extinf(ch: dict) -> str:
    attrs = []
    if ch.get("tvg_id"):
        attrs.append(f'tvg-id="{ch["tvg_id"]}"')
    if ch.get("tvg_logo"):
        attrs.append(f'tvg-logo="{ch["tvg_logo"]}"')
    attrs.append(f'group-title="{ch["group"]}"')
    line = f'#EXTINF:-1 {" ".join(attrs)},{ch["name"]}\n'
    if "cdn.ntv.ru" in ch["url"]:
        line += f"#EXTVLCOPT:http-user-agent={UA}\n"
    return f"{line}{ch['url']}\n"


def main():
    start_time = time.time()
    cfg = load_config()
    is_my_playlist = "config-my" in os.path.basename(CONFIG) or cfg.get("mode") == "my"

    final_channels: list[dict] = []
    seen_urls = set()

    sources = cfg.get("sources") or [f"{p}{h}{path}" for p, h, path in DEFAULT_SOURCES]
    timeout_src = int(cfg.get("timeout_sec", 8))

    if is_my_playlist:
        for name, proto, host, path in MY_DIRECT_PARTS:
            url = f"{proto}{host}{path}"
            if url not in seen_urls:
                seen_urls.add(url)
                final_channels.append({"name": name, "tvg_id": "", "tvg_logo": "", "group": "ТВ", "url": url})

    with ThreadPoolExecutor(max_workers=8) as pool:
        texts = list(pool.map(lambda u: http_get(u, timeout_src), sources))

    candidates: list[dict] = []
    for text in texts:
        if not text:
            continue
        parsed = parse_for_my_playlist(text) if is_my_playlist else parse_general_playlist(text, cfg)
        for item in parsed:
            if item["url"] not in seen_urls:
                seen_urls.add(item["url"])
                candidates.append(item)

    if cfg.get("check_streams", True):
        with ThreadPoolExecutor(max_workers=20) as pool:
            checked = [res for res in pool.map(check_stream_alive, candidates) if res]
    else:
        checked = candidates

    meta_by_name = {
        ch["name"]: (ch["tvg_id"], ch["tvg_logo"])
        for ch in checked if ch.get("tvg_id") or ch.get("tvg_logo")
    }
    for ch in final_channels:
        if ch["name"] in meta_by_name:
            ch["tvg_id"], ch["tvg_logo"] = meta_by_name[ch["name"]]

    name_counts = Counter(ch["name"] for ch in final_channels)
    max_per_channel = int(cfg.get("max_per_channel", 4))
    for ch in checked:
        if name_counts[ch["name"]] < max_per_channel:
            final_channels.append(ch)
            name_counts[ch["name"]] += 1

    if len(final_channels) >= 5:
        with open(OUT, "w", encoding="utf-8") as f:
            f.write(f'#EXTM3U url-tvg="{cfg.get("epg_url", EPG_URL)}"\n')
            for ch in final_channels:
                f.write(format_extinf(ch))

    elapsed = round(time.time() - start_time, 2)
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with open(STATUS, "w", encoding="utf-8") as f:
        f.write(f"Updated: {now_str}\nChannels: {len(final_channels)}\nTime: {elapsed}s\n")

    print(f"Done: {len(final_channels)} channels ({os.path.basename(OUT)})")


if __name__ == "__main__":
    main()
