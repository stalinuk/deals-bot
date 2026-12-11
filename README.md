# DealsBot

Watches product prices at Amazon, Walmart, Target, Best Buy, Costco, Home Depot, Lowe's,
Walgreens (or any other store) and sends a push notification to your phone through
**ntfy** when the price drops to your target or lower. It runs on GitHub Actions every
2 hours, so your laptop can stay off.

```
products.yaml  ->  bot.py checks every store URL  ->  price <= target?  ->  ntfy push to phone
```

## 1. Set up ntfy on your phone

1. Open the ntfy app, tap **+**, and subscribe to a topic name that is hard to guess,
   e.g. `deals-` followed by random letters and numbers. Anyone who knows the name can read the topic, so don't use
   something like `deals`.
2. Keep that topic name for step 3.

## 2. Add your products

Edit [products.yaml](products.yaml). Put one line per product, with the name and your
target price:

```yaml
products:
  Apple AirPods Pro 3: 129
  Apple Watch Series 8: 200
```

**To watch one exact item,** add its link and your price to
[watch_links.txt](watch_links.txt), one per line:

```
https://www.walmart.com/ip/.../17773074002 200
```

You get an alert when that item is in stock at that price or less. Refurbished and used
listings are skipped unless you add the word `any` to the line. Slickdeals alerts are set
up in `products.yaml` and work as before.

**Store links are handled in the backend.** You never paste links. The bot gets them
from two places:

- [product_links.yaml](product_links.yaml): direct product links already filled in for
  your current products (Amazon, Walmart, Target, Costco, Best Buy).
- **Automatic discovery** for products you add later. With a free Brave Search API key
  (https://brave.com/search/api/) saved as the `BRAVE_API_KEY` secret, the bot looks up
  each new product's page on Amazon, Costco, Best Buy, Home Depot, Lowe's, and
  Walgreens. It remembers those links and refreshes them weekly, using only a few
  searches per product per week. Without the key, new products are still covered by the
  Walmart/Target name search and Slickdeals.

Every 2 hours, for each name, the bot also:

- **Searches Walmart and Target** by name and takes the lowest price on a listing that
  really matches. Every word of your product name has to be in the listing title.
- **Searches Slickdeals** for new deal posts. Deals from Amazon, Best Buy, Costco, and
  other stores usually get posted there within minutes.

Accessories (cases, bands, chargers), refurbished, open-box, and used items are
skipped, and so is anything priced under half your target.

Amazon, Home Depot, Lowe's, and Walgreens block searches from bots, and Costco's search
results load only in a real browser. To check those stores directly, add the exact
product link with the long form in the "ADVANCED" section at the bottom of
`products.yaml`. Amazon and Costco product links do work.

To check your links without sending anything:

```powershell
python bot.py --dry-run
```

## 3. Put it on GitHub (runs every 2 hours, laptop off)

1. Create a **public** GitHub repository and upload this folder, including `.github/`.
   - On public repos, GitHub Actions minutes are free and unlimited. A private repo
     gets 2,000 free minutes a month, and a check every 2 hours uses at least 360
     (each run is billed as at least 1 minute).
   - Your ntfy topic is kept as a secret, not in the code, so a public repo is safe.
2. In the repo, go to **Settings → Secrets and variables → Actions → New repository secret**:
   - `NTFY_TOPIC` = your topic name from step 1 (required)
   - `BESTBUY_API_KEY` = a free key from https://developer.bestbuy.com (optional; this is
     the only reliable way to read Best Buy prices)
   - `BRAVE_API_KEY` = free key from https://brave.com/search/api/ (optional; finds store
     links automatically for new products)
   - `NTFY_TOKEN` = only if you use a private or self-hosted ntfy server with logins
3. Go to **Actions → Deal checker → Run workflow** to start one run right away, and check
   the log. After that it runs by itself every 2 hours.

To change products later, edit `products.yaml` on GitHub (the pencil icon) and commit.
The next run uses the new settings.

