"""Geocoding: a UK postcode or a place name turned into coordinates, for the Search page.

Proxied to postcodes.io (free, open data: ONS Postcode Directory and OS Open Names, no key needed) so the
browser only ever talks to this API. Three kinds of query:
  * a full postcode   "SW1A 1AA"  -> /postcodes/{postcode}
  * a postcode district "SW1A"    -> /outcodes/{outcode}   (centre of the district)
  * anything else      "Leeds"    -> /places?q=            (cities, towns, villages, suburbs...)
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Query

router = APIRouter(tags=["search"])
BASE = "https://api.postcodes.io"
FULL_POSTCODE = re.compile(r"^[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}$")
OUTCODE = re.compile(r"^[A-Z]{1,2}\d[A-Z\d]?$")
PLACE_ORDER = {"City": 0, "Town": 1, "Suburban Area": 2, "Village": 3, "Hamlet": 4}
IN_GB = lambda lat, lon: lat is not None and lon is not None and 49 <= lat <= 61 and -8.7 <= lon <= 2


def _get(path: str):
    try:
        with urllib.request.urlopen(f"{BASE}{path}", timeout=6) as r:
            return json.load(r).get("result")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise HTTPException(502, f"postcodes.io answered {e.code}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise HTTPException(502, "postcodes.io could not be reached") from e


@lru_cache(maxsize=2048)
def lookup(q: str) -> tuple:
    up = q.upper()
    if FULL_POSTCODE.match(up):
        r = _get("/postcodes/" + urllib.parse.quote(up))
        hits = [] if not r else [(r["postcode"], r["latitude"], r["longitude"], r.get("admin_district") or "postcode")]
    elif OUTCODE.match(up):
        r = _get("/outcodes/" + urllib.parse.quote(up))
        hits = [] if not r else [(r["outcode"], r["latitude"], r["longitude"],
                                  "postcode district, " + ", ".join((r.get("admin_district") or [])[:2]))]
    else:
        r = _get("/places?" + urllib.parse.urlencode({"q": q, "limit": 20})) or []
        r = sorted(r, key=lambda p: PLACE_ORDER.get(p.get("local_type"), 9))
        hits = [(p["name_1"], p["latitude"], p["longitude"],
                 ", ".join(x for x in (p.get("local_type"), p.get("district_borough") or p.get("county_unitary"),
                                       p.get("region")) if x))
                for p in r]
    return tuple((n, round(la, 5), round(lo, 5), d) for n, la, lo, d in hits if IN_GB(la, lo))[:8]


@router.get("/geocode")
def geocode(q: str = Query(..., min_length=2, max_length=60)):
    """Up to 8 matches, best first: [{name, detail, lat, lon}]. Empty list if nothing matches in GB."""
    q = " ".join(q.split())
    if not re.fullmatch(r"[\w\s,.'()-]+", q):
        raise HTTPException(422, "letters, digits, spaces and , . ' ( ) - only")
    return [{"name": n, "lat": la, "lon": lo, "detail": d} for n, la, lo, d in lookup(q)]
