# mercedes-certified-mcp

[![ci](https://img.shields.io/github/actions/workflow/status/gjoris/mercedes-certified-mcp/ci.yml?branch=main&label=ci)](https://github.com/gjoris/mercedes-certified-mcp/actions/workflows/ci.yml?query=branch%3Amain)
[![live check](https://img.shields.io/github/actions/workflow/status/gjoris/mercedes-certified-mcp/live-check.yml?branch=main&label=live%20check)](https://github.com/gjoris/mercedes-certified-mcp/actions/workflows/live-check.yml)
[![coverage](https://img.shields.io/badge/coverage-100%25-brightgreen)](https://github.com/gjoris/mercedes-certified-mcp/actions/workflows/ci.yml?query=branch%3Amain)
[![release](https://img.shields.io/github/v/release/gjoris/mercedes-certified-mcp)](https://github.com/gjoris/mercedes-certified-mcp/releases/latest)
[![python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Fgjoris%2Fmercedes-certified-mcp%2Fmain%2Fpyproject.toml)](https://github.com/gjoris/mercedes-certified-mcp/blob/main/pyproject.toml)
[![license](https://img.shields.io/github/license/gjoris/mercedes-certified-mcp)](https://github.com/gjoris/mercedes-certified-mcp/blob/main/LICENSE)

A read-only [MCP](https://modelcontextprotocol.io) server (stdio) for the used-car stock of
**Mercedes-Benz Certified Belgium** — <https://certified.cars.mercedes-benz.be>, the official
Mercedes-Benz approved-used programme (formerly "Nearly New Car").

It reads the public, server-rendered HTML of the site. No login, no JavaScript, no browser.

## Tools

| Tool | What it does |
|------|--------------|
| `search_cars` | Filter by `model`, `fuel`, `price_min`/`price_max`, `year_min`, `km_max`, and `postcode` + `radius_km`. Returns price, year, km, power, battery State of Health, programme (Certified/Used), dealer and `distance_km`. |
| `get_car` | One car by id or URL: specs, first registration, WLTP range, full option list, flags `heat_pump`, `tow_hitch`, `camera_360` (each with the option lines that triggered it), warranty programme/months, Car-Pass link, dealer, and a best-effort `reserved` flag. |
| `list_dealers` | All Certified dealers with address, phone and approximate coordinates; optional `postcode` + `radius_km`. |

Fuel values: `elektrisch`, `benzine`, `diesel`, `hybride benzine`, `hybride diesel`.

## Install

Requires [uv](https://docs.astral.sh/uv/) and Python ≥ 3.12.

```bash
git clone https://github.com/gjoris/mercedes-certified-mcp
cd mercedes-certified-mcp
uv sync
claude mcp add --scope user mercedes-certified -- uv run --directory "$PWD" --quiet mercedes-certified-mcp
```

Or install a release as a tool, without cloning:

```bash
uv tool install git+https://github.com/gjoris/mercedes-certified-mcp@v1.0.0
claude mcp add --scope user mercedes-certified -- mercedes-certified-mcp
```

Any other MCP client: run `uv run --directory /path/to/mercedes-certified-mcp mercedes-certified-mcp` as a stdio server.

## Example

> Electric Mercedes cars within 50 km of postcode 2590 (Berlaar)

```json
{"name": "search_cars", "arguments": {"fuel": "elektrisch", "postcode": "2590", "radius_km": 50}}
```

## How it works

- **Stock**: `/cgi/voertuigen.cgi?site=mbcc&perpage=3000[&brandstof=E][&model=EQB]` returns
  the whole (filtered) stock on one page; cards are parsed. Price, year, km, free-text model
  and distance are filtered locally.
- **Details**: `/mercedes-benz/<any>/<any>/occ<ID>` (the slug is ignored by the site); specs,
  options, prices and dealer box are parsed, plus the schema.org `Car` JSON-LD.
- **Dealers**: the JSON file the site's own dealer locator uses
  (`/css/certified-cars-belgie/dumper_dealers.json`).
- **Distance**: the site's radius filter needs browser geolocation, so distance is computed
  here: straight-line (haversine) between postcode centroids from a bundled
  [GeoNames](https://www.geonames.org/) table. Cards only show a label like
  `Hedin Certified (Sint-Niklaas)`; that is matched to a dealer record by city/brand words.

## Politeness and safety

- One request at a time, at least 1.2 s apart (`MBCC_MIN_INTERVAL_S`), responses cached for
  30 minutes (`MBCC_CACHE_TTL_S`).
- A generic browser User-Agent, no personal data, no cookies, no forms submitted.
- Downloaded content is treated as untrusted: it is only parsed, never executed.

## Fragile points

- **HTML scraping**: CSS classes (`c-overview__item`, `c-table__row`, `c-options__item`,
  `#prijs_mbcc`, …) can change with any site redesign.
- **Dealer matching** depends on the card label `Brand (City)` resembling the dealer record.
  Labels that do not match are resolved from the dealer box of one of their detail pages
  (max. 10 lookups per search, cached); only if that fails too does a car get
  `dealer: null`, counted in `unmatched_dealer_labels` and excluded from radius searches.
- **Distances** are postcode centroids, straight line — not driving distance; a dealer near a
  postcode border may be a few km off.
- **Equipment flags** use Mercedes option codes first (`583` heat pump, `550` tow hitch,
  `501`/`P47` 360° camera; verified across models on 2026-12-28) and option text as fallback;
  `<flag>_source` says which. Some cars list very few options; `false` means "not listed",
  not "absent".
- **Reserved**: the site shows no reserved label. `reserved` is derived from the JSON-LD
  `availability` and any "gereserveerd/verkocht" text; in practice reserved/sold cars simply
  disappear (`get_car` then reports "not found"). The "Reserveer nu" button is a third-party
  widget for *online reservation* and is not interpreted.
- A known model (`EQB`, `GLC`, `C-Klasse`/`C`, …) and the fuel are filtered by the site
  itself, so only that part of the stock is downloaded. Free-text `model` values and a
  search without fuel or known model still fetch the whole catalogue (~11 MB, a few
  seconds). A model the site adds later is matched as free text until it is added to
  `SITE_MODELS`.
- `www.mercedes-benz.be` used-car search (403 for non-browser clients) is out of scope.

## Development

```bash
uv run pytest                      # offline unit + BDD tests, enforces 100% line and branch coverage
uv run python scripts/smoke_stdio.py   # live demo over stdio: EVs near Berlaar (hits the site)
uv run python scripts/live_check.py    # live invariants over stdio (hits the site)
```

The `live-check` workflow runs `scripts/live_check.py` every Monday and on manual dispatch.
It checks invariants rather than fixed data (cars found, parsed cards match the site's
own counter, every car has a dealer, a detail page has price/options/dealer), so a failed
run means the site changed. GitHub disables scheduled workflows after 60 days without
repository activity; re-enable it in the Actions tab if that happens.

## Contributing and releases

See [CONTRIBUTING.md](CONTRIBUTING.md) for the test-first workflow, commit style and the
release process (tag `vX.Y.Z` → GitHub release with wheel and sdist).

## Licence and data

Code: MIT. Postcode coordinates: © [GeoNames](https://www.geonames.org/), CC BY 4.0.
Vehicle data belongs to Mercedes-Benz Belgium Luxembourg and its dealers; this project is not
affiliated with Mercedes-Benz.
