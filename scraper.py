"""Automated Web Scraper for Property Listings.

Task 1 (Month 1): Core Scripting, Automation & Data Handling
Tech Stack: Python, BeautifulSoup4, Requests, csv (+ Flask for the web UI)

Examples:
    # Run with the included practice HTML file:
    python scraper.py

    # Run against a live public web page:
    python scraper.py --url https://example.com/listings --output properties.csv
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import time
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

# ---------------------------------------------------------------------------
# CONFIGURATION
# Update these CSS selectors to match the HTML of the website you scrape.
# Tip: In your browser, right-click a listing card -> Inspect to find classes.
# ---------------------------------------------------------------------------
DEFAULT_SELECTORS = {
    "card": ".property-card",
    "title": ".title",
    "price": ".price",
    "location": ".location",
    "link": "a",
}

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

CSV_FIELDNAMES = ["Title", "Price_Display", "Price_Numeric", "Location", "Link"]

# Regex used by auto-detection to spot prices on unfamiliar websites
PRICE_PATTERN = re.compile(
    r"(?:₹|rs\.?|inr|\$|€|£)\s*[\d,]+(?:\.\d+)?(?:\s*(?:cr|crore|crores|lakh|lakhs|lac|lacs|k|m|million|billion))?"
    r"|\b\d+(?:\.\d+)?\s*(?:cr|crore|crores|lakh|lakhs|lac|lacs)\b",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# 1. FETCH HTML
# ---------------------------------------------------------------------------
def fetch_html(source: str, timeout: int = 12) -> tuple[str, str]:
    """Return (html_text, base_url) from an HTTP(S) URL or a local file path."""
    if source.startswith(("http://", "https://")):
        response = requests.get(source, headers=DEFAULT_HEADERS, timeout=timeout)
        response.raise_for_status()
        # requests defaults to ISO-8859-1 for text/* without a charset header,
        # which turns UTF-8 "₹" into "â‚¹". Decode as UTF-8 when valid.
        if not response.encoding or response.encoding.lower() in ("iso-8859-1", "latin-1"):
            try:
                html_text = response.content.decode("utf-8")
            except UnicodeDecodeError:
                response.encoding = response.apparent_encoding or "utf-8"
                html_text = response.text
        else:
            html_text = response.text
        return html_text, response.url or source

    file_path = Path(source)
    if not file_path.exists():
        raise FileNotFoundError(f"Could not find input file: {file_path}")
    return file_path.read_text(encoding="utf-8"), ""


# ---------------------------------------------------------------------------
# 2. CLEAN EXTRACTED DATA
# ---------------------------------------------------------------------------
def clean_text(text: str) -> str:
    """Trim outer spaces and collapse tabs/newlines into single spaces."""
    return " ".join(str(text).split())


def clean_price(raw_price: str) -> int | str:
    """Convert a messy price string into a whole number when possible.

    Examples:
        "₹ 45,00,000"      -> 4500000
        "₹ 1.25 Cr"        -> 12500000
        "₹ 22.5 Lakh"      -> 2250000
        "$325,000"         -> 325000
        "Price on Request" -> ""
    """
    normalized = str(raw_price).lower().replace(",", "").strip()
    match = re.search(r"(\d+(?:\.\d+)?)", normalized)
    if not match:
        return ""

    value = float(match.group(1))
    if re.search(r"\b(cr|crore|crores)\b", normalized):
        value *= 10_000_000
    elif re.search(r"\b(lakh|lakhs|lac|lacs)\b", normalized):
        value *= 100_000
    elif re.search(r"\b(m|million)\b", normalized):
        value *= 1_000_000
    elif re.search(r"\bk\b", normalized):
        value *= 1_000

    return round(value)


def _format_row(
    title: str,
    price_display: str,
    location: str,
    href: str = "",
    base_url: str = "",
) -> dict:
    clean_title = clean_text(title)
    clean_display = clean_text(price_display)
    clean_loc = clean_text(location)
    href = clean_text(href)
    full_link = urljoin(base_url, href) if (base_url and href) else href
    return {
        "Title": clean_title,
        "Price_Display": clean_display,
        "Price_Numeric": clean_price(clean_display),
        "Location": clean_loc,
        "Link": full_link,
    }


def _deduplicate(rows: list[dict]) -> tuple[list[dict], int]:
    unique: list[dict] = []
    seen: set[tuple[str, int | str, str]] = set()
    duplicates = 0

    for item in rows:
        key = (
            item["Title"].lower(),
            item["Price_Numeric"],
            item["Location"].lower(),
        )
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)
        unique.append(item)

    return unique, duplicates


# ---------------------------------------------------------------------------
# 3. PARSE HTML (CUSTOM SELECTORS + SMART AUTO-DETECTION)
# ---------------------------------------------------------------------------
def parse_listings(
    html: str,
    selectors: dict[str, str] = DEFAULT_SELECTORS,
    base_url: str = "",
) -> tuple[list[dict], int, int]:
    """Extract, clean, and deduplicate property listings using CSS selectors.

    Returns:
        (cleaned_listings, skipped_incomplete_count, duplicate_count)
    """
    soup = BeautifulSoup(html, "html.parser")
    card_sel = (selectors.get("card") or DEFAULT_SELECTORS["card"]).strip()
    title_sel = (selectors.get("title") or DEFAULT_SELECTORS["title"]).strip()
    price_sel = (selectors.get("price") or DEFAULT_SELECTORS["price"]).strip()
    location_sel = (selectors.get("location") or DEFAULT_SELECTORS["location"]).strip()
    link_sel = (selectors.get("link") or DEFAULT_SELECTORS["link"]).strip()

    cards = soup.select(card_sel)
    extracted: list[dict] = []
    skipped_incomplete = 0

    for card in cards:
        title_el = card.select_one(title_sel)
        price_el = card.select_one(price_sel)
        location_el = card.select_one(location_sel)

        if not (title_el and price_el and location_el):
            skipped_incomplete += 1
            continue

        title = clean_text(title_el.get_text(" "))
        price_display = clean_text(price_el.get_text(" "))
        location = clean_text(location_el.get_text(" "))

        if not (title and price_display and location):
            skipped_incomplete += 1
            continue

        link_el = card.select_one(link_sel) if link_sel else None
        href = link_el.get("href", "").strip() if (link_el and link_el.has_attr("href")) else ""
        extracted.append(_format_row(title, price_display, location, href, base_url))

    listings, duplicates = _deduplicate(extracted)
    return listings, skipped_incomplete, duplicates


def _extract_json_ld_listings(soup: BeautifulSoup, base_url: str) -> list[dict]:
    """Extract property or product listings embedded as schema.org JSON-LD."""
    results: list[dict] = []

    def walk(node: object) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
            return
        if not isinstance(node, dict):
            return

        if "@graph" in node:
            walk(node["@graph"])
        if "itemListElement" in node:
            walk(node["itemListElement"])
        if "item" in node and isinstance(node["item"], dict):
            walk(node["item"])

        raw_type = node.get("@type", "")
        types = raw_type if isinstance(raw_type, list) else [raw_type]
        type_text = " ".join(str(t).lower() for t in types)

        interesting_types = (
            "realestatelisting",
            "apartment",
            "house",
            "residence",
            "singlefamilyresidence",
            "accommodation",
            "place",
            "product",
            "offer",
        )
        if not any(t in type_text for t in interesting_types):
            return

        name = node.get("name") or node.get("headline") or ""
        offers = node.get("offers")
        offer = offers[0] if isinstance(offers, list) and offers else (offers if isinstance(offers, dict) else node)

        price = ""
        currency = ""
        if isinstance(offer, dict):
            price = offer.get("price") or offer.get("lowPrice") or ""
            currency = offer.get("priceCurrency") or ""
        if not price:
            price = node.get("price") or ""

        address = node.get("address") or (offer.get("address") if isinstance(offer, dict) else None)
        location = ""
        if isinstance(address, str):
            location = address
        elif isinstance(address, dict):
            parts = [
                address.get("streetAddress", ""),
                address.get("addressLocality", ""),
                address.get("addressRegion", ""),
                address.get("addressCountry", ""),
            ]
            location = ", ".join(clean_text(p) for p in parts if p)

        url = node.get("url") or (offer.get("url") if isinstance(offer, dict) else "") or ""

        if name and price:
            price_display = f"{currency} {price}".strip() if currency else str(price)
            results.append(
                _format_row(
                    str(name),
                    price_display,
                    location or "Not specified",
                    str(url),
                    base_url,
                )
            )

    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or script.get_text()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        walk(data)

    return results


def _extract_heuristic_cards(soup: BeautifulSoup, base_url: str) -> tuple[list[dict], int]:
    """Heuristic fallback for arbitrary static listing pages."""
    bad_location_words = (
        "loan",
        "emi",
        "sqft",
        "sq.ft",
        "sq ft",
        "sq.yd",
        "ready to move",
        "under construction",
        "zero brokerage",
        "owner",
        "verified",
        "deposit",
        "furnish",
        "facing",
    )

    candidate_groups = [
        soup.select("article"),
        soup.select("[class*='property'], [class*='listing'], [class*='product_pod']"),
        soup.select("[class*='card'], [class*='result'], [class*='estate'], [class*='home-item']"),
    ]

    best_cards = []
    for group in candidate_groups:
        filtered = []
        for el in group:
            text = clean_text(el.get_text(" "))
            if not (12 <= len(text) <= 900 and PRICE_PATTERN.search(text)):
                continue
            if len(PRICE_PATTERN.findall(text)) > 3:
                continue
            # Require at least one heading or link with non-price text
            title_candidate = (
                el.select_one("h1, h2, h3, h4, [class*='title'], [class*='name'], [class*='heading']")
                or el.select_one("a[title]")
                or el.select_one("a[href]")
            )
            if not title_candidate:
                continue
            cand_text = clean_text(title_candidate.get("title") or title_candidate.get_text(" "))
            if not cand_text or PRICE_PATTERN.fullmatch(cand_text):
                continue
            filtered.append(el)

        # Deduplicate nested elements: drop descendants whose ancestor is already kept
        filtered_ids = {id(el) for el in filtered}
        deduped_dom = [
            el for el in filtered
            if not any(id(parent) in filtered_ids for parent in el.parents)
        ]

        if len(deduped_dom) > len(best_cards):
            best_cards = deduped_dom

    extracted: list[dict] = []
    skipped = 0

    for card in best_cards[:100]:
        full_text = clean_text(card.get_text(" "))
        price_match = PRICE_PATTERN.search(full_text)
        if not price_match:
            skipped += 1
            continue
        price_display = clean_text(price_match.group(0))

        # Title: heading, title-like class, or first meaningful link
        title_el = (
            card.select_one("h1, h2, h3, h4, [class*='title'], [class*='name'], [class*='heading']")
            or card.select_one("a[title]")
            or card.select_one("a[href]")
        )
        title = ""
        if title_el:
            title = clean_text(title_el.get("title") or title_el.get_text(" "))
        if not title or PRICE_PATTERN.fullmatch(title) or not re.search(r"[a-zA-Z]{3,}", title):
            skipped += 1
            continue

        # Location: inspect matching elements, skipping badges like "Not under loan"
        location = "Not specified"
        for loc_el in card.select(
            "[class*='loc'], [class*='addr'], [class*='city'], [class*='locality'], [class*='place']"
        ):
            candidate_loc = clean_text(loc_el.get_text(" "))
            loc_lower = candidate_loc.lower()
            if (
                candidate_loc
                and len(candidate_loc) <= 120
                and loc_lower not in (title.lower(), price_display.lower())
                and not any(bad in loc_lower for bad in bad_location_words)
            ):
                location = candidate_loc
                break

        # Fallback: infer location from common titles like "Plot For Sale In Ramapuram Chennai"
        if location == "Not specified":
            in_match = re.search(r"\b(?:for\s+(?:sale|rent)\s+in|in)\s+([A-Za-z0-9 ,.-]{3,60})$", title, re.IGNORECASE)
            if in_match:
                location = clean_text(in_match.group(1)).strip(" ,.-")

        link_el = card.select_one("a[href]")
        href = link_el.get("href", "").strip() if link_el else ""
        extracted.append(_format_row(title, price_display, location, href, base_url))

    return extracted, skipped


def auto_detect_listings(
    html: str,
    base_url: str = "",
) -> tuple[list[dict], int, int, str]:
    """Automatically detect property listings from any static HTML page.

    Returns:
        (cleaned_listings, skipped_incomplete, duplicates, detection_strategy)
    """
    # 1. Try the standard sample/default CSS selectors first
    listings, skipped, duplicates = parse_listings(html, DEFAULT_SELECTORS, base_url)
    if listings:
        return listings, skipped, duplicates, "CSS Selectors (.property-card)"

    soup = BeautifulSoup(html, "html.parser")

    # 2. Try schema.org JSON-LD structured data (common on real estate sites)
    json_ld_rows = _extract_json_ld_listings(soup, base_url)
    if json_ld_rows:
        unique, dupes = _deduplicate(json_ld_rows)
        return unique, 0, dupes, "JSON-LD Structured Data"

    # 3. Try heuristic card detection based on common tags, classes, and price regex
    heuristic_rows, h_skipped = _extract_heuristic_cards(soup, base_url)
    if heuristic_rows:
        unique, dupes = _deduplicate(heuristic_rows)
        return unique, h_skipped, dupes, "Smart HTML Auto-Detect"

    return [], skipped, 0, "None matched"


# ---------------------------------------------------------------------------
# 4. EXPORT TO CSV
# ---------------------------------------------------------------------------
def build_csv_string(rows: list[dict], include_bom: bool = False) -> str:
    """Serialize cleaned listings into a neatly formatted CSV string."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDNAMES, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    content = buffer.getvalue()
    return ("\ufeff" + content) if include_bom else content