## Slickdeals

Slickdeals isn't a store, so the bot reads its public RSS deal-search feed. When a **new**
deal post matches your product and its title shows a price at or below `target_price`,
you get a push that opens the post. Each post alerts you only once. Refurbished, renewed,
used, open-box, and case/cover posts are skipped. Amounts like "$100 off" or "$25 gift
card" aren't counted as the price. Turn it on per product with the `slickdeals:` block in
`products.yaml`.

### Apple 50%+ off at Walmart

The "any Apple product 50% off" watch also searches **Walmart directly** every 2 hours
(Apple Watch, AirPods, iPad, MacBook, iPhone, Apple Pencil, AirTag, Apple TV, HomePod, iMac).
When a new Apple listing's price is at least 50% below the crossed-out "was" price Walmart shows,
e.g. "Now $124.75, was $499.00", you get a push with a button to open it. Third-party
accessories, refurbished/restored, and out-of-stock listings are skipped. A further price
drop on the same listing alerts again. Set `walmart: false` under `discount_watch` to turn it off.

### Category watch (e.g. any 55" height-adjustable table at 50% off)

`category_watch` in `products.yaml` alerts you about **any** product in a category, not
only one model. The default entry watches Slickdeals for 55" height-adjustable / standing
desks and tables that are **50% off or more**. A post counts when its title:

- shows the size: `55"`, `55 in`, `55-inch`, `55x28`, `24 x 55`, or about 140 cm;
- names a desk or table **and** says height adjustable, standing, sit-stand, electric, or
  motorized;
- shows the discount: "$119 (Reg. $299)", "55% off", or "$99, Save $150";
- isn't a converter, riser, mat, TV, chair, refurbished, or used item.

Each post alerts you only once. To watch another category, add another `- name:` entry.

## How alerts behave

| Situation | What happens |
|---|---|
| Price drops to your target or lower | Urgent push with the price, store, and a button to open the deal |
| Same deal is still on | No repeats. You get one reminder every `realert_hours` (12 by default) |
| Price drops even lower | New alert right away |
| Price goes back up, then drops again | New alert |
| A store fails 12 checks in a row (about 24 hours) | One low-priority warning so you know it is blocked |

## Things to know

- **Bot protection.** Big retailers block automated traffic, and GitHub's servers get
  blocked more often than a home connection. In testing, Amazon, Walmart, and Costco
  read correctly. Best Buy refuses direct page requests, so use `BESTBUY_API_KEY`.
  Lowe's and Home Depot block often. If one store keeps failing, the log shows `blocked`.
  The other stores still work.
- **Timing.** GitHub runs scheduled jobs on a best-effort basis. It can skip
  many of them: on the old 15-minute schedule, real gaps were 5 to 26 hours.
- **60-day pause.** GitHub turns off scheduled workflows in a repo with no commits for 60
  days. It emails you first. Click **Enable workflow**, or make any small commit.
- **Wrong price read.** If a store shows the wrong price, add `min_valid_price`, or add
  a CSS `selector` for that store (see the comments in `products.yaml`).

## Run on your own computer instead (optional)

```powershell
pip install -r requirements.txt
$env:NTFY_TOPIC = "your-topic-name"
python bot.py --test-notify
python bot.py --loop 5
```

## Files

- `products.yaml`: your watch list and settings
- `bot.py`: runs the checks, decides when to alert, and keeps `state.json`
- `scrapers.py`: reads prices from store pages (store-specific rules, JSON-LD, meta tags)
- `product_links.yaml`: backend list of direct store links per product
- `link_finder.py`: finds store links automatically (Brave Search API)
- `store_search.py`: finds products by name on Walmart and Target
- `matching.py`: decides whether a listing title is really your product
- `slickdeals.py`: watches Slickdeals for new matching deal posts
- `notifier.py`: sends the ntfy push
- `.github/workflows/deals.yml`: the 2-hour GitHub Actions schedule
