import asyncio
from pathlib import Path

import pytest

from mercedes_certified_mcp import server

FX = Path(__file__).parent / "fixtures"
LIST = (FX / "list_snippet.html").read_text("utf-8")
DEALERS = (FX / "dealers.json").read_text("utf-8")
DETAIL = (FX / "detail_eqb.html").read_text("utf-8")


@pytest.fixture
def fake_site(monkeypatch):
    calls = []
    pages = {"list": LIST, "params": []}

    async def get_text(path, params=None):
        calls.append(path)
        if path == server.LIST_PATH:
            pages["params"].append(dict(params or {}))
        if path == server.LIST_PATH:
            return pages["list"]
        if path == server.DEALERS_PATH:
            return DEALERS
        if "/occ" in path:
            return DETAIL
        raise AssertionError(path)

    monkeypatch.setattr(server.fetcher, "get_text", get_text)
    monkeypatch.setattr(server, "_label_cache", {})
    return pages, calls


def test_search_matches_label_without_detail_lookup(fake_site):
    _, calls = fake_site
    res = asyncio.run(server.search_cars(fuel="elektrisch", postcode="2590", radius_km=50))
    assert res["count"] == 1
    car = res["cars"][0]
    assert car["dealer"]["name"] == "Hedin Automotive Sint-Niklaas"
    assert 30 < car["distance_km"] < 40
    assert not any("/occ" in p for p in calls)


def test_unknown_label_falls_back_to_detail_page(fake_site):
    pages, calls = fake_site
    pages["list"] = LIST.replace("Hedin Certified (Sint-Niklaas)", "Nieuwe Dealer (Ergens)")
    res = asyncio.run(server.search_cars(postcode="2590", radius_km=50))
    assert res["count"] == 1
    assert "unmatched_dealer_labels" not in res
    assert res["cars"][0]["dealer"]["postcode"] == "9100"
    assert sum("/occ" in p for p in calls) == 1
    # second search reuses the resolved label
    asyncio.run(server.search_cars(postcode="2590", radius_km=50))
    assert sum("/occ" in p for p in calls) == 1


def test_unresolvable_label_is_reported(fake_site, monkeypatch):
    pages, _ = fake_site
    pages["list"] = LIST.replace("Hedin Certified (Sint-Niklaas)", "Nieuwe Dealer (Ergens)")
    monkeypatch.setattr(server.parse, "dealer_from_detail", lambda info, dealers: None)
    res = asyncio.run(server.search_cars(postcode="2590"))
    assert res["unmatched_dealer_labels"] == 1
    assert res["cars"][0]["dealer"] is None


def test_search_reports_site_and_parsed_totals(fake_site):
    res = asyncio.run(server.search_cars(fuel="elektrisch"))
    assert res["site_total"] == 1
    assert res["parsed_total"] == 1


@pytest.mark.parametrize("given,sent", [("eqb", "EQB"), ("EQB", "EQB"), ("c-klasse", "C-Klasse"), ("C", "C-Klasse"), ("g klasse", "G-Klasse")])
def test_known_model_is_filtered_by_the_site(fake_site, given, sent):
    pages, _ = fake_site
    asyncio.run(server.search_cars(model=given, fuel="elektrisch"))
    assert pages["params"][-1]["model"] == sent
    assert pages["params"][-1]["brandstof"] == "E"


def test_known_model_trusts_site_result(fake_site):
    # the site already filtered on model; no local substring check on top
    res = asyncio.run(server.search_cars(model="GLC"))
    assert res["count"] == 1


def test_free_text_model_is_filtered_locally(fake_site):
    pages, _ = fake_site
    res = asyncio.run(server.search_cars(model="250 Business"))
    assert "model" not in pages["params"][-1]
    assert res["count"] == 1
    assert asyncio.run(server.search_cars(model="AMG Line"))["count"] == 0
