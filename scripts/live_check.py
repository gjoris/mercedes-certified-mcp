"""Live check against the real site, over stdio.

Asserts invariants instead of fixed data, so it keeps passing as the stock changes
and fails when the site's HTML changes under the parsers. Exit code 1 on failure.
"""

import asyncio
import json
import sys

from mcp import Client
from mcp.client.stdio import StdioServerParameters

EXPECTED_TOOLS = {"search_cars", "get_car", "list_dealers"}


def check_search(res: dict) -> list[str]:
    errors = []
    if res.get("count", 0) <= 0:
        errors.append("search_cars returned no electric cars")
    site, parsed = res.get("site_total"), res.get("parsed_total")
    if site is None:
        errors.append("site result counter (update-num) not found")
    elif parsed is None or abs(site - parsed) > 2:
        errors.append(f"parsed {parsed} cards but the site reports {site}")
    if res.get("unmatched_dealer_labels"):
        errors.append(f"{res['unmatched_dealer_labels']} cars without a resolvable dealer")
    for c in res.get("cars", []):
        missing = [k for k in ("id", "title", "price_eur", "year", "km", "fuel") if c.get(k) in (None, "")]
        if missing:
            errors.append(f"car {c.get('id')}: missing {missing}")
            break
    return errors


def check_detail(d: dict) -> list[str]:
    errors = []
    for k in ("model", "version", "price_eur", "first_registration", "program"):
        if not d.get(k):
            errors.append(f"get_car {d.get('id')}: missing {k}")
    if not d.get("options"):
        errors.append(f"get_car {d.get('id')}: no options parsed")
    if not (d.get("dealer") or {}).get("postcode"):
        errors.append(f"get_car {d.get('id')}: no dealer postcode")
    return errors


async def main() -> int:
    params = StdioServerParameters(command="uv", args=["run", "--quiet", "mercedes-certified-mcp"])
    errors: list[str] = []
    async with Client(params, read_timeout_seconds=180) as client:
        tools = {t.name for t in (await client.list_tools()).tools}
        if tools != EXPECTED_TOOLS:
            errors.append(f"tools/list returned {sorted(tools)}")
        res = json.loads((await client.call_tool("search_cars", {"fuel": "elektrisch", "limit": 500})).content[0].text)
        errors += check_search(res)
        print(f"search: {res.get('count')} electric cars, site {res.get('site_total')}, parsed {res.get('parsed_total')}")
        cars = [c for c in res.get("cars", []) if c.get("price_eur")]
        # a car can sell between list and detail fetch; try a few
        for c in cars[:3]:
            det = await client.call_tool("get_car", {"car": c["id"]})
            if det.is_error:
                continue
            d = json.loads(det.content[0].text)
            errors += check_detail(d)
            print(f"get_car {d['id']}: {d.get('version')}, {len(d.get('options', []))} options")
            break
        else:
            errors.append("get_car failed for every sampled car")
        dl = json.loads((await client.call_tool("list_dealers", {})).content[0].text)
        if dl.get("count", 0) < 20 or any(d.get("lat") is None for d in dl["dealers"]):
            errors.append(f"list_dealers: {dl.get('count')} dealers or missing coordinates")
        print(f"list_dealers: {dl.get('count')} dealers")
    for e in errors:
        print(f"FAIL: {e}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
