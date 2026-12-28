"""Step definitions for the Gherkin scenarios in tests/features (offline, fixture pages)."""

import asyncio

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from mercedes_certified_mcp import server
from mercedes_certified_mcp.fetch import FetchError
from tests.test_server import DEALERS, DETAIL, LIST

scenarios("search_cars.feature", "car_details.feature")


@pytest.fixture
def site(monkeypatch):
    state = {"list": LIST, "detail": {"22211445": DETAIL}, "params": []}

    async def get_text(path, params=None):
        if path == server.LIST_PATH:
            state["params"].append(dict(params or {}))
            return state["list"]
        if path == server.DEALERS_PATH:
            return DEALERS
        car_id = path.rsplit("occ", 1)[1]
        if car_id not in state["detail"]:
            raise FetchError("not found", 404)
        return state["detail"][car_id]

    monkeypatch.setattr(server.fetcher, "get_text", get_text)
    monkeypatch.setattr(server, "_label_cache", {})
    return state


@pytest.fixture
def outcome():
    return {}


# ---------------------------------------------------------------- given


@given(parsers.parse('the Certified site lists an EQB 250 Business Line for 33990 euro at "{label}"'))
def site_lists_eqb(site, label):
    assert label in site["list"]


@given(parsers.parse('the dealer label on the card is "{label}"'))
def unknown_label(site, label):
    site["list"] = site["list"].replace("Hedin Certified (Sint-Niklaas)", label)


@given(parsers.parse("the Certified site has the detail page of car {car_id}"))
def has_detail(site, car_id):
    assert car_id in site["detail"]


@given(parsers.parse("car {car_id} is no longer on the site"))
def car_gone(site, car_id):
    site["detail"].pop(car_id, None)


# ---------------------------------------------------------------- when


@when(parsers.parse('I search for "{fuel}" cars within {radius:d} km of postcode "{postcode}"'))
def search_radius(outcome, fuel, radius, postcode):
    outcome["result"] = asyncio.run(server.search_cars(fuel=fuel, postcode=postcode, radius_km=radius))


@when(parsers.parse('I search for model "{model}"'))
def search_model(outcome, model):
    outcome["result"] = asyncio.run(server.search_cars(model=model))


@when(parsers.parse('I ask for car "{car_id}"'))
def ask_car(outcome, car_id):
    try:
        outcome["car"] = asyncio.run(server.get_car(car_id))
    except ValueError as e:
        outcome["error"] = str(e)


@when(parsers.parse('I list the dealers within {radius:d} km of postcode "{postcode}"'))
def list_near(outcome, radius, postcode):
    outcome["result"] = asyncio.run(server.list_dealers(postcode=postcode, radius_km=radius))


# ---------------------------------------------------------------- then


@then(parsers.re(r"I get (?P<n>\d+) cars?"))
def count_cars(outcome, n):
    assert outcome["result"]["count"] == int(n)


@then(parsers.parse('the first car is the "{title}" for {price:d} euro'))
def first_car(outcome, title, price):
    car = outcome["result"]["cars"][0]
    assert (car["title"], car["price_eur"]) == (title, price)


@then(parsers.parse('its dealer is "{name}" at about {km:d} km'))
def dealer_distance(outcome, name, km):
    car = outcome["result"]["cars"][0]
    assert car["dealer"]["name"] == name
    assert abs(car["distance_km"] - km) < 1


@then(parsers.parse('the site is asked for model "{model}"'))
def site_model(site, model):
    assert site["params"][-1]["model"] == model


@then(parsers.parse("the price is {price:d} euro"))
def price(outcome, price):
    assert outcome["car"]["price_eur"] == price


@then(parsers.parse("the warranty is {months:d} months"))
def warranty(outcome, months):
    assert outcome["car"]["warranty_months"] == months


@then("the car has no heat pump, no tow hitch and no 360 degree camera")
def no_flags(outcome):
    car = outcome["car"]
    assert not (car["heat_pump"] or car["tow_hitch"] or car["camera_360"])


@then("the car is not reserved")
def not_reserved(outcome):
    assert outcome["car"]["reserved"] is False


@then("I am told the car is probably sold or withdrawn")
def sold(outcome):
    assert "sold or withdrawn" in outcome["error"]


@then(parsers.parse('I get the dealers "{first}" and "{second}"'))
def dealers(outcome, first, second):
    assert [d["name"] for d in outcome["result"]["dealers"]] == [first, second]
