"""Public Dairy profiles for Book. No private API credentials or visitor cookies."""
import json
import re
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlsplit

from flask import make_response, render_template, request
from ..content import get_businesses, get_categories, get_locations

SLUG = re.compile(r"[a-z0-9](?:[a-z0-9]|-(?!-)){1,46}[a-z0-9]")
MAX_BODY = 384 * 1024


def _published(slug):
    # Only a fixed upstream and validated path. Never follow redirects or use a stale profile.
    conn = HTTPSConnection("api.kallah.in", timeout=4)
    try:
        conn.request("GET", "/dev/api/v1/Dairy/portal/m/" + slug,
                     headers={"Accept": "application/json", "Cache-Control": "no-cache"})
        response = conn.getresponse()
        if response.status in (403, 404, 410):
            return None
        if response.status != 200 or response.headers.get_content_type() != "application/json":
            raise ValueError("Profile service unavailable")
        data = response.read(MAX_BODY + 1)
        if len(data) > MAX_BODY:
            raise ValueError("Profile too large")
        return json.loads(data)
    finally:
        conn.close()


def _profile(raw, slug):
    if not isinstance(raw, dict) or raw.get("slug") != slug or not isinstance(raw.get("name"), str):
        raise ValueError("Profile mismatch")
    links = []
    if re.fullmatch(r"[6-9][0-9]{9}", str(raw.get("whatsapp", ""))):
        links.append(("WhatsApp", "https://wa.me/91" + str(raw["whatsapp"])))
    for key, label in (("maps", "Directions"), ("instagram", "Instagram"), ("website", "Website")):
        href = raw.get(key) or ""
        url = urlsplit(href)
        if url.scheme == "https" and url.hostname and not url.username and "\\" not in href:
            links.append((label, href))
    photo = raw.get("photo") or ""
    if not re.fullmatch(r"/9j/[a-zA-Z0-9+/]*={0,2}", photo):
        photo = ""
    products = []
    for item in raw.get("products", [])[:50]:
        paise = item["paise"]
        if type(paise) is int and 0 <= paise <= 100000000:
            price = f"₹{paise // 100:,}" + (f".{paise % 100:02d}" if paise % 100 else "")
            products.append((item["name"], item["unit"], price))
    return dict(name=raw["name"], area=raw.get("area", ""), tagline=raw.get("tagline", ""),
                links=links, photo=photo, products=products)


def _discover(area):
    cities = get_locations()
    city = next((c for c in cities if c["name"].casefold() in area.casefold()), None)
    if not city:
        city = next((c for c in cities if c["slug"] == "trichy"), None)
    if not city:
        return []
    cards = []
    for category in get_categories(city["slug"]):
        entry = next((b for b in get_businesses(city["slug"], category["slug"]) if b.get("featured")), None)
        if entry:
            cards.append((city, category, entry))
        if len(cards) == 3:
            break
    return cards


def profile_response(slug):
    profile, status = None, 404
    if SLUG.fullmatch(slug):
        try:
            raw = _published(slug)
            if raw is not None:
                profile = _profile(raw, slug)
                status = 200
        except (HTTPException, OSError, ValueError, KeyError, TypeError, AttributeError):
            status = 503
    title = profile["name"] if profile else "Shop unavailable"
    meta = dict(title=title + " | KALLAH Book", indexable=False,
                description="Dairy shop on KALLAH Book", canonical="https://book.kallah.in" + request.path)
    response = make_response(render_template(
        "pages/dairy.html", shop=profile, status=status, meta=meta, active_city=None, is_root=False,
        suggestions=_discover(profile["area"]) if profile else []), status)
    response.headers.update({"Cache-Control": "private, no-store, max-age=0",
                             "X-Robots-Tag": "noindex, noarchive", "Referrer-Policy": "no-referrer",
                             "Content-Security-Policy": "frame-ancestors 'none'; base-uri 'none'; object-src 'none'; script-src 'self'"})
    if status == 503:
        response.headers["Retry-After"] = "60"
    return response
