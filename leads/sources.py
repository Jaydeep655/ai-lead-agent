"""Find local businesses in OpenStreetMap: Overpass first, Nominatim as a backup."""
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field

UA = {"User-Agent": "local-lead-agent/1.0"}
OVERPASS = ["https://lz4.overpass-api.de/api/interpreter", "https://overpass-api.de/api/interpreter"]
NOMINATIM = "https://nominatim.openstreetmap.org/search"

# category -> (OpenStreetMap tag, search word for the backup source, does online booking matter?,
#              words that show a page really belongs to this kind of business)
CATEGORIES = {
    "dentist": ("amenity", "dentist", "dentist", True, "dent|teeth|orthodon"),
    "clinic": ("amenity", "clinic", "clinic", True, "clinic|health|medical|doctor|patient"),
    "gym": ("leisure", "fitness_centre", "fitness centre", True, "gym|fitness|training|workout"),
    "hair salon": ("shop", "hairdresser", "hairdresser", True, "hair|salon|barber"),
    "beauty salon": ("shop", "beauty", "beauty salon", True, "beauty|salon|nail|skin|spa"),
    "restaurant": ("amenity", "restaurant", "restaurant", True, "restaurant|menu|food|dining|cuisine"),
    "cafe": ("amenity", "cafe", "cafe", False, "cafe|café|coffee|menu|food"),
    "hotel": ("tourism", "hotel", "hotel", True, "hotel|room|stay|guest"),
    "estate agent": ("office", "estate_agent", "estate agent", False, "estate|propert|letting|home"),
    "car repair": ("shop", "car_repair", "car repair", True, "car|vehicle|garage|motor|auto"),
}


class SourceError(RuntimeError):
    """A message that is safe to show to the user."""


@dataclass
class Lead:
    id: str
    name: str
    category: str
    city: str
    website: str = ""
    phone: str = ""
    email: str = ""
    address: str = ""
    osm_url: str = ""
    site_status: str = "not checked"  # ok, not listed, social page only, down, unreachable, disallowed, script only, not theirs
    signals: dict = field(default_factory=dict)  # signal name -> evidence sentence
    score: int = 0
    reasons: list = field(default_factory=list)

    def to_dict(self):
        return asdict(self)


def _get(url, data=None, timeout=15):
    req = urllib.request.Request(url, data=data, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read(8_000_000))


def geocode(city: str) -> tuple[float, float, str]:
    query = urllib.parse.urlencode({"q": city, "format": "jsonv2", "limit": 1, "featureType": "settlement"})
    try:
        hits = _get(f"{NOMINATIM}?{query}")
    except Exception as e:
        raise SourceError("The map service did not answer. Try again in a minute, or use the sample data.") from e
    if not hits:
        raise SourceError(f"No place called '{city}' was found. Check the spelling or add the country.")
    return float(hits[0]["lat"]), float(hits[0]["lon"]), hits[0]["display_name"]


def _lead(tags: dict, kind: str, oid, category: str, city: str) -> Lead:
    def pick(key):
        return (tags.get(key) or tags.get(f"contact:{key}") or "").split(";")[0].strip()

    site = pick("website") or pick("url")
    if site and "://" not in site:
        site = "http://" + site
    address = " ".join(tags[k] for k in ("addr:housenumber", "addr:street") if tags.get(k))
    return Lead(id=f"{kind[0]}{oid}", name=tags["name"].strip(), category=category, city=city, website=site,
                phone=pick("phone") or pick("mobile"), email=pick("email"), address=address,
                osm_url=f"https://www.openstreetmap.org/{kind}/{oid}")


def _overpass(lat, lon, category, city, radius):
    key, value, *_ = CATEGORIES[category]
    ql = (f'[out:json][timeout:8];nwr["{key}"="{value}"]["name"](around:{int(radius)},{lat:.5f},{lon:.5f});'
          "out tags 400;")
    body = urllib.parse.urlencode({"data": ql}).encode()
    pool = ThreadPoolExecutor(len(OVERPASS))  # ask both servers at once and use the first good answer
    try:
        for job in as_completed([pool.submit(_get, url, body, 9) for url in OVERPASS], timeout=10):
            if job.exception() or job.result().get("remark"):  # a remark means a timeout with a partial list
                continue
            return [(e["tags"], e["type"], e["id"]) for e in job.result()["elements"]]
    except TimeoutError:
        pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return None


def _nominatim(category, city):
    word = CATEGORIES[category][2]
    query = urllib.parse.urlencode({"q": f"{word} in {city}", "format": "jsonv2", "limit": 40, "extratags": 1})
    time.sleep(1)  # the service allows one request a second
    rows = _get(f"{NOMINATIM}?{query}")
    return [({**(r.get("extratags") or {}), "name": r["name"]}, r["osm_type"], r["osm_id"])
            for r in rows if r.get("name")]


_recent: dict = {}  # (category, city, radius) -> (time, rows, source); eases the load on the free map servers


def _rows(category: str, city: str, radius: int):
    key = (category, city.strip().lower(), radius)
    if key in _recent and time.time() - _recent[key][0] < 3600:
        return _recent[key][1:]
    lat, lon, _ = geocode(city)
    rows, source = _overpass(lat, lon, category, city, radius), "Overpass"
    if rows is None:
        source = "Nominatim (backup, up to 40 results)"
        try:
            rows = _nominatim(category, city)
        except Exception as e:
            raise SourceError("Both map services are busy. Try again in a minute, or use the sample data.") from e
    if len(_recent) > 100:
        _recent.clear()
    _recent[key] = (time.time(), rows, source)
    return rows, source


def search(category: str, city: str, radius: int = 8000, skip_chains: bool = True) -> tuple[list[Lead], str]:
    """Return (leads, source name). Chains are skipped because a branch rarely buys its own website."""
    if category not in CATEGORIES:
        raise SourceError(f"Unknown business type. Choose one of: {', '.join(CATEGORIES)}.")
    rows, source = _rows(category, city, radius)
    leads, seen = [], set()
    for tags, kind, oid in rows:
        name = tags.get("name", "").strip()
        if not name or name.lower() in seen:
            continue
        if skip_chains and (tags.get("brand") or tags.get("brand:wikidata")):
            continue
        seen.add(name.lower())
        leads.append(_lead(tags, kind, oid, category, city))
    return leads, source
