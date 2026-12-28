"""Edge cases of the parsers, geo lookup and tool arguments (synthetic input)."""

import asyncio
import json

import pytest

from mercedes_certified_mcp import geo, parse, server
from mercedes_certified_mcp.fetch import FetchError

# ---------------------------------------------------------------- geo


def test_missing_postcode_falls_back_to_lower_code_in_same_hundred():
    pcs = geo.postcodes()
    missing = next(str(n) for n in range(1001, 9999) if str(n) not in pcs and str(n - 1) in pcs)
    assert geo.lookup(missing) == pcs[str(int(missing) - 1)]
    # skips several missing codes before finding one
    gap = next(str(n) for n in range(1002, 9999)
               if str(n) not in pcs and str(n - 1) not in pcs and n % 100 > 1 and str(n - 2) in pcs)
    assert geo.lookup(gap) == pcs[str(int(gap) - 2)]


def test_lookup_rejects_non_postcodes():
    assert geo.lookup("abc") is None
    assert geo.lookup("12345") is None


# ---------------------------------------------------------------- list cards

CARD = """<div data-href="/mercedes-benz/{slug}/x/occ{id}?language=nl-BE" class="c-overview__item">
<span class="c-overview__item__price">&euro;&nbsp;{price}</span>
<div class="c-overview__item__title">{title}</div>
<ul>{items}</ul>
<div class="c-dealerbox__info">Dealer (Gent)</div>
<script>var x = "<div data-href=\\"/nope\\">";</script>
</div>"""


def card(items="", slug="c-klasse", id="123456", price="10.000", title="C 300 e"):
    lis = "".join(f'<li class="c-overview__item__list-item">{i}</li>' for i in items)
    return CARD.format(slug=slug, id=id, price=price, title=title, items=lis)


def test_card_fields_for_non_electric_car():
    (c,) = parse.parse_list(card(["2021", "10 km", "Manueel", "Hybride benzine", "Tweedehands", "Actie"]))
    assert c["model"] == "C-Klasse"
    assert c["transmission"] == "Manueel" and c["fuel"] == "Hybride benzine"
    assert c["program"] == "Tweedehands" and c["extra"] == ["Actie"]
    assert c["monthly_eur"] is None and c["battery_soh_pct"] is None
    assert c["power_kw"] is None and c["vat_deductible"] is False


def test_card_power_without_hp_and_kw_without_number():
    (c,) = parse.parse_list(card(["150 kW"]))
    assert c["power_kw"] == 150 and c["power_hp"] is None
    (c,) = parse.parse_list(card(["? kW"]))
    assert c["power_kw"] is None


def test_cards_without_id_or_short_path_are_handled():
    assert parse.parse_list('<div data-href="/mercedes-benz/eqa/x/no-id">x</div>') == []
    (c,) = parse.parse_list(card().replace("/mercedes-benz/c-klasse/x/occ", "/mercedes-benz/occ"))
    assert c["model"] is None
    assert parse._parse_card(parse.BeautifulSoup("<p>no card</p>", "html.parser")) is None


def test_price_without_digits_and_missing_counter():
    (c,) = parse.parse_list(card(price="op aanvraag"))
    assert c["price_eur"] is None
    assert parse.total_results("<html></html>") is None


# ---------------------------------------------------------------- dealers


def test_parse_dealers_skips_entries_without_vafcode():
    raw = json.dumps({"dealers": [{"vafcode": ""}, {"vafcode": "1", "bedrijfsnaam": "X", "postcode": "9000"}]})
    (d,) = parse.parse_dealers(raw)
    assert d["name"] == "X" and d["import_id"] is None and d["phone"] is None


def test_match_dealer_without_parentheses_and_empty_label():
    ds = [{"name": "Godefroy", "city": "HALLE", "postcode": "1500"}]
    assert parse.match_dealer("Godefroy Halle", ds)["postcode"] == "1500"  # words, no city part
    assert parse.match_dealer("Godefroy", ds) is None  # one brand word only: too weak
    assert parse.match_dealer(None, ds) is None


def test_dealer_from_detail_breaks_ties_on_name():
    ds = [
        {"name": "Groep JAM Hasselt", "postcode": "3500"},
        {"name": "Andere Garage", "postcode": "3500"},
    ]
    d = parse.dealer_from_detail({"name": "Andere Garage", "postcode": "3500"}, ds)
    assert d["name"] == "Andere Garage"
    new = parse.dealer_from_detail({"postcode": "2590"}, ds)
    assert new["street"] == "" and new["name"] == ""


