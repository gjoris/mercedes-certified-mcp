import json
from pathlib import Path

from mercedes_certified_mcp import geo, parse

FX = Path(__file__).parent / "fixtures"


def dealers():
    return parse.parse_dealers((FX / "dealers.json").read_text("utf-8"))


def test_parse_list_card():
    cars = parse.parse_list((FX / "list_snippet.html").read_text("utf-8"))
    assert len(cars) == 1
    c = cars[0]
    assert c["id"] == "22211445"
    assert c["title"] == "EQB 250 Business Line"
    assert c["model"] == "EQB"
    assert c["price_eur"] == 33990
    assert c["year"] == 2023 and c["km"] == 53006
    assert c["fuel"] == "Elektrisch"
    assert c["power_kw"] == 140 and c["power_hp"] == 191
    assert c["battery_soh_pct"] == 97
    assert c["program"] == "Certified"
    assert c["dealer_label"] == "Hedin Certified (Sint-Niklaas)"


def test_match_dealer_labels():
    ds = dealers()
    cases = {
        "Hedin Certified (Sint-Niklaas)": "Hedin Automotive Sint-Niklaas",
        "Godefroy (Halle)": "Godefroy",
        "Certified by CarAvenue (Alleur)": "Certified by CarAvenue Alleur",
        "Groep JAM (Bree)": "Groep JAM",
        "Van Mossel Pans (Brecht)": "Van Mossel Brecht",
        "Certified Hedin (Lokeren)": "Hedin Automotive Lokeren",
        "Ghistelinck (Nazareth- De Pinte)": "Ghistelinck Nazareth - De Pinte",
        "MONNIER  (Sint-Pieters-Leeuw)": "MONNIER Eurostar 2000",
        "Hedin Certified (Wilrijk)": "Hedin Certified Wilrijk",
    }
    for label, name in cases.items():
        d = parse.match_dealer(label, ds)
        assert d is not None and d["name"] == name, label
    assert parse.match_dealer("Onbekend (Nergens)", ds) is None


def test_parse_detail():
    d = parse.parse_detail((FX / "detail_eqb.html").read_text("utf-8"), "22211445")
    assert d["model"] == "EQB" and d["version"] == "EQB 250 Business Line"
    assert d["price_eur"] == 33990 and d["catalog_price_eur"] == 62448
    assert d["first_registration"] == "17-01-2023"
    assert d["km"] == 53006
    assert d["battery_soh_pct"] == 97
    assert d["range_wltp_km"] == 468
    assert d["program"] == "Mercedes-Benz Certified" and d["warranty_months"] == 24
    assert d["availability"] == "InStock" and d["reserved"] is False
    assert d["dealer"]["name"] == "Hedin Automotive Sint-Niklaas"
    assert d["dealer"]["postcode"] == "9100"
    assert "(218) Achteruitrijcamera" in d["options"]
    assert d["heat_pump"] is False and d["tow_hitch"] is False and d["camera_360"] is False
    assert d["carpass_url"].startswith("https://public.car-pass.be/")


def test_flags():
    f = parse.option_flags(["(550) Trekhaak met ESP", "(501) 360°-camera", "(9B4) Warmtepomp"])
    assert f["tow_hitch"] and f["camera_360"] and f["heat_pump"]
    assert parse.option_flags(["(360) Iets anders"])["camera_360"] is False
    assert parse.option_flags(["(P54) GUARD 360°-voertuigbeveiliging"])["camera_360"] is False
    assert parse.option_flags(["(P47) Parkeerpakket met 360° camera"])["camera_360"]
    assert parse.option_flags(["(583) Warmtepomp"])["heat_pump"]
    assert parse.option_flags(["(840) Warmtewerend, donkergetint glas"])["heat_pump"] is False


def test_geo():
    berlaar = geo.lookup("2590")
    assert berlaar[0] == "Berlaar"
    sn = geo.lookup("9100")
    km = geo.haversine_km(berlaar[1], berlaar[2], sn[1], sn[2])
    assert 30 < km < 40
    assert geo.lookup("0000") is None


def test_dealer_from_detail():
    ds = dealers()
    d = parse.dealer_from_detail({"name": "Hedin Automotive Sint-Niklaas", "postcode": "9100"}, ds)
    assert d["name"] == "Hedin Automotive Sint-Niklaas"
    new = parse.dealer_from_detail(
        {"name": "Nieuw", "address": "Straat 1 - 2590 Berlaar", "postcode": "2590", "city": "Berlaar"}, ds
    )
    assert new["import_id"] is None and new["street"] == "Straat 1" and new["city"] == "Berlaar"
    assert parse.dealer_from_detail({}, ds) is None


def test_flags_from_option_codes():
    # codes win even when the text is unfamiliar (other language, dealer wording)
    f = parse.option_flags(["(583) Pompe à chaleur", "(550) Anhängevorrichtung", "(P47) Parking Package"])
    assert f["heat_pump"] and f["heat_pump_source"] == "code"
    assert f["tow_hitch"] and f["tow_hitch_source"] == "code"
    assert f["camera_360"] and f["camera_360_source"] == "code"
    assert f["camera_360_evidence"] == ["(P47) Parking Package"]


def test_flags_text_fallback_and_absent():
    f = parse.option_flags(["(XYZ) Warmtepomp", "(P54) GUARD 360° vehicle protection", "(810) Burmester 3D surround sound"])
    assert f["heat_pump"] and f["heat_pump_source"] == "text"
    assert f["camera_360"] is False and f["camera_360_source"] is None
    assert f["tow_hitch"] is False and f["tow_hitch_evidence"] == []
