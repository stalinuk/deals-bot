"""Brand-wide discount watch: alert for ANY product of a brand (e.g. Apple) that is
at least N% off, even if it isn't on your products list.

It reads new Slickdeals posts and works out the discount from the post title, e.g.
  "Apple iPad 10th Gen $174 (Reg. $349)"        -> 50% off
  "Apple Pencil 2nd Gen 55% off $58"            -> 55% off
  "Apple AirTag 4-Pack $49, Save $50"           -> 50% off
Posts that say only "up to 50% off" are skipped (no real price for one product).
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone

import slickdeals

last_scanned = 0  # posts read by the most recent find_* call (shown in the log)
from matching import CONDITION_WORDS
from scrapers import parse_price

APPLE_PRODUCTS = (
    "iphone", "ipad", "macbook", "imac", "mac mini", "mac studio", "mac pro", "airpods",
    "airpod", "apple watch", "apple tv", "apple pencil", "airtag", "homepod",
    "magic keyboard", "magic mouse", "magic trackpad", "apple vision", "studio display",
    "pro display", "apple magsafe", "apple usb-c", "apple 20w", "apple 35w", "apple 70w",
)
NOT_PRODUCTS = (  # the fruit, not the company
    "juice", "cider", "vinegar", "sauce", "pie", "chips", "snack", "fruit", "candle",
    "apple jacks", "big apple", "applebee",
)
THIRD_PARTY = re.compile(
    r"\b(for|compatible with|fits|works with)\s+(the\s+)?(apple|iphone|ipad|airpods?|macbook|mac|airtag)\b"
)

PRICE = r"\$\s?(\d[\d,]*(?:\.\d{1,2})?)"
LIST_PRICE = re.compile(
    r"\b(?:reg(?:ular)?|list(?: price)?|was|msrp|orig(?:inal(?:ly)?)?|retail|normally|compare at)"
    r"\.?\s*:?\s*(?:price\s*:?\s*)?" + PRICE,
    re.I,
)
SAVE_AMOUNT = re.compile(r"\bsave\s+" + PRICE, re.I)
PERCENT_OFF = re.compile(r"\b(\d{2})\s?%\s*off\b", re.I)
UP_TO = re.compile(r"\bup to\s+\d{2}\s?%", re.I)


@dataclass
class DiscountDeal:
    id: str
    title: str
    link: str
    price: float | None
    discount: int  # percent off (100 for free)
    free: bool = False


# "FREE" as the price - not "Free Shipping", "+ Free Gift Card", "Sugar-Free", ...
FREE_WORD = re.compile(r"(?<![-\w])free\b", re.I)
NOT_FREE_AFTER = re.compile(
    r"^\W*(shipping|ship|s/h|s&h|delivery|returns?|store pickup|pickup|in-store pickup|trial|"
    r"\$|gift card|gc\b|w/|with)", re.I,
)
NOT_FREE_BEFORE = re.compile(
    r"(\+|w/|with|and|&|plus|gluten|sugar|hands|tax|fat|cord|bpa|worry|duty|hassle|interest|"
    r"fee|ad|scent|fragrance|toll|lactose|dairy|cruelty|caffeine|wire|cable|rust|drip)\s*$", re.I,
)


def is_free(title: str) -> bool:
    """True when the post is a freebie: "FREE Game on Epic", "Free Sample ...", "$0"."""
    if re.search(r"\btrial\b", title, re.I):  # "Free 3-month trial" is not a freebie
        return False
    if re.search(r"\$\s?0(?:\.00)?(?![\d.])", title):
        return True
    for m in FREE_WORD.finditer(title):
        if NOT_FREE_AFTER.search(title[m.end():m.end() + 20]):
            continue
        if NOT_FREE_BEFORE.search(title[max(0, m.start() - 12):m.start()]):
            continue
        return True
    return False


def is_brand_product(title: str) -> bool:
    t = title.lower()
    if any(re.search(rf"\b{re.escape(w)}\b", t) for w in CONDITION_WORDS):
        return False
    if THIRD_PARTY.search(t) or any(re.search(rf"\b{re.escape(w)}", t) for w in NOT_PRODUCTS):
        return False
    return any(w in t for w in APPLE_PRODUCTS) or t.startswith("apple ")


def discount_percent(title: str, price: float | None) -> int | None:
    """Percent off stated in or computable from a deal title, or None."""
    best = None
    if price:
        m = LIST_PRICE.search(title)
        if m:
            reg = parse_price(m.group(1))
            if reg and reg > price:
                best = round((1 - price / reg) * 100)
        if best is None:
            m = SAVE_AMOUNT.search(title)
            if m:
                save = parse_price(m.group(1))
                if save:
                    best = round(save / (price + save) * 100)
    for m in PERCENT_OFF.finditer(title):
        if UP_TO.search(title[max(0, m.start() - 7):m.end()]):
            continue
        pct = int(m.group(1))
        best = max(best or 0, pct)
    return best


def find_deals(cfg: dict) -> list[DiscountDeal]:
    min_pct = int(cfg.get("min_discount", 50))
    max_age_h = float(cfg.get("max_age_hours", 72))
    global last_scanned
    last_scanned = 0
    seen_ids = set()
    result = []
    for query in cfg.get("queries") or ["Apple"]:
        for d in slickdeals.search(query):
            if d.id in seen_ids:
                continue
            seen_ids.add(d.id)
            last_scanned += 1
            if d.posted and (datetime.now(timezone.utc) - d.posted).total_seconds() > max_age_h * 3600:
                continue
            if not is_brand_product(d.title):
                continue
            pct = discount_percent(d.title, d.price)
            if pct is not None and pct >= min_pct:
                result.append(DiscountDeal(d.id, d.title, d.link, d.price, pct))
    return result


def find_hot_deals(cfg: dict) -> list[DiscountDeal]:
    """Any new Slickdeals post (any product) at >= min_discount% off, or FREE."""
    min_pct = int(cfg.get("min_discount", 70))
    want_free = cfg.get("include_free", True)
    max_age_h = float(cfg.get("max_age_hours", 24))
    global last_scanned
    last_scanned = 0
    seen_ids = set()
    result = []
    for url in cfg.get("feeds") or slickdeals.ALL_DEALS_FEEDS:
        for d in slickdeals.read_feed(url):
            if d.id in seen_ids or d.title in seen_ids:
                continue
            seen_ids.update((d.id, d.title))
            last_scanned += 1
            if d.posted and (datetime.now(timezone.utc) - d.posted).total_seconds() > max_age_h * 3600:
                continue
            t = d.title.lower()
            if any(re.search(rf"\b{re.escape(w)}\b", t) for w in CONDITION_WORDS):
                continue
            if want_free and is_free(d.title):
                result.append(DiscountDeal(d.id, d.title, d.link, 0.0, 100, free=True))
                continue
            pct = discount_percent(d.title, d.price)
            if pct is not None and pct >= min_pct:
                result.append(DiscountDeal(d.id, d.title, d.link, d.price, pct))
    return result


# ---------- Category watch: e.g. any 55" height-adjustable table at 50%+ off ----------

def size_pattern(inches: float) -> re.Pattern:
    """Matches a width like 55", 55'', 55 in, 55-inch, 55x24, 55 x 28, 24"x55", 140cm."""
    n = re.escape(f"{inches:g}")
    unit = r"(?:\"|''|”|″|\s*-?\s*in(?:ch(?:es)?)?\b|\s*-?\s*inch)"
    parts = [
        rf"(?<![\d.]){n}{unit}",                          # 55" / 55 inch / 55-in
        rf"(?<![\d.$]){n}\s*{unit}?\s*[x×]\s*\d",          # 55x24 / 55" x 28
        rf"\d\s*{unit}?\s*[x×]\s*{n}(?![\d.])",            # 24 x 55
    ]
    cm = round(inches * 2.54)
    parts.append(rf"(?<![\d.])(?:{cm - 1}|{cm}|{cm + 1})\s*cm\b")  # 55" ~ 140 cm
    return re.compile("|".join(parts), re.I)