def save_to_csv(rows: list[dict], output_path: str) -> Path:
    """Save cleaned listings to a UTF-8 CSV file (Excel-friendly)."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig adds a BOM so Excel renders currency symbols like ₹ cleanly
    path.write_text(build_csv_string(rows, include_bom=False), encoding="utf-8-sig", newline="")
    return path


def print_summary(rows: list[dict]) -> None:
    """Print a quick preview table in the terminal."""
    print("\nPreview of cleaned listings:")
    print("-" * 78)
    print(f"{'Title':<28} {'Price':<18} {'Location'}")
    print("-" * 78)
    for row in rows:
        title = row["Title"][:26]
        price = row["Price_Display"][:16]
        print(f"{title:<28} {price:<18} {row['Location']}")
    print("-" * 78)


# ---------------------------------------------------------------------------
# 5. COMMAND-LINE ENTRY POINT
# ---------------------------------------------------------------------------
def parse_args() -> argparse.Namespace:
    default_sample = Path(__file__).parent / "sample_listings.html"
    default_output = Path(__file__).parent / "properties.csv"

    parser = argparse.ArgumentParser(
        description="Scrape property titles, prices, and locations into a CSV file."
    )
    parser.add_argument(
        "--url",
        default=str(default_sample),
        help="Public web page URL or local HTML file path (defaults to sample_listings.html).",
    )
    parser.add_argument(
        "--output",
        default=str(default_output),
        help="Output CSV file path (defaults to properties.csv).",
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=1,
        help="Number of pages to fetch when --url contains '{page}' (e.g. ?page={page}).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=2.0,
        help="Seconds to pause between page requests (be polite to servers).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    all_listings: list[dict] = []
    seen_across_pages: set[tuple[str, int | str, str]] = set()
    total_skipped = 0
    total_duplicates = 0

    page_numbers = range(1, max(1, args.pages) + 1)

    try:
        for index, page_num in enumerate(page_numbers):
            source = args.url.format(page=page_num) if "{page}" in args.url else args.url
            print(f"Fetching: {source}")

            html, base_url = fetch_html(source)
            page_listings, skipped, duplicates, _strategy = auto_detect_listings(
                html, base_url=base_url
            )
            total_skipped += skipped
            total_duplicates += duplicates

            for item in page_listings:
                key = (item["Title"].lower(), item["Price_Numeric"], item["Location"].lower())
                if key in seen_across_pages:
                    total_duplicates += 1
                    continue
                seen_across_pages.add(key)
                all_listings.append(item)

            if "{page}" not in args.url:
                break

            if index < len(page_numbers) - 1:
                time.sleep(args.delay)

    except requests.RequestException as err:
        print(f"\nNetwork error while fetching page: {err}")
        return
    except FileNotFoundError as err:
        print(f"\nFile error: {err}")
        return

    if not all_listings:
        print(
            "\nNo listings matched the CSS selectors. "
            "If you are scraping a new website, update DEFAULT_SELECTORS in scraper.py."
        )
        return

    output_file = save_to_csv(all_listings, args.output)
    print(f"\nSaved {len(all_listings)} clean listings to: {output_file}")
    print(f"Skipped incomplete cards: {total_skipped} | Removed duplicates: {total_duplicates}")
    print_summary(all_listings)


if __name__ == "__main__":
    main()