# ---------------------------------------------------------------- detail page


def detail(body="", ld=None):
    script = f'<script type="application/ld+json">{ld}</script>' if ld is not None else ""
    return f"<html><body>{body}{script}</body></html>"


def test_detail_minimal_page():
    d = parse.parse_detail(detail(), "1")
    assert d["model"] is None and d["version"] is None
    assert d["price_eur"] is None and d["options"] == [] and d["dealer"] == {}
    assert d["program"] is None and d["warranty_months"] is None and d["reserved"] is False
    assert d["url"].endswith("occ1")


def test_detail_ignores_bad_or_foreign_jsonld():
    assert parse.parse_detail(detail(ld="{not json"), "1")["availability"] is None
    assert parse.parse_detail(detail(ld='{"@type": "Organization"}'), "1")["availability"] is None
    assert parse.parse_detail(detail(ld='{"@type": "Car", "offers": {}}'), "1")["availability"] is None


def test_detail_sold_out_and_reserved_text():
    sold = parse.parse_detail(detail(ld='{"@type": "Car", "offers": {"availability": "SoldOut"}}'), "1")
    assert sold["availability"] == "SoldOut" and sold["reserved"] is True
    assert parse.parse_detail(detail("<span> Gereserveerd </span>"), "1")["reserved"] is True


def test_detail_used_programme_specs_and_dealer_without_phone():
    body = """
    <h1 class="h1 c-detailheader__intro__title">EQA</h1>
    <table><tr class="c-table__row"><td class="c-table__col">Alleen</td></tr>
    <tr class="c-table__row"><td class="c-table__col"></td><td class="c-table__col">x</td></tr>
    <tr class="c-table__row"><td class="c-table__col">Kleur</td><td class="c-table__col">Zwart</td></tr></table>
    <ul><li class="c-options__item">(583) Warmtepomp</li><li class="c-options__item">(583) Warmtepomp</li>
    <li class="c-options__item"></li></ul>
    <span id="price_v5">12.500</span>
    <div class="flexbox_item1"><ul class="c-overview__item__list"><li>2020</li></ul></div>
    <div class="c-dealerbox__info"><div class="h2">Garage</div><p>Ergens zonder postcode</p></div>
    <div id="garantiesoort"><img alt="Mercedes-Benz Used"></div>
    """
    d = parse.parse_detail(detail(body), "1")
    assert d["model"] == "EQA" and d["version"] is None
    assert d["specs"] == {"Kleur": "Zwart"}
    assert d["options"] == ["(583) Warmtepomp"]
    assert d["price_eur"] == 12500 and d["summary"] == ["2020"] and d["battery_soh_pct"] is None
    assert d["dealer"] == {"name": "Garage", "phone": None, "address": "Ergens zonder postcode"}
    assert d["warranty_months"] == 12


def test_detail_dealer_box_without_paragraph_and_empty_programme():
    body = '<div class="c-dealerbox__info"></div><div id="garantiesoort"><img></div>'
    d = parse.parse_detail(detail(body), "1")
    assert d["dealer"] == {"name": None} and d["program"] == "" and d["warranty_months"] is None


# ---------------------------------------------------------------- tool arguments


@pytest.fixture
def site(monkeypatch):
    from tests.test_server import DEALERS, DETAIL, LIST

    state = {"detail": DETAIL, "error": None}

    async def get_text(path, params=None):
        if path == server.LIST_PATH:
            return LIST
        if path == server.DEALERS_PATH:
            return DEALERS
        if state["error"]:
            raise state["error"]
        return state["detail"]

    monkeypatch.setattr(server.fetcher, "get_text", get_text)
    monkeypatch.setattr(server, "_label_cache", {})
    return state


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize(
    "kwargs,msg",
    [
        ({"fuel": "kolen"}, "unknown fuel"),
        ({"radius_km": 10}, "requires postcode"),
        ({"postcode": "0000"}, "unknown Belgian postcode"),
    ],
)
def test_search_rejects_bad_arguments(site, kwargs, msg):
    with pytest.raises(ValueError, match=msg):
        run(server.search_cars(**kwargs))


