# -*- coding: utf-8 -*-
"""Скачивает рыночные фото D&V STORE с li-phone.ru, переводит в JPEG 800px и раскладывает по media/<категория>/<артикул>.jpg.

Запускается в GitHub Actions (у раннера есть прямой доступ к li-phone.ru).
Результат: media/**.jpg и media/map.json (ключ позиции -> относительный путь).
"""
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from PIL import Image

PRICES_URL = os.environ.get("PRICES_URL", "https://dvstore-prices.spru.run/api/prices")
OUT_DIR = os.environ.get("OUT_DIR", "media")
PROXIES = [
    None,
    "https://api.allorigins.win/raw?url={q}",
    "https://api.codetabs.com/v1/proxy?quest={q}",
    "https://api.cors.lol/?url={q}",
]
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
WORKERS = int(os.environ.get("WORKERS", "12"))


def safe(name):
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", str(name or "")).strip("-")
    return s or "x"


def fetch(url, tries=3):
    last = None
    for attempt in range(tries):
        for p in PROXIES:
            target = url if p is None else p.format(q=requests.utils.quote(url, safe=""))
            try:
                r = requests.get(target, timeout=45, headers={"User-Agent": UA, "Accept": "*/*"})
                if r.status_code == 200 and len(r.content) > 500:
                    return r.content
                last = "%s -> %s %s" % (target, r.status_code, len(r.content))
            except Exception as exc:
                last = "%s -> %s" % (target, exc)
        time.sleep(2 + attempt * 3)
    raise RuntimeError("не скачано %s: %s" % (url, last))


def convert(raw, dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".tmp"
    with open(tmp, "wb") as f:
        f.write(raw)
    try:
        im = Image.open(tmp)
        im = im.convert("RGB")
        if im.width > 800:
            im = im.resize((800, round(im.height * 800 / im.width)), Image.LANCZOS)
        im.save(dest, "JPEG", quality=72, optimize=True, progressive=True)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return os.path.getsize(dest)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    data = requests.get(PRICES_URL, timeout=90).json()
    items = data.get("items", data if isinstance(data, list) else [])
    rows = []
    for it in items:
        if it.get("source") == "own":
            continue
        url = it.get("photo_url") or ""
        if not url.startswith("https://li-phone.ru/media/"):
            continue
        rows.append((it.get("key", ""), url, it.get("category", ""), it.get("sku", "")))
    print("позиций с рыночным фото: %d" % len(rows), flush=True)

    used = {}
    for _, url, cat, sku in rows:
        rel_dir = os.path.join(safe(cat), safe(sku))
        rel = rel_dir + ".jpg"
        if rel in used and used[rel] != url:
            n = 2
            while "%s-%d.jpg" % (rel_dir, n) in used:
                n += 1
            rel = "%s-%d.jpg" % (rel_dir, n)
        used[rel] = url
    print("уникальных путей: %d" % len(used), flush=True)

    mapping = {}
    failed = []
    total = [0]

    def work(item):
        rel, url = item
        dest = os.path.join(OUT_DIR, rel)
        try:
            if os.path.exists(dest) and os.path.getsize(dest) > 1000:
                size = os.path.getsize(dest)
            else:
                raw = fetch(url)
                size = convert(raw, dest)
            return rel, size, None
        except Exception as exc:
            return rel, 0, str(exc)

    done = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for rel, size, err in pool.map(work, list(used.items())):
            done += 1
            if err:
                print("[%d/%d] FAIL %s: %s" % (done, len(used), rel, err), flush=True)
                failed.append(rel)
                continue
            url = used[rel]
            for key, u, _c, _s in rows:
                if u == url:
                    mapping[key] = rel
                    break
            total[0] += size
            if done % 100 == 0:
                print("[%d/%d] готово, %.1f МБ" % (done, len(used), total[0] / 1024 / 1024), flush=True)

    with open(os.path.join(OUT_DIR, "map.json"), "w", encoding="utf-8") as f:
        json.dump({"count": len(mapping), "bytes": total[0], "items": mapping}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT_DIR, "failed.json"), "w", encoding="utf-8") as f:
        json.dump(failed, f, ensure_ascii=False, indent=1)
    print("ГОТОВО: %d файлов, %.1f МБ, ошибок %d" % (len(mapping), total[0] / 1024 / 1024, len(failed)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
