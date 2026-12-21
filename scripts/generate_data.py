#!/usr/bin/env python3
"""Generate the Fish Market dataset for the Weapon of Choice: Data Engineering training.

Everything here is synthetic. Customer names, emails, phone numbers and addresses
are invented. Phone numbers use the Ofcom range reserved for drama and fiction
(07700 900000 to 07700 900999) and emails use the reserved example.com domain.

Usage:
    python3 scripts/generate_data.py                 # default dataset (seed 42)
    python3 scripts/generate_data.py --orders 50000  # bigger dataset
    python3 scripts/generate_data.py --clean         # no injected data quality issues
    python3 scripts/generate_data.py --seed 7        # a different, still reproducible, dataset
    python3 scripts/generate_data.py --chaos         # extra, unexpected problems to test your checks (module 9)

Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
from collections import Counter
from datetime import date, datetime, time, timedelta
from itertools import accumulate
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
REFERENCE = ROOT / "data" / "reference"
STREAM = ROOT / "data" / "stream"

START = date(2024, 1, 1)
END = date(2025, 12, 31)

# id, name, category, origin, unit, base price (GBP), base popularity, MSC certified
FISH = [
    ("F01", "Tuna", "Oily", "Indian Ocean", "whole fish", 100.00, 8, True),
    ("F02", "Marlin", "Oily", "Atlantic", "whole fish", 100.00, 2, False),
    ("F03", "Mackerel", "Oily", "North Sea", "whole fish", 8.00, 14, True),
    ("F04", "Sea Bass", "White", "Mediterranean", "whole fish", 18.00, 10, False),
    ("F05", "Carp", "Freshwater", "UK farmed", "whole fish", 35.00, 1, False),
    ("F06", "Trout", "Freshwater", "Scotland", "whole fish", 14.00, 9, True),
    ("F07", "Salmon", "Oily", "Scotland", "fillet pack", 12.00, 15, True),
    ("F08", "Cod", "White", "North Atlantic", "fillet pack", 10.00, 13, True),
    ("F09", "Sardines", "Oily", "Cornwall", "pack of 6", 4.50, 7, True),
    ("F10", "Haddock", "White", "North Sea", "fillet pack", 9.50, 8, True),
]
FISH_BY_ID = {f[0]: f for f in FISH}

STORES = [
    ("S01", "Archway Shop", "Archway", "N19", date(2019, 5, 1)),
    ("S02", "City Stall", "Bank", "EC3", date(2021, 9, 15)),
    ("S03", "Riverside Shop", "Bermondsey", "SE1", date(2023, 3, 1)),
]

FIRST = [
    "Daryl",
    "Luna",
    "Bob",
    "Amira",
    "Tom",
    "Priya",
    "Jack",
    "Sofia",
    "Oliver",
    "Grace",
    "Mohammed",
    "Ella",
    "Harry",
    "Chloe",
    "Noah",
    "Isla",
    "Leo",
    "Maya",
    "George",
    "Zara",
    "Arthur",
    "Freya",
    "Kwame",
    "Hannah",
    "Theo",
    "Aisha",
    "Finn",
    "Ruby",
    "Omar",
    "Lily",
    "Sam",
    "Nadia",
    "Ethan",
    "Rosa",
    "Adam",
    "Mei",
    "Lucas",
    "Ivy",
    "Ben",
    "Fatima",
]
LAST = [
    "Mackenzie",
    "Tunney",
    "Smith",
    "Khan",
    "Jones",
    "Patel",
    "Brown",
    "Rossi",
    "Taylor",
    "Williams",
    "Ahmed",
    "Davies",
    "Evans",
    "Wilson",
    "Murphy",
    "Okafor",
    "Clarke",
    "Hughes",
    "Nguyen",
    "Walker",
    "Lewis",
    "Ali",
    "Green",
    "Novak",
    "Hall",
    "Wood",
    "Silva",
    "Kaur",
    "Moore",
    "Baker",
]
STREETS = [
    "Harbour Lane",
    "Mill Road",
    "Anchor Street",
    "Quay Walk",
    "Netmaker Row",
    "Kelp Avenue",
    "Tidewater Close",
    "Lighthouse Road",
    "Gull Terrace",
    "Coral Gardens",
    "Driftwood Way",
    "Mariner Street",
    "Saltpan Lane",
    "Ferry Road",
    "Oyster Court",
]
AREAS = [
    ("London", "N19"),
    ("London", "N7"),
    ("London", "N5"),
    ("London", "NW5"),
    ("London", "EC2"),
    ("London", "EC3"),
    ("London", "E1"),
    ("London", "SE1"),
    ("London", "SE16"),
    ("London", "E14"),
]

NOTES = [
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "Deliver before 10am",
    "Leave with neighbour",
    "Gutted and cleaned please",
    "Call on arrival",
    "Gift wrap",
]


def money(x: float) -> float:
    return round(x + 1e-9, 2)


# ---------------------------------------------------------------------------
# Price list: the official price history (served by the mock API).
# The spreadsheet only shows the price on each sale, so the history is hidden in it.
# ---------------------------------------------------------------------------
def build_price_list() -> list[dict]:
    rows = []
    for fid, name, *_rest in FISH:
        base = FISH_BY_ID[fid][5]
        if (
            fid == "F05"
        ):  # Carp goes on sale on 6 July 2024 (the Foundations Part 2 story)
            rows.append(
                dict(
                    fish_id=fid,
                    fish=name,
                    price_gbp=35.00,
                    valid_from="2024-01-01",
                    valid_to="2024-07-05",
                )
            )
            rows.append(
                dict(
                    fish_id=fid,
                    fish=name,
                    price_gbp=15.00,
                    valid_from="2024-07-06",
                    valid_to=None,
                )
            )
        elif fid in (
            "F01",
            "F02",
        ):  # Tuna and marlin share one 100 GBP price tag throughout
            rows.append(
                dict(
                    fish_id=fid,
                    fish=name,
                    price_gbp=base,
                    valid_from="2024-01-01",
                    valid_to=None,
                )
            )
        elif fid == "F07":  # Salmon: two increases
            rows.append(
                dict(
                    fish_id=fid,
                    fish=name,
                    price_gbp=base,
                    valid_from="2024-01-01",
                    valid_to="2024-12-31",
                )
            )
            rows.append(
                dict(
                    fish_id=fid,
                    fish=name,
                    price_gbp=money(base * 1.05),
                    valid_from="2025-01-01",
                    valid_to="2025-05-31",
                )
            )
            rows.append(
                dict(
                    fish_id=fid,
                    fish=name,
                    price_gbp=13.50,
                    valid_from="2025-06-01",
                    valid_to=None,
                )
            )
        else:  # Everything else: 5% increase on 1 January 2025
            rows.append(
                dict(
                    fish_id=fid,
                    fish=name,
                    price_gbp=base,
                    valid_from="2024-01-01",
                    valid_to="2024-12-31",
                )
            )
            rows.append(
                dict(
                    fish_id=fid,
                    fish=name,
                    price_gbp=money(base * 1.05),
                    valid_from="2025-01-01",
                    valid_to=None,
                )
            )
    return rows


def price_on(price_list: list[dict], fid: str, d: date) -> float:
    for p in price_list:
        if p["fish_id"] != fid:
            continue
        start = date.fromisoformat(p["valid_from"])
        end = date.fromisoformat(p["valid_to"]) if p["valid_to"] else date.max
        if start <= d <= end:
            return p["price_gbp"]
    raise ValueError(f"No price for {fid} on {d}")


def stale_price(
    price_list: list[dict], fid: str, d: date, window_days: int = 14
) -> float | None:
    """The price that ended shortly before d, if any: the till was not updated straight away."""
    for p in price_list:
        if p["fish_id"] == fid and p["valid_to"]:
            end = date.fromisoformat(p["valid_to"])
            if end < d <= end + timedelta(days=window_days):
                return p["price_gbp"]
    return None


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------
def make_address(rng: random.Random) -> tuple[str, str]:
    town, district = rng.choice(AREAS)
    postcode = f"{district} {rng.randint(1, 9)}{rng.choice('ABDEFGHJLNPQRSTUWXYZ')}{rng.choice('ABDEFGHJLNPQRSTUWXYZ')}"
    return f"{rng.randint(1, 180)} {rng.choice(STREETS)}, {town}", postcode


def build_customers(rng: random.Random, n: int) -> list[dict]:
    customers, used = [], set()
    fish_ids = [f[0] for f in FISH]
    specials = [
        ("Daryl", "Mackenzie", "F03"),
        ("Luna", "Tunney", "F01"),
        ("Bob", "Smith", "F04"),
    ]
    for i in range(n):
        if i < len(specials):
            first, last, fav = specials[i]
        else:
            while True:
                first, last = rng.choice(FIRST), rng.choice(LAST)
                if (
                    first,
                    last,
                ) not in used or rng.random() < 0.15:  # a few genuine namesakes
                    break
            fav = rng.choice(fish_ids)
        used.add((first, last))
        address, postcode = make_address(rng)
        cust = dict(
            first=first,
            last=last,
            name=f"{first} {last}",
            email=f"{first.lower()}.{last.lower()}{i:03d}@example.com",
            phone=f"07700 900{i:03d}",
            address=address,
            postcode=postcode,
            favourite=fav,
            weight=6.0 if i < len(specials) else min(12.0, rng.paretovariate(1.6)),
            move_date=None,
            new_address=None,
            new_postcode=None,
        )
        # Luna moves house (the Foundations story), plus about 8% of other customers
        if first == "Luna" or rng.random() < 0.08:
            cust["move_date"] = START + timedelta(days=rng.randint(120, 650))
            cust["new_address"], cust["new_postcode"] = make_address(rng)
        customers.append(cust)
    # Daryl moves address suspiciously often
    daryl = customers[0]
    daryl["moves"] = [
        (START + timedelta(days=d), *make_address(rng))
        for d in (150, 240, 330, 420, 520, 640)
    ]
    return customers


def customer_address(c: dict, d: date) -> tuple[str, str]:
    if c.get("moves"):
        addr, pc = c["address"], c["postcode"]
        for move_day, a, p in c["moves"]:
            if d >= move_day:
                addr, pc = a, p
        return addr, pc
    if c["move_date"] and d >= c["move_date"]:
        return c["new_address"], c["new_postcode"]
    return c["address"], c["postcode"]


# ---------------------------------------------------------------------------
# Orders: the one big spreadsheet
# ---------------------------------------------------------------------------
def daily_order_count(rng: random.Random, d: date, per_day: float) -> int:
    growth = 1.0 + 0.35 * ((d - START).days / (END - START).days)  # the business grows
    weekday = [0.8, 0.85, 0.9, 1.0, 1.35, 1.5, 0.6][
        d.weekday()
    ]  # busy Friday and Saturday
    season = 1.0
    if d.month == 12 and d.day >= 10:
        season = 1.8  # Christmas
    elif d.month in (3, 4) and 20 <= d.timetuple().tm_yday <= 110:
        season = 1.15  # Lent and Easter
    lam = per_day * growth * weekday * season
    return max(0, int(round(rng.gauss(lam, lam**0.5))))


def popularity(fid: str, d: date) -> float:
    base = FISH_BY_ID[fid][6]
    if fid == "F05" and d >= date(2024, 7, 6):
        return 6.0  # nobody buys carp, until it goes on sale
    if fid == "F03" and d.month in (6, 7, 8):
        return base * 1.3  # mackerel season
    return base


def build_orders(
    rng: random.Random, customers: list[dict], price_list: list[dict], n_orders: int
) -> list[dict]:
    days = (END - START).days + 1
    per_day = (
        n_orders / days / 1.17
    )  # compensates for the growth and season multipliers
    cum_weights = list(accumulate(c["weight"] for c in customers))
    rows, order_no = [], 0
    for offset in range(days):
        d = START + timedelta(days=offset)
        for _ in range(daily_order_count(rng, d, per_day)):
            order_no += 1
            c = rng.choices(customers, cum_weights=cum_weights)[0]
            channel = rng.choices(["Walk-in", "Online", "Phone"], weights=[55, 35, 10])[
                0
            ]
            store = rng.choices(STORES, weights=[45, 30, 25])[0]
            if store[4] > d:
                store = STORES[0]
            payment = {
                "Walk-in": rng.choice(["Card", "Card", "Card", "Cash"]),
                "Online": "Card",
                "Phone": rng.choice(["Invoice", "Card"]),
            }[channel]
            when = datetime.combine(d, time(rng.randint(8, 18), rng.randint(0, 59)))
            n_lines = rng.choices([1, 2, 3, 4], weights=[50, 30, 14, 6])[0]
            fish_pool = [f[0] for f in FISH]
            pops = [
                popularity(f, d) * (4 if f == c["favourite"] else 1) for f in fish_pool
            ]
            chosen = []
            while len(chosen) < n_lines:
                f = rng.choices(fish_pool, weights=pops)[0]
                if f not in chosen:
                    chosen.append(f)
            address, postcode = customer_address(c, d)
            for fid in chosen:
                price = price_on(price_list, fid, d)
                if (
                    channel == "Phone"
                ):  # bulk orders, but nobody orders twenty whole tuna
                    qty = rng.randint(1, 3) if price >= 50 else rng.randint(5, 20)
                else:
                    qty = rng.choices([1, 2, 3], weights=[65, 25, 10])[0]
                discount = 0.10 if channel == "Phone" and qty >= 10 else 0.0
                rows.append(
                    {
                        "Order ID": f"FM-{order_no:06d}",
                        "Order Date": when.strftime("%Y-%m-%d %H:%M"),
                        "Customer Name": c["name"],
                        "Email": c["email"],
                        "Phone": c["phone"],
                        "Delivery Address": "" if channel == "Walk-in" else address,
                        "Postcode": "" if channel == "Walk-in" else postcode,
                        "Fish": FISH_BY_ID[fid][1],
                        "Quantity": qty,
                        "Unit Price": f"{price:.2f}",
                        "Discount": f"{int(discount * 100)}%" if discount else "",
                        "Line Total": f"{money(qty * price * (1 - discount)):.2f}",
                        "Sales Channel": channel,
                        "Store": store[1],
                        "Payment Method": payment,
                        "Notes": "" if channel == "Walk-in" else rng.choice(NOTES),
                    }
                )
    return rows


def show_every_daryl_address(rows: list[dict], customers: list[dict]) -> list[dict]:
    """Make sure each of Daryl's addresses appears on at least one delivered order.

    Daryl mostly shops in person, so by chance some address periods had no
    delivery. For each period without one, the first walk-in order in that period
    becomes an online order. No random numbers are drawn, so other rows are unchanged.
    """
    daryl = customers[0]
    starts = [START] + [m[0] for m in daryl["moves"]]
    ends = starts[1:] + [END + timedelta(days=1)]
    mine = [r for r in rows if r["Email"] == daryl["email"]]
    for lo, hi in zip(starts, ends):
        in_period = [
            r for r in mine if lo <= date.fromisoformat(r["Order Date"][:10]) < hi
        ]
        if any(r["Sales Channel"] != "Walk-in" for r in in_period):
            continue
        if not in_period:
            continue
        order_id = in_period[0]["Order ID"]
        address, postcode = customer_address(daryl, lo)
        for r in in_period:
            if r["Order ID"] == order_id:
                r.update(
                    {
                        "Sales Channel": "Online",
                        "Delivery Address": address,
                        "Postcode": postcode,
                        "Payment Method": "Card",
                        "Notes": "Leave with neighbour",
                    }
                )
    return rows


# ---------------------------------------------------------------------------
# Injected data quality issues (switch off with --clean)
# ---------------------------------------------------------------------------
TYPOS = {
    "Mackerel": "Makerel",
    "Sea Bass": "Seabass",
    "Sardines": "Sardine",
    "Haddock": "Hadock",
    "Salmon": "Samon",
    "Trout": "Trout ",
    "Tuna": "Tuna fish",
}
CHANNEL_VARIANTS = {
    "Walk-in": ["walk in", "Store", "WALK-IN"],
    "Online": ["Website", "web", "online"],
    "Phone": ["Telephone", "phone order"],
}


def inject_issues(
    rng: random.Random, rows: list[dict], price_list: list[dict]
) -> tuple[list[dict], Counter]:
    issues = Counter()
    fish_id_by_name = {f[1]: f[0] for f in FISH}
    for r in rows:
        dt = datetime.strptime(r["Order Date"], "%Y-%m-%d %H:%M")
        old = stale_price(price_list, fish_id_by_name[r["Fish"]], dt.date())
        if old is not None and rng.random() < 0.3:
            discount = 0.10 if r["Discount"] == "10%" else 0.0
            r["Unit Price"] = f"{old:.2f}"
            r["Line Total"] = f"{money(int(r['Quantity']) * old * (1 - discount)):.2f}"
            issues["old price charged after a price change"] += 1
        roll = rng.random()
        if roll < 0.22:
            r["Order Date"] = dt.strftime("%d/%m/%Y")
            issues["date as DD/MM/YYYY"] += 1
        elif roll < 0.27:
            r["Order Date"] = f"{dt.day} {dt.strftime('%b %Y')}"
            issues["date as D Mon YYYY"] += 1
        if rng.random() < 0.06:
            name = r["Fish"]
            r["Fish"] = rng.choice(
                [name.lower(), name.upper(), f" {name}", TYPOS.get(name, name.lower())]
            )
            issues["fish name variant (case, spaces, typo)"] += 1
        if rng.random() < 0.15:
            r["Unit Price"] = f"£{r['Unit Price']}"
            issues["unit price stored as text with £"] += 1
        if rng.random() < 0.08:
            r["Sales Channel"] = rng.choice(CHANNEL_VARIANTS[r["Sales Channel"]])
            issues["sales channel label variant"] += 1
        if rng.random() < 0.03:
            r["Email"] = ""
            issues["missing email"] += 1
        if rng.random() < 0.02:
            r["Phone"] = ""
            issues["missing phone"] += 1
        elif rng.random() < 0.05:
            r["Phone"] = r["Phone"].replace(" ", "")
            issues["phone without space"] += 1
        if rng.random() < 0.02:
            r["Customer Name"] = rng.choice(
                [
                    r["Customer Name"].lower(),
                    f"  {r['Customer Name']}",
                    r["Customer Name"].upper(),
                ]
            )
            issues["customer name case or whitespace"] += 1
        if r["Postcode"] and rng.random() < 0.10:
            r["Postcode"] = rng.choice(
                [r["Postcode"].lower(), r["Postcode"].replace(" ", "")]
            )
            issues["postcode formatting"] += 1
        if rng.random() < 0.004:
            q = -abs(int(r["Quantity"]))
            r["Quantity"] = q
            price = float(r["Unit Price"].lstrip("£"))
            discount = 0.10 if r["Discount"] == "10%" else 0.0
            r["Line Total"] = f"{money(q * price * (1 - discount)):.2f}"
            r["Notes"] = "Refund"
            issues["refund line (negative quantity)"] += 1
        elif rng.random() < 0.004:
            r["Line Total"] = f"{float(r['Line Total']) * 10:.2f}"
            issues["line total typed wrong (x10)"] += 1
    # Year typos on three rows
    for r in rng.sample(rows, 3):
        r["Order Date"] = (
            r["Order Date"].replace("2024", "2204").replace("2025", "2052")
        )
        issues["impossible year (typo)"] += 1
    # Exact duplicate rows (someone pasted twice)
    dupes = rng.sample(range(len(rows)), int(len(rows) * 0.006))
    for i in sorted(dupes, reverse=True):
        rows.insert(i + 1, dict(rows[i]))
    issues["exact duplicate row"] = len(dupes)
    return rows, issues


# ---------------------------------------------------------------------------
# Chaos mode (--chaos): problems the checks have not seen before, for module 9
# ---------------------------------------------------------------------------
CHAOS_FISH = {
    "Mackerel": "Mackrel",
    "Salmon": "Sammon",
    "Sea Bass": "Sea-bass",
    "Cod": "Codd",
    "Trout": "Troutt",
}


def inject_chaos(rng: random.Random, rows: list[dict]) -> tuple[list[dict], Counter]:
    issues = Counter()
    for r in rows:
        if rng.random() < 0.01:
            canonical = next(
                (f[1] for f in FISH if f[1].lower() == r["Fish"].strip().lower()),
                "Mackerel",
            )
            r["Fish"] = CHAOS_FISH.get(canonical, "Mackrel")
            issues["chaos: new fish spelling"] += 1
        if rng.random() < 0.01:
            r["Sales Channel"] = "App"
            issues["chaos: new sales channel 'App'"] += 1
        if rng.random() < 0.002:
            r["Quantity"] = {1: "one", 2: "two", 3: "three"}.get(
                abs(int(r["Quantity"])), "several"
            )
            issues["chaos: quantity written in words"] += 1
    for r in rng.sample(rows, 5):
        d = r["Order Date"]
        r["Order Date"] = "2026" + d[4:] if d[:4].isdigit() else d[:-4] + "2026"
        issues["chaos: order date in the future"] += 1
    # someone "tidied up" the header
    rows = [
        {("Post Code" if k == "Postcode" else k): v for k, v in r.items()} for r in rows
    ]
    issues["chaos: column 'Postcode' renamed to 'Post Code'"] = 1
    return rows, issues


# ---------------------------------------------------------------------------
# Reviews (semi-structured JSON lines)
# ---------------------------------------------------------------------------
POSITIVE = [
    "Absolutely fresh, will buy again.",
    "Best {fish} I have had in years.",
    "Grilled the {fish} with lemon, family loved it.",
    "Great value and super fresh {fish}.",
    "Friendly staff and the {fish} was perfect.",
    "Delivered on time, {fish} was spotless.",
]
NEUTRAL = [
    "The {fish} was fine, nothing special.",
    "Decent {fish}, a bit pricey.",
    "OK {fish}. Delivery was late but the fish was fresh.",
    "Average {fish} this week.",
]
NEGATIVE = [
    "The {fish} did not smell fresh.",
    "Too expensive for {fish} of this size.",
    "Order arrived late and the {fish} was warm.",
    "Disappointed with the {fish}, very bony.",
]
TITLES = {
    5: ["Superb", "Loved it", "Top quality"],
    4: ["Very good", "Happy customer"],
    3: ["It was OK", "Fine"],
    2: ["Not great", "Meh"],
    1: ["Never again", "Poor"],
}
PHOTO_TAGS = [
    "grilled",
    "raw",
    "on ice",
    "fillet",
    "whole",
    "plated",
    "barbecue",
    "sushi",
    "lemon",
    "family dinner",
]


def build_reviews(rng: random.Random, customers: list[dict], n: int) -> list[dict]:
    out = []
    for i in range(1, n + 1):
        c = rng.choices(customers, weights=[c["weight"] for c in customers])[0]
        fid = rng.choice(
            [c["favourite"], c["favourite"], rng.choice([f[0] for f in FISH])]
        )
        fish = FISH_BY_ID[fid][1]
        d = START + timedelta(days=rng.randint(0, (END - START).days))
        base = {
            "F03": 4.4,
            "F01": 4.2,
            "F05": 2.6 if d < date(2024, 7, 6) else 3.9,
        }.get(fid, 3.8)
        rating = max(1, min(5, round(rng.gauss(base, 0.9))))
        text = rng.choice(
            POSITIVE if rating >= 4 else NEUTRAL if rating == 3 else NEGATIVE
        ).format(fish=fish.lower())
        if rng.random() < 0.03:
            text = text.upper()
        has_photo = rng.random() < 0.3
        out.append(
            {
                "review_id": f"R{i:05d}",
                "posted_at": datetime.combine(
                    d, time(rng.randint(7, 23), rng.randint(0, 59))
                ).isoformat(),
                "customer_name": c["name"],
                "customer_ref": hashlib.sha256(c["email"].encode()).hexdigest(),
                "fish": fish if rng.random() > 0.08 else None,
                "rating": rating,
                "title": rng.choice(TITLES[rating]),
                "text": text,
                "likes": int(rng.paretovariate(1.3))
                - 1
                + (10 if has_photo and rating >= 4 else 0),
                "photo": {
                    "file": f"photos/{i:05d}.jpg",
                    "tags": rng.sample(PHOTO_TAGS, 2) + [fish.lower()],
                    "width": 1600,
                    "height": 1200,
                }
                if has_photo
                else None,
            }
        )
    out.sort(key=lambda r: r["posted_at"])
    return out


# ---------------------------------------------------------------------------
# Streaming sample: one busy Saturday of live order events
# ---------------------------------------------------------------------------
def build_stream(rng: random.Random, price_list: list[dict], n: int) -> list[dict]:
    day = date(2025, 12, 20)
    events = []
    orders: dict[str, tuple[str, str]] = {}
    for i in range(1, n + 1):
        t = datetime.combine(day, time(8, 0)) + timedelta(
            seconds=rng.randint(0, 10 * 3600)
        )
        fid = rng.choices(
            [f[0] for f in FISH], weights=[popularity(f[0], day) for f in FISH]
        )[0]
        order_id = f"FM-L{rng.randint(1, n // 2):05d}"
        if (
            order_id not in orders
        ):  # every line of an order shares its store and channel
            orders[order_id] = (
                rng.choices(["walk_in", "online", "phone"], weights=[55, 35, 10])[0],
                rng.choice([s[0] for s in STORES]),
            )
        events.append(
            {
                "event_id": f"E{i:06d}",
                "event_time": t.isoformat(),
                "event_type": "order_line_created",
                "order_id": order_id,
                "channel": orders[order_id][0],
                "store_id": orders[order_id][1],
                "fish_id": fid,
                "quantity": rng.choices([1, 2, 3], weights=[65, 25, 10])[0],
                "unit_price_gbp": price_on(price_list, fid, day),
            }
        )
    events.sort(key=lambda e: e["event_time"])
    return events


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument(
        "--orders",
        type=int,
        default=9000,
        help="approximate number of orders over 2024 and 2025",
    )
    ap.add_argument("--customers", type=int, default=900)
    ap.add_argument("--reviews", type=int, default=1800)
    ap.add_argument("--events", type=int, default=3000)
    ap.add_argument(
        "--clean", action="store_true", help="skip the injected data quality issues"
    )
    ap.add_argument(
        "--chaos",
        action="store_true",
        help="add unexpected problems to test your checks (module 9)",
    )
    args = ap.parse_args()

    if args.customers > 1000:
        ap.error("--customers is capped at 1000 (the reserved phone number range)")

    rng = random.Random(args.seed)
    for folder in (RAW, REFERENCE, STREAM):
        folder.mkdir(parents=True, exist_ok=True)

    price_list = build_price_list()
    customers = build_customers(rng, args.customers)
    rows = build_orders(rng, customers, price_list, args.orders)
    rows = show_every_daryl_address(rows, customers)
    issues = Counter()
    if not args.clean:
        rows, issues = inject_issues(rng, rows, price_list)
    if args.chaos:
        rows, chaos = inject_chaos(rng, rows)
        issues.update(chaos)

    with open(RAW / "fish_market_sales.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    with open(RAW / "customer_reviews.jsonl", "w", encoding="utf-8") as fh:
        for r in build_reviews(rng, customers, args.reviews):
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    with open(STREAM / "order_events.jsonl", "w", encoding="utf-8") as fh:
        for e in build_stream(rng, price_list, args.events):
            fh.write(json.dumps(e) + "\n")

    catalogue = [
        dict(
            fish_id=f[0],
            name=f[1],
            category=f[2],
            origin=f[3],
            unit=f[4],
            msc_certified=f[7],
        )
        for f in FISH
    ]
    (REFERENCE / "fish_catalogue.json").write_text(
        json.dumps(catalogue, indent=2) + "\n", encoding="utf-8"
    )
    (REFERENCE / "price_list.json").write_text(
        json.dumps(price_list, indent=2) + "\n", encoding="utf-8"
    )
    with open(REFERENCE / "stores.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["store_id", "store_name", "area", "postcode_district", "opened_on"])
        for s in STORES:
            w.writerow([s[0], s[1], s[2], s[3], s[4].isoformat()])

    orders = len({r["Order ID"] for r in rows})
    print(f"fish_market_sales.csv: {len(rows):,} rows, {orders:,} orders")
    print(f"customer_reviews.jsonl: {args.reviews:,} reviews")
    print(f"order_events.jsonl: {args.events:,} events")
    if issues:
        print("Injected data quality issues:")
        for k, v in sorted(issues.items()):
            print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
