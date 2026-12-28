"""Live smoke test over stdio: tools/list, then EVs within 50 km of Berlaar (2590)."""

import asyncio
import json
import sys
import time

from mcp import Client
from mcp.client.stdio import StdioServerParameters


async def main() -> None:
    params = StdioServerParameters(command="uv", args=["run", "--quiet", "mercedes-certified-mcp"])
    async with Client(params, read_timeout_seconds=180) as client:
        tools = await client.list_tools()
        print("tools:", [t.name for t in tools.tools])
        t0 = time.time()
        res = await client.call_tool(
            "search_cars", {"fuel": "elektrisch", "postcode": "2590", "radius_km": 50, "limit": 500}
        )
        data = json.loads(res.content[0].text)
        print(f"search: {data['count']} EVs within 50 km of 2590 ({time.time() - t0:.1f}s), "
              f"unmatched={data.get('unmatched_dealer_labels', 0)}")
        for c in data["cars"]:
            d = c["dealer"] or {}
            print(f"  {c['distance_km']:5.1f} km  EUR {c['price_eur']:>7}  {c['year']}  {c['km']:>7} km  "
                  f"{c['title'][:40]:40}  {d.get('name')}")
        hit = [c for c in data["cars"] if "EQB 250 Business Line" in c["title"] and c["price_eur"] == 33990]
        print("EQB 250 Business Line @ 33990:", [(c["id"], c["dealer"]["name"]) for c in hit])
        if hit:
            det = await client.call_tool("get_car", {"car": hit[0]["id"]})
            d = json.loads(det.content[0].text)
            print("get_car:", {k: d[k] for k in ("version", "price_eur", "warranty_months", "heat_pump",
                                                  "tow_hitch", "camera_360", "reserved", "battery_soh_pct")})
        dl = await client.call_tool("list_dealers", {"postcode": "2590", "radius_km": 25})
        print("dealers <=25 km:", [(x["name"], x["distance_km"]) for x in json.loads(dl.content[0].text)["dealers"]])
        if not hit:
            sys.exit(1)


asyncio.run(main())
