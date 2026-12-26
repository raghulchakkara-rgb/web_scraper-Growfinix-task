"""Flask web application for the Automated Property Listings Web Scraper.

Run locally:
    python app.py
Then open http://localhost:5000 in your browser.
"""

from __future__ import annotations

import ipaddress
import json
import socket
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

import requests
from flask import Flask, Response, jsonify, render_template, request

from scraper import (
    DEFAULT_SELECTORS,
    auto_detect_listings,
    build_csv_string,
    fetch_html,
    parse_listings,
    save_to_csv,
)

BASE_DIR = Path(__file__).parent
SAMPLE_FILE = BASE_DIR / "sample_listings.html"
LATEST_CSV_FILE = BASE_DIR / "properties.csv"

# In-memory cache of recent scrapes keyed by export_id so GET download links always work
EXPORT_CACHE: dict[str, list[dict]] = {}

app = Flask(__name__)


def _is_safe_external_url(raw_url: str) -> tuple[bool, str]:
    """Allow http(s) URLs while permitting this app's own /sample demo route."""
    parsed = urlparse(raw_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False, "Please enter a valid URL starting with http:// or https://"

    hostname = (parsed.hostname or "").lower()
    if hostname in ("localhost", "127.0.0.1") and parsed.path.rstrip("/") == "/sample":
        return True, ""

    # Block private/loopback hosts to prevent accidental local network probing
    try:
        resolved = socket.getaddrinfo(hostname, None)
        for entry in resolved:
            ip = ipaddress.ip_address(entry[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False, "For safety, scraping local/private network addresses is disabled. Use the /sample demo route or a public URL."
    except socket.gaierror:
        return False, f"Could not resolve hostname '{hostname}'. Check the URL for typos."

    return True, ""


@app.route("/")
def index() -> str:
    return render_template("index.html", default_selectors=DEFAULT_SELECTORS)


@app.route("/sample")
def sample_page() -> Response:
    """Serve the built-in practice listings page so users can test live HTTP scraping."""
    html = SAMPLE_FILE.read_text(encoding="utf-8")
    return Response(html, mimetype="text/html; charset=utf-8")


@app.route("/api/scrape", methods=["POST"])
def api_scrape():
    payload = request.get_json(silent=True) or {}
    use_sample = bool(payload.get("use_sample"))
    raw_url = str(payload.get("url") or "").strip()
    mode = str(payload.get("mode") or "auto").strip().lower()
    custom_selectors = payload.get("selectors") or {}

    try:
        pages = max(1, min(5, int(payload.get("pages") or 1)))
    except (TypeError, ValueError):
        pages = 1

    try:
        delay = max(0.5, min(5.0, float(payload.get("delay") or 1.5)))
    except (TypeError, ValueError):
        delay = 1.5

    if not use_sample and not raw_url:
        return jsonify({"error": "Please enter a website URL or click 'Try Sample Page'."}), 400

    # If user pastes a relative /sample link or clicks the sample button
    if use_sample or raw_url == "/sample":
        source_template = str(SAMPLE_FILE)
        display_source = "sample_listings.html (Built-in Demo)"
        pages = 1
    else:
        if not raw_url.startswith(("http://", "https://")):
            raw_url = "https://" + raw_url
        # Validate base URL with page=1 when pagination token is present
        test_url = raw_url.format(page=1) if "{page}" in raw_url else raw_url
        is_safe, reason = _is_safe_external_url(test_url)
        if not is_safe:
            return jsonify({"error": reason}), 400
        source_template = raw_url
        display_source = raw_url

    all_listings: list[dict] = []
    seen_keys: set[tuple[str, int | str, str]] = set()
    total_skipped = 0
    total_duplicates = 0
    strategy_used = ""
    pages_fetched = 0

    try:
        for index, page_num in enumerate(range(1, pages + 1)):
            if not use_sample and "{page}" in source_template:
                source = source_template.format(page=page_num)
            else:
                source = source_template

            html, base_url = fetch_html(source)
            pages_fetched += 1

            if mode == "custom":
                listings, skipped, dupes = parse_listings(
                    html,
                    selectors=custom_selectors,
                    base_url=base_url,
                )
                strategy_used = "Custom CSS Selectors"
            else:
                listings, skipped, dupes, strategy_used = auto_detect_listings(
                    html,
                    base_url=base_url,
                )

            total_skipped += skipped
            total_duplicates += dupes

            for item in listings:
                key = (
                    item["Title"].lower(),
                    item["Price_Numeric"],
                    item["Location"].lower(),
                )
                if key in seen_keys:
                    total_duplicates += 1
                    continue
                seen_keys.add(key)
                all_listings.append(item)

            if use_sample or "{page}" not in source_template:
                break

            if index < pages - 1:
                time.sleep(delay)

    except requests.exceptions.HTTPError as err:
        status_code = err.response.status_code if err.response is not None else "HTTP"
        hint = (
            " This site may block automated requests with bot protection."
            if status_code in (401, 403, 429)
            else ""
        )
        return (
            jsonify(
                {
                    "error": f"The website returned status {status_code}.{hint}",
                }
            ),
            502,
        )
    except requests.exceptions.Timeout:
        return jsonify({"error": "Request timed out while waiting for the website to respond."}), 504
    except requests.exceptions.SSLError:
        return jsonify({"error": "SSL certificate error while connecting to the website."}), 502
    except requests.exceptions.RequestException as err:
        return jsonify({"error": f"Could not fetch the URL: {err}"}), 502
    except FileNotFoundError as err:
        return jsonify({"error": str(err)}), 404

    if not all_listings:
        if mode == "custom":
            message = (
                "No listings matched your custom CSS selectors. "
                "Inspect the page in your browser to double-check the class names, "
                "or switch back to Auto-Detect mode."
            )
        else:
            message = (
                "Fetched the page, but no property listings could be auto-detected. "
                "The site may load listings with JavaScript, or you can open Advanced Options "
                "and enter its CSS selectors manually."
            )
        return (
            jsonify(
                {
                    "listings": [],
                    "stats": {
                        "total": 0,
                        "skipped_incomplete": total_skipped,
                        "duplicates": total_duplicates,
                        "pages_fetched": pages_fetched,
                        "strategy": strategy_used,
                        "source": display_source,
                    },
                    "csv_preview": "",
                    "warning": message,
                }
            ),
            200,
        )

    csv_preview = build_csv_string(all_listings, include_bom=False)

    # Save to properties.csv on disk and store under an export_id for native GET downloads
    save_to_csv(all_listings, str(LATEST_CSV_FILE))
    export_id = uuid.uuid4().hex[:12]
    if len(EXPORT_CACHE) >= 20:
        EXPORT_CACHE.pop(next(iter(EXPORT_CACHE)))
    EXPORT_CACHE[export_id] = all_listings

    return jsonify(
        {
            "listings": all_listings,
            "stats": {
                "total": len(all_listings),
                "skipped_incomplete": total_skipped,
                "duplicates": total_duplicates,
                "pages_fetched": pages_fetched,
                "strategy": strategy_used,
                "source": display_source,
            },
            "csv_preview": csv_preview,
            "export_id": export_id,
            "download_url": f"/api/download-csv/{export_id}",
        }
    )


def _csv_attachment_response(csv_data: str, filename: str = "properties.csv") -> Response:
    return Response(
        csv_data.encode("utf-8"),
        status=200,
        content_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@app.route("/api/download-csv", methods=["GET"])
@app.route("/api/download-csv/<export_id>", methods=["GET"])
def api_download_csv(export_id: str | None = None) -> Response:
    """Direct GET download endpoint so browsers and preview panes download natively."""
    if export_id and export_id in EXPORT_CACHE:
        csv_data = build_csv_string(EXPORT_CACHE[export_id], include_bom=True)
        return _csv_attachment_response(csv_data)

    if LATEST_CSV_FILE.exists():
        csv_data = LATEST_CSV_FILE.read_text(encoding="utf-8-sig")
        return _csv_attachment_response("\ufeff" + csv_data)

    return jsonify({"error": "No CSV available yet. Fetch listings first."}), 404


@app.route("/api/export-csv", methods=["POST"])
def api_export_csv() -> Response:
    """Supports both native HTML form POST (listings_json) and JSON POST (listings)."""
    rows = None
    if request.form.get("listings_json"):
        try:
            rows = json.loads(request.form["listings_json"])
        except json.JSONDecodeError:
            return jsonify({"error": "Invalid listings payload."}), 400
    else:
        payload = request.get_json(silent=True) or {}
        rows = payload.get("listings")

    if not isinstance(rows, list) or not rows:
        return jsonify({"error": "No listings available to export."}), 400

    csv_data = build_csv_string(rows, include_bom=True)
    return _csv_attachment_response(csv_data)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
