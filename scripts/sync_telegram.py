#!/usr/bin/env python3
"""Sync Hinode's Telegram channel into the website's New Arrivals.

Reads the public preview at https://t.me/s/hinodeluxuryjb, keeps posts that have
at least one photo and an RM price, and writes v4/stock.json plus one image per
item in v4/stock/. Posts it cannot read are skipped. If Telegram cannot be
reached, nothing is changed.
"""
import io, json, os, re, sys, datetime as dt

import requests
from bs4 import BeautifulSoup
from PIL import Image

CHANNEL = "hinodeluxuryjb"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "v4")
IMG_DIR = os.path.join(OUT_DIR, "stock")
JSON_PATH = os.path.join(OUT_DIR, "stock.json")
MAX_ITEMS = 12
PAGES = 3
UA = {"User-Agent": "Mozilla/5.0 (HinodeSiteSync)"}
MYT = dt.timezone(dt.timedelta(hours=8))

BRANDS = [
    ("Louis Vuitton", r"\blouis\s*vuitton\b|\blv\b"), ("Hermès", r"\bherm[eè]s\b"),
    ("Chanel", r"\bchanel\b"), ("Dior", r"\bdior\b|\babcdior\b|\blady\s*dior\b"), ("Goyard", r"\bgoyard\b"),
    ("Gucci", r"\bgucci\b"), ("Prada", r"\bprada\b"), ("Celine", r"\bc[eé]line\b"),
    ("Saint Laurent", r"\bsaint\s*laurent\b|\bysl\b"), ("Fendi", r"\bfendi\b"),
    ("Bottega Veneta", r"\bbottega\b"), ("Loewe", r"\bloewe\b"), ("Balenciaga", r"\bbalenciaga\b"),
    ("Givenchy", r"\bgivenchy\b"), ("Rolex", r"\brolex\b"), ("Cartier", r"\bcartier\b"),
    ("Omega", r"\bomega\b"), ("Patek Philippe", r"\bpatek\b"), ("Audemars Piguet", r"\baudemars\b|\bap\s+royal"),
    ("Tudor", r"\btudor\b"), ("Van Cleef & Arpels", r"\bvan\s*cleef\b|\bvca\b"), ("Tiffany", r"\btiffany\b"),
    ("Bvlgari", r"\bbvlgari\b|\bbulgari\b"),
]
WATCH_BRANDS = {"Rolex", "Omega", "Patek Philippe", "Audemars Piguet", "Tudor"}
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u25AA-\u25FE\u2190-\u21FF]+")
PRICE = re.compile(r"((?:from|special\s+price)\s*)?RM\s?(\d{1,3}(?:,\d{3})+|\d{4,})(?![\dkK])", re.I)
COND = re.compile(r"\b(NS|N|SA|S|AB|A|B|C)\s+condition\b|\b(brand\s*new|like\s*new)\b", re.I)
SKIP_LINE = re.compile(r"condition|photos?\s*&\s*viewing|hinode|eco\s*galleria|hardware|closure|handheld|microchip|whatsapp|dm\b|^#", re.I)


def clean(line):
    line = EMOJI.sub("", line)
    line = re.sub(r"#\S+", "", line)
    return re.sub(r"\s+", " ", line).strip(" \t-—·:!")


def is_shouty(s):
    letters = [c for c in s if c.isalpha()]
    return len(letters) > 3 and sum(c.isupper() for c in letters) / len(letters) > 0.7


def find_brand(text):
    for name, pat in BRANDS:
        if re.search(pat, text, re.I):
            return name
    return ""


def make_title(lines, brand):
    first = lines[0] if lines else ""
    if first and PRICE.search(first) and not is_shouty(first):
        t = PRICE.split(first)[0]
        t = re.sub(r"(special\s+price|from)\s*$", "", t, flags=re.I).strip(" ·—-:")
        if t:
            return t[:80]
    for ln in lines:
        if not ln or is_shouty(ln) or PRICE.search(ln) or SKIP_LINE.search(ln) or len(ln) < 3:
            continue
        if re.match(r"[A-Z]{1,3}\d{3,}", ln) and first and is_shouty(first):
            head = PRICE.split(first)[0].strip(" ·—-:")
            if head and find_brand(head):
                return head.title().replace("J12", "J12")[:80]
        if brand and not re.search(dict(BRANDS)[brand], ln, re.I):
            ln = f"{brand} {ln}"
        return ln[:80]
    t = PRICE.split(first)[0].strip(" ·—-:") if first else ""
    return (t.title() if is_shouty(t) else t)[:80] or brand