def _phrase(p: str) -> re.Pattern:
    # "sit stand" also matches "sit-stand" / "sit/stand"
    words = [re.escape(w) for w in re.split(r"[\s\-/]+", p.lower().strip()) if w]
    return re.compile(r"\b" + r"[\s\-/]*".join(words) + r"\b", re.I)


def category_title_ok(title: str, cfg: dict) -> bool:
    t = title.lower()
    if any(re.search(rf"\b{re.escape(w)}\b", t) for w in CONDITION_WORDS):
        return False
    if any(_phrase(w).search(t) for w in cfg.get("exclude") or ()):
        return False
    if cfg.get("size_inches") and not size_pattern(float(cfg["size_inches"])).search(title):
        return False
    # every group needs at least one of its phrases in the title
    for group in cfg.get("match_all") or ():
        group = [group] if isinstance(group, str) else group
        if not any(_phrase(p).search(t) for p in group):
            return False
    return True


def find_category_deals(cfg: dict) -> list[DiscountDeal]:
    """New Slickdeals posts in a product category (from search queries) at >= min_discount% off."""
    min_pct = int(cfg.get("min_discount", 50))
    max_age_h = float(cfg.get("max_age_hours", 72))
    global last_scanned
    last_scanned = 0
    seen_ids = set()
    result = []
    for query in cfg.get("queries") or [cfg["name"]]:
        for d in slickdeals.search(query):
            if d.id in seen_ids:
                continue
            seen_ids.add(d.id)
            last_scanned += 1
            if d.posted and (datetime.now(timezone.utc) - d.posted).total_seconds() > max_age_h * 3600:
                continue
            if not category_title_ok(d.title, cfg):
                continue
            pct = discount_percent(d.title, d.price)
            if pct is not None and pct >= min_pct:
                result.append(DiscountDeal(d.id, d.title, d.link, d.price, pct))
    return result


