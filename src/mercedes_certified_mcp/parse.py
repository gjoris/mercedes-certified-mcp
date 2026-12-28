"""Parsers for the server-rendered HTML/JSON of certified.cars.mercedes-benz.be.

All input is untrusted: we only read text and attributes, nothing is executed.
"""

from __future__ import annotations

import html as htmllib
import json
import re
import unicodedata
from typing import Any

from bs4 import BeautifulSoup

ID_RE = re.compile(r"/occ(\d+)")
NUM_RE = re.compile(r"\d[\d.\s]*")


def _text(el: Any) -> str:
    if el is None:
        return ""
    return " ".join(el.get_text(" ", strip=True).split())


def _int(s: str | None) -> int | None:
    if not s:
        return None
    m = NUM_RE.search(s.replace("\xa0", " "))
    if not m:
        return None
    digits = re.sub(r"\D", "", m.group(0))
    return int(digits) if digits else None


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", s.lower())


# ---------------------------------------------------------------- list page


def total_results(page: str) -> int | None:
    m = re.search(r'class="update-num">([\d.]+)<', page)
    return _int(m.group(1)) if m else None


def parse_list(page: str) -> list[dict[str, Any]]:
    """Parse every car card of a voertuigen.cgi result page."""
    starts = [m.start() for m in re.finditer(r'<div data-href="/mercedes-benz/', page)]
    cars = []
    for i, s in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else len(page)
        chunk = page[s:e]
        # cut off the trailing inline <script> of the card before parsing
        chunk = re.sub(r"(?is)<script.*?</script>", "", chunk)
        car = _parse_card(BeautifulSoup(chunk, "html.parser"))
        if car:
            cars.append(car)
    return cars


def _parse_card(soup: BeautifulSoup) -> dict[str, Any] | None:
    root = soup.find("div", attrs={"data-href": True})
    if root is None:
        return None
    href = htmllib.unescape(root["data-href"])
    m = ID_RE.search(href)
    if not m:
        return None
    path = href.split("?")[0]
    parts = path.strip("/").split("/")
    model_slug = parts[1] if len(parts) > 2 else ""

    price = _int(_text(soup.select_one(".c-overview__item__price")))
    monthly_el = soup.select_one(".c-overview__item__price_monthly-amount")
    monthly = _int(_text(monthly_el)) if monthly_el else None

    car: dict[str, Any] = {
        "id": m.group(1),
        "url": "https://certified.cars.mercedes-benz.be" + path,
        "title": _text(soup.select_one(".c-overview__item__title")),
        "model": model_slug.upper().replace("-KLASSE", "-Klasse") if model_slug else None,
        "price_eur": price,
        "monthly_eur": monthly,
        "year": None,
        "km": None,
        "transmission": None,
        "fuel": None,
        "power_kw": None,
        "power_hp": None,
        "battery_soh_pct": None,
        "vat_deductible": False,
        "program": None,
        "dealer_label": _text(soup.select_one(".c-dealerbox__info")) or None,
        "extra": [],
    }
    for li in soup.select("li.c-overview__item__list-item"):
        t = _text(li)
        cls = li.get("class") or []
        tl = t.lower()
        if "batteryCondition" in cls:
            car["battery_soh_pct"] = _int(t)
        elif re.fullmatch(r"(19|20)\d\d", t):
            car["year"] = int(t)
        elif tl.endswith(" km"):
            car["km"] = _int(t)
        elif tl in ("automaat", "handgeschakeld", "manueel", "automatique", "manuelle"):
            car["transmission"] = t
        elif re.search(r"\bkw\b", tl):
            kw = re.search(r"(\d+)\s*kw", tl)
            hp = re.search(r"(\d+)\s*pk", tl)
            car["power_kw"] = int(kw.group(1)) if kw else None
            car["power_hp"] = int(hp.group(1)) if hp else None
        elif tl in ("elektrisch", "benzine", "diesel") or "hybride" in tl or "hybrid" in tl:
            car["fuel"] = t
        elif "btw" in tl:
            car["vat_deductible"] = True
        elif tl in ("certified", "tweedehands", "used"):
            car["program"] = t
        else:
            car["extra"].append(t)
    if not car["extra"]:
        del car["extra"]
    return car


# ---------------------------------------------------------------- dealers


