import json, urllib.request
from scrapers import fetch
SUBS = ["WalmartClearance", "Clearance", "HiddenClearance", "walmart", "couponing", "deals", "frugal"]
for sub in SUBS:
    for kind, url in (("json", f"https://www.reddit.com/r/{sub}/new.json?limit=8"),
                      ("rss", f"https://www.reddit.com/r/{sub}/new/.rss"),
                      ("old-json", f"https://old.reddit.com/r/{sub}/new.json?limit=8")):
        for client in ("urllib", "curl_cffi"):
            try:
                if client == "urllib":
                    req = urllib.request.Request(url, headers={"User-Agent": "linux:deals-bot:1.0 (personal deal alerts)"})
                    body = urllib.request.urlopen(req, timeout=20).read().decode()
                else:
                    body = fetch(url)
                    body = body if isinstance(body, str) else json.dumps(body)
                if kind.endswith("json"):
                    posts = json.loads(body)["data"]["children"]
                    titles = [p["data"]["title"][:70] for p in posts[:3]]
                    info = f"OK {len(posts)} posts; newest {posts[0]['data']['created_utc'] if posts else '-'}"
                else:
                    titles = []
                    info = f"OK {body.count('<entry>')} entries"
                print(f"{sub:17} {kind:8} {client:9} {info} | " + " || ".join(titles))
            except Exception as e:
                print(f"{sub:17} {kind:8} {client:9} FAIL {type(e).__name__}: {str(e)[:90]}")