@pytest.mark.parametrize(
    "kwargs,count",
    [
        ({"price_min": 40000}, 0),
        ({"price_max": 30000}, 0),
        ({"price_min": 30000, "price_max": 35000}, 1),
        ({"year_min": 2024}, 0),
        ({"km_max": 50000}, 0),
        ({"km_max": 60000, "year_min": 2023}, 1),
        ({"postcode": "2590", "radius_km": 10}, 0),
    ],
)
def test_search_filters(site, kwargs, count):
    assert run(server.search_cars(**kwargs))["count"] == count


def test_search_limit_and_price_sort(site):
    res = run(server.search_cars(limit=0))
    assert res["returned"] == 1 and "origin" not in res


def test_search_cars_with_missing_values_are_filtered_out(site, monkeypatch):
    async def catalogue(code, model=None):
        return [{"id": "1", "title": "X", "model": None, "price_eur": None, "year": None, "km": None,
                 "dealer_label": None}], 1

    monkeypatch.setattr(server, "_catalogue", catalogue)
    for kw in ({"price_min": 1}, {"price_max": 1}, {"year_min": 1}, {"km_max": 1}):
        assert run(server.search_cars(**kw))["count"] == 0
    res = run(server.search_cars(postcode="2590"))
    assert res["cars"][0]["distance_km"] is None and res["unmatched_dealer_labels"] == 1


def test_fallback_survives_sold_car_and_is_capped(site, monkeypatch):
    site["error"] = FetchError("not found", 404)
    cars = [{"id": str(i), "dealer_label": f"Onbekend {i} (Nergens)"} for i in range(server.MAX_FALLBACK_LABELS + 2)]
    cars.append({"id": "x", "dealer_label": "Onbekend 0 (Nergens)"})  # duplicate label
    resolved = run(server._resolve_labels(cars, []))
    assert len(resolved) == server.MAX_FALLBACK_LABELS
    assert all(v is None for v in resolved.values())
    # cached as unresolvable: no new lookup on the next call
    site["error"] = AssertionError("should not fetch")
    assert run(server._resolve_labels(cars[:1], []))["Onbekend 0 (Nergens)"] is None


def test_with_coords_for_record_without_postcode():
    d = server._with_coords({"postcode": ""})
    assert d["lat"] is None and d["coords_source"] is None
    assert server._with_coords(d) is d


def test_site_model_aliases():
    assert server._site_model(None) is None
    assert server._site_model("e") == "E-Klasse"
    assert server._site_model("eqe suv") is None


def test_get_car(site):
    assert run(server.get_car("https://x/mercedes-benz/eqb/x/occ22211445"))["price_eur"] == 33990
    with pytest.raises(ValueError, match="numeric id"):
        run(server.get_car("abc"))
    site["error"] = FetchError("not found", 404)
    with pytest.raises(ValueError, match="sold or withdrawn"):
        run(server.get_car("22211445"))
    site["error"] = FetchError("HTTP 503", 503)
    with pytest.raises(FetchError):
        run(server.get_car("22211445"))


def test_list_dealers(site):
    everything = run(server.list_dealers())
    assert everything["count"] > 50 and "distance_km" not in everything["dealers"][0]
    near = run(server.list_dealers(postcode="2590", radius_km=10))
    assert [d["name"] for d in near["dealers"]] == ["Hedin Automotive Lier", "TAC nv (Truck en Auto Center)"]
    assert run(server.list_dealers(postcode="2590"))["count"] == everything["count"]
    with pytest.raises(ValueError, match="requires postcode"):
        run(server.list_dealers(radius_km=5))
    with pytest.raises(ValueError, match="unknown Belgian postcode"):
        run(server.list_dealers(postcode="0000"))


def test_list_dealers_without_coordinates(site, monkeypatch):
    monkeypatch.setattr(server.geo, "lookup", lambda pc: ("Berlaar", 51.1, 4.6) if pc == "2590" else None)
    res = run(server.list_dealers(postcode="2590", radius_km=50))
    assert res["count"] == 0
    assert run(server.list_dealers(postcode="2590"))["dealers"][0]["distance_km"] is None


def test_main_runs_stdio_server(monkeypatch):
    called = []
    monkeypatch.setattr(server.server, "run", lambda: called.append(True))
    server.main()
    assert called == [True]