def parse_dealers(raw: str) -> list[dict[str, Any]]:
    data = json.loads(raw)
    out = []
    for d in data.get("dealers", []):
        if not d.get("vafcode"):
            continue
        out.append(
            {
                "import_id": str(d.get("importID") or "") or None,
                "vafcode": str(d.get("vafcode")),
                "name": str(d.get("bedrijfsnaam") or "").strip(),
                "street": str(d.get("straat_huisnummer") or "").strip(),
                "postcode": str(d.get("postcode") or "").strip(),
                "city": str(d.get("plaats") or "").strip(),
                "phone": str(d.get("telefoon") or "").strip() or None,
                "website": str(d.get("website") or "").strip() or None,
            }
        )
    return out


def match_dealer(label: str | None, dealers: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Map a card label like 'Hedin Certified (Sint-Niklaas)' to a dealer record."""
    if not label:
        return None
    m = re.match(r"^(.*?)\s*\(([^)]*)\)\s*$", label)
    brand, city = (m.group(1), m.group(2)) if m else (label, "")
    city_n = norm(city)
    brand_words = [norm(w) for w in re.split(r"[\s\-]+", brand) if len(norm(w)) >= 3]
    brand_words = [w for w in brand_words if w not in ("certified", "garage", "groep", "by")]
    best, best_score = None, 0
    for d in dealers:
        hay = norm(d["name"] + " " + d["city"])
        score = 0
        if city_n and city_n in hay:
            score += 2
        score += sum(1 for w in brand_words if w in hay)
        if score > best_score:
            best, best_score = d, score
    return best if best_score >= 2 else None


def dealer_from_detail(info: dict[str, Any], dealers: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Resolve the dealer box of a detail page ({name, address, postcode, city, phone})
    to a dealer record: same postcode first, name words as tie-breaker. When no record
    has that postcode, return a record built from the detail page itself."""
    pc = (info or {}).get("postcode")
    if not pc:
        return None
    same = [d for d in dealers if d["postcode"] == pc]
    if len(same) == 1:
        return same[0]
    if same:
        words = {norm(w) for w in re.split(r"[\s\-()]+", info.get("name") or "") if len(norm(w)) >= 3}
        return max(same, key=lambda d: sum(1 for w in words if w in norm(d["name"])))
    street = (info.get("address") or "").split(" - ")[0].strip()
    return {
        "import_id": None,
        "vafcode": None,
        "name": info.get("name") or "",
        "street": street,
        "postcode": pc,
        "city": info.get("city") or "",
        "phone": info.get("phone"),
        "website": None,
    }


# ---------------------------------------------------------------- detail page

FLAG_PATTERNS = {
    "heat_pump": re.compile(r"warmtepomp|heat ?pump|pompe à chaleur", re.I),
    "tow_hitch": re.compile(r"trekhaak|trekinrichting|aanhangwagen|attelage|anhängevorrichtung", re.I),
    # "URBAN GUARD 360°-voertuigbeveiliging" is an alarm, so require "camera".
    "camera_360": re.compile(r"360\s*°?[\s-]*(graden[\s-]*)?cam[eé]ra|cam[eé]ra.{0,20}360|surround ?view|rondomzicht", re.I),
}
OPTION_CODE_RE = re.compile(r"^\(([A-Z0-9]{2,4})\)\s*")


# Mercedes-Benz option codes, verified on certified.cars.mercedes-benz.be (2026-12-28)
# across EQA/EQB/EQE/EQS/CLA/GLC and NL/EN option texts.
FLAG_CODES = {
    "heat_pump": {"583"},  # Warmtepomp / Heat pump
    "tow_hitch": {"550"},  # Trekhaak met ESP-aanhangwagenstabilisatie
    "camera_360": {"501", "P47"},  # 360° camera / Parkeerpakket met 360° camera
}


def option_flags(options: list[str]) -> dict[str, Any]:
    """Flags per feature: option code first, option text as fallback.

    `<flag>_source` is "code", "text" or None; `<flag>_evidence` lists the option lines."""
    flags: dict[str, Any] = {}
    for key, pat in FLAG_PATTERNS.items():
        by_code, by_text = [], []
        for o in options:
            m = OPTION_CODE_RE.match(o)
            if m and m.group(1) in FLAG_CODES[key]:
                by_code.append(o)
            elif pat.search(OPTION_CODE_RE.sub("", o)):
                by_text.append(o)
        flags[key] = bool(by_code or by_text)
        flags[key + "_source"] = "code" if by_code else ("text" if by_text else None)
        flags[key + "_evidence"] = by_code + by_text
    return flags


def _jsonld(soup: BeautifulSoup) -> dict[str, Any] | None:
    for s in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(s.string or "", strict=False)
        except (ValueError, TypeError):
            continue
        if isinstance(data, dict) and data.get("@type") == "Car":
            return data
    return None


def parse_detail(page: str, car_id: str) -> dict[str, Any]:
    soup = BeautifulSoup(page, "html.parser")
    ld = _jsonld(soup)

    h1 = soup.select_one("h1.c-detailheader__intro__title")
    sub = h1.select_one(".c-detailheader__intro__subtitle") if h1 else None
    version = _text(sub)
    model = _text(h1).replace(version, "").strip() if h1 else None

    specs: dict[str, str] = {}
    for row in soup.select("tr.c-table__row"):
        cols = row.select("td.c-table__col")
        if len(cols) >= 2:
            k, v = _text(cols[0]), _text(cols[1])
            if k and v:
                specs[k] = v

    options = []
    for li in soup.select("li.c-options__item"):
        t = _text(li)
        if t and t not in options:
            options.append(t)

    def price(span_id: str) -> int | None:
        el = soup.find("span", id=span_id)
        if not el:
            return None
        return _int(el.get("data-price") or _text(el))

    summary = []
    battery = None
    hdr = soup.select_one(".flexbox_item1 ul.c-overview__item__list")
    if hdr:
        for li in hdr.select("li"):
            if "batteryCondition" in (li.get("class") or []):
                battery = _int(_text(li))
            else:
                summary.append(_text(li))

    dealer: dict[str, Any] = {}
    box = soup.select_one(".c-dealerbox__info")
    if box:
        name = box.select_one(".h2")
        dealer["name"] = _text(name) or None
        p = box.find("p")
        if p:
            tel = p.find("a", href=re.compile(r"^tel:"))
            dealer["phone"] = _text(tel) or None
            if tel:
                tel.extract()
            addr = _text(p)
            dealer["address"] = addr or None
            am = re.search(r"\b(\d{4})\s+(.+)$", addr)
            if am:
                dealer["postcode"], dealer["city"] = am.group(1), am.group(2).strip()

    program_el = soup.select_one("#garantiesoort img")
    program = (program_el.get("alt") or "").strip() if program_el else None
    warranty_months = None
    if program:
        warranty_months = 24 if "certified" in program.lower() else 12

    carpass = soup.select_one("a#carpass")
    availability = None
    if ld:
        availability = str((ld.get("offers") or {}).get("availability") or "") or None
    page_l = page.lower()
    reserved_text = bool(re.search(r">\s*(gereserveerd|réservé|verkocht|vendu)\s*<", page_l))
    reserved = reserved_text or bool(availability and availability not in ("InStock", "http://schema.org/InStock"))

    detail: dict[str, Any] = {
        "id": car_id,
        "url": (ld or {}).get("offers", {}).get("url")
        or f"https://certified.cars.mercedes-benz.be/mercedes-benz/x/x/occ{car_id}",
        "model": model or None,
        "version": version or None,
        "summary": summary,
        "first_registration": specs.get("Eerste inschrijving"),
        "km": _int((ld or {}).get("mileageFromOdometer", {}).get("value")),
        "fuel": (ld or {}).get("fuelType"),
        "body": (ld or {}).get("bodyType"),
        "color": specs.get("Kleur"),
        "battery_soh_pct": battery,
        "range_wltp_km": _int(specs.get("Electrisch rijbereik (WLTC)") or specs.get("Elektrisch rijbereik (WLTP)")),
        "price_eur": price("price_v5") or price("prijs_mbcc"),
        "catalog_price_eur": price("prijs_catalogus"),
        "program": program,
        "warranty_months": warranty_months,
        "carpass_url": carpass.get("href") if carpass else None,
        "availability": availability,
        "reserved": reserved,
        "reserved_note": (
            "Site shows no explicit reserved label; derived from schema.org availability "
            "and any 'gereserveerd/verkocht' text. A reserved car may simply disappear."
        ),
        "dealer": dealer,
        "specs": specs,
        "options": options,
    }
    detail.update(option_flags(options))
    return detail