def parse(html):
    soup = BeautifulSoup(html, "html.parser")
    posts = []
    for m in soup.select(".tgme_widget_message"):
        try:
            pid = int((m.get("data-post") or "").split("/")[-1])
            photos = m.select("a.tgme_widget_message_photo_wrap")
            if not photos:
                continue
            tnode = m.select_one(".tgme_widget_message_text")
            raw = tnode.get_text("\n") if tnode else ""
            pm = None
            for c in PRICE.finditer(raw):
                before = raw[max(0, c.start() - 24):c.start()].lower()
                after = raw[c.end():c.end() + 2]
                if re.search(r"save|under|reference|retail|boutique|worth|was", before) or after[:1] in ("+", "起"):
                    continue
                pm = c
                break
            if not pm:
                continue
            lines = [clean(l) for l in raw.split("\n")]
            lines = [l for l in lines if l]
            brand = find_brand(raw)
            low = raw.lower()
            cm = COND.search(raw)
            cond = (cm.group(1).upper() if cm and cm.group(1) else (cm.group(2).capitalize() if cm else ""))
            acc = []
            for label, pat in [("Full set", r"full\s*set|fullset"), ("Box", r"\bbox\b"), ("Dust bag", r"dust\s*bag"),
                               ("Receipt", r"receipt"), ("Card", r"\bcard\b"), ("Strap", r"\bstrap\b"), ("Microchip", r"microchip")]:
                if re.search(pat, raw, re.I):
                    acc.append(label)
            if re.search(r"watch|手表|腕表|\bj12\b|\d{2}\s?mm\b|automatic|chronograph", raw, re.I) or brand in WATCH_BRANDS:
                cat = "watches"
            elif re.search(r"bracelet|necklace|\bring\b|earring|jewel|van\s*cleef|tiffany|\blove\b|juste", raw, re.I):
                cat = "jewellery"
            else:
                cat = "bags"
            prefix = (pm.group(1) or "").strip()
            price = (prefix.capitalize() + " " if prefix else "") + "RM" + pm.group(2)
            style = photos[0].get("style", "")
            um = re.search(r"url\('([^']+)'\)", style)
            if not um:
                continue
            tm = m.select_one("time[datetime]")
            date = ""
            if tm:
                date = dt.datetime.fromisoformat(tm["datetime"]).astimezone(MYT).strftime("%Y-%m-%d")
            details = "\n".join(lines)[:600]
            posts.append({
                "id": pid, "url": f"https://t.me/{CHANNEL}/{pid}", "date": date,
                "title": make_title(lines, brand), "brand": brand, "price": price,
                "condition": cond, "accessories": ", ".join(acc), "details": details,
                "category": cat, "image": f"stock/{pid}.jpg",
                "sold": bool(re.search(r"\bsold\b|已售|sold\s*out", low)), "_img": um.group(1),
            })
        except Exception as e:  # never crash on an odd post
            print("skip post:", e, file=sys.stderr)
    nxt = soup.select_one("link[rel=prev]")
    return posts, (nxt.get("href") if nxt else None)


def main():
    url = f"https://t.me/s/{CHANNEL}"
    found = {}
    try:
        for _ in range(PAGES):
            r = requests.get(url, headers=UA, timeout=30)
            r.raise_for_status()
            posts, nxt = parse(r.text)
            for p in posts:
                found[p["id"]] = p
            if not nxt:
                break
            url = "https://t.me" + nxt
    except Exception as e:
        print("Telegram unreachable, leaving files unchanged:", e)
        return 0
    if not found:
        print("No product posts found, leaving files unchanged.")
        return 0
    items = sorted(found.values(), key=lambda p: p["id"], reverse=True)[:MAX_ITEMS]
    os.makedirs(IMG_DIR, exist_ok=True)
    kept = []
    for it in items:
        path = os.path.join(IMG_DIR, f"{it['id']}.jpg")
        if not os.path.exists(path):
            try:
                r = requests.get(it["_img"], headers=UA, timeout=30)
                r.raise_for_status()
                im = Image.open(io.BytesIO(r.content)).convert("RGB")
                im.thumbnail((1000, 1000))
                im.save(path, "JPEG", quality=82)
            except Exception as e:
                print("image failed, skipping item", it["id"], e, file=sys.stderr)
                continue
        it.pop("_img", None)
        kept.append(it)
    if not kept:
        return 0
    want = {f"{it['id']}.jpg" for it in kept}
    for f in os.listdir(IMG_DIR):
        if f.endswith(".jpg") and f not in want:
            os.remove(os.path.join(IMG_DIR, f))
    old = None
    if os.path.exists(JSON_PATH):
        try:
            old = json.load(open(JSON_PATH, encoding="utf-8")).get("items")
        except Exception:
            old = None
    if old == kept:
        print("No changes.")
        return 0
    data = {"updated": dt.datetime.now(MYT).isoformat(timespec="minutes"), "items": kept}
    with open(JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"Wrote {len(kept)} items.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
