"""Read watch_links.txt: one "link price" per line -> products for the bot to check."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

from scrapers import store_name

# Ad/search tracking only. Everything else stays: Walmart's conditionCode, for
# example, decides whether the page shows the new or the restored item.
TRACKING = re.compile(r"^(ath.*|utm_.*|from|ssp|adsredirect|gclid|fbclid)$", re.I)
PRICE = re.compile(r"^\$?(\d[\d,]*(?:\.\d{1,2})?)\$?$")


def clean_url(url: str) -> str:
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not TRACKING.match(k)]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


def _name_from_url(url: str) -> str:
    """Readable fallback name; alerts use the page's own title."""
    words = [unquote(s).replace("-", " ").strip() for s in urlsplit(url).path.split("/")]
    best = max(words, key=len, default="")
    return best[:80] if " " in best else f"{store_name(url)} item {best}"


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    products, seen = [], set()
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        words = line.split()
        urls = [w for w in words if w.lower().startswith(("http://", "https://"))]
        prices = [m.group(1) for w in words if (m := PRICE.match(w))]
        if len(urls) != 1 or len(prices) != 1:
            print(f"watch_links.txt line {number} skipped - needs one link and one price: {line[:80]}")
            continue
        url = clean_url(urls[0])
        if url in seen:
            print(f"watch_links.txt line {number} skipped - this link is already listed above")
            continue
        seen.add(url)
        products.append({
            "name": _name_from_url(url),
            "target_price": float(prices[0].replace(",", "")),
            "stores": [{"url": url}],
            "exact_link": True,
            "any_condition": "any" in (w.lower() for w in words),
            "require_in_stock": True,
            "slickdeals": False,      # Slickdeals alerts come from products.yaml
            "search_stores": False,
        })
    return products