# ---------- Brand watch directly on Walmart (not only Slickdeals) ----------

WALMART_QUERIES = ["apple watch", "airpods", "ipad", "macbook", "iphone", "apple pencil",
                   "airtag", "apple tv", "homepod", "imac"]
walmart_debug = ""  # why nothing matched, shown in the log


def find_walmart_deals(cfg: dict) -> list[DiscountDeal]:
    """Brand products in Walmart search results whose price is >= min_discount% below the
    crossed-out "was" price Walmart shows, e.g. Apple Watch Series 11 $124.75 (was $499)."""
    import store_search  # local import: store_search imports scrapers too

    min_pct = int(cfg.get("min_discount", 50))
    brand = str(cfg.get("brand", "Apple")).lower()
    global last_scanned, walmart_debug
    last_scanned = 0
    seen, result, errors, with_was, sample = set(), [], [], 0, None
    # Walmart blocks bots that search a lot, so do a few searches per run: the first query
    # (Apple Watch) every run, the others in rotation (each one about every hour).
    queries = list(cfg.get("walmart_queries") or WALMART_QUERIES)
    per_run = max(1, int(cfg.get("walmart_searches_per_run", 3)))
    rest = queries[1:]
    if rest and per_run > 1:
        start = (int(time.time()) // 900) * (per_run - 1) % len(rest)
        queries = [queries[0]] + [rest[(start + i) % len(rest)] for i in range(min(per_run - 1, len(rest)))]
    else:
        queries = queries[:1]
    for query in queries:
        try:
            items = store_search.walmart_items(query)
        except Exception as exc:
            errors.append(f"{query}: {type(exc).__name__}: {str(exc)[:80]}")
            if "captcha" in str(exc).lower() or "bot" in str(exc).lower():
                break  # blocked: more searches now would only make it worse
            continue
        for it in items:
            if it["url"] in seen:
                continue
            seen.add(it["url"])
            last_scanned += 1
            if it["was"]:
                with_was += 1
            elif sample is None and it["raw_price_info"]:
                sample = it["raw_price_info"]
            if it["brand"] and str(it["brand"]).lower() != brand:
                continue  # third-party bands, cases, chargers ...
            if not is_brand_product(it["name"]) or it["in_stock"] is False or not it["was"]:
                continue
            pct = round((1 - it["price"] / it["was"]) * 100)
            if pct >= min_pct:
                title = f"{it['name'][:110]} - Walmart ${it['price']:,.2f} (was ${it['was']:,.2f})"
                # id includes the price, so a further drop alerts again
                result.append(DiscountDeal(f"{it['url']}|{it['price']}", title, it["url"], it["price"], pct))
    walmart_debug = f"searched {', '.join(queries)}; {with_was} listing(s) showed a was-price"
    if errors:
        walmart_debug += f"; {len(errors)} search(es) failed: {errors[0]}"
        if not last_scanned:
            raise RuntimeError(walmart_debug)
    if last_scanned and not with_was and sample:
        walmart_debug += f"; sample priceInfo: {json.dumps(sample)[:300]}"
    return result
