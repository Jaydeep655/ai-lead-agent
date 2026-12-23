"""Fictional businesses with small homepages: the offline demo, and labelled cases for the tests."""
from datetime import date

from .site import read_signals
from .sources import Lead

TODAY = date(2026, 12, 1)
FILL = "We are a friendly dental practice serving families across the city with experienced staff and clear prices. " * 3
MOBILE = '<meta name="viewport" content="width=device-width">'
DESC = '<meta name="description" content="A friendly local practice with clear prices and evening hours.">'


def _html(head, body):
    return f"<html><head><title>Home</title>{head}</head><body><p>{FILL}</p>{body}</body></html>"


# name, website, phone, homepage, expected signals
ROWS = [
    ("Millbrook Dental Studio", "https://millbrook.example", "+44 113 496 0101",
     _html(MOBILE + DESC, "<a href='mailto:info@millbrook.example'>Email us</a> Call us to visit. © 2026"),
     {"no online booking"}),
    ("Harbour Lane Dental", "", "+44 113 496 0102", "", {"no website listed"}),
    ("Oak & Ivy Dental Care", "https://oakivy.example", "+44 113 496 0103",
     _html(MOBILE + DESC, "<a href='/book-online'>Book online</a> © 2026"), set()),
    ("Station Road Dentists", "http://stationroad.example", "+44 113 496 0104",
     _html("", "reception@stationroad.example Copyright 2016"),
     {"not secure", "not mobile ready", "no online booking", "weak search setup", "looks outdated"}),
    ("Greenfield Smiles", "https://greenfield.example", "",
     _html(DESC, "Request an appointment today. © 2019-2025"), {"not mobile ready"}),
    ("Parkside Dental Rooms", "https://parkside.example", "+44 113 496 0106",
     _html(MOBILE, "Ring reception for a visit. hello@parkside.example © 2021"),
     {"no online booking", "weak search setup", "looks outdated"}),
    ("Kiln Street Dental", "https://kilnstreet.example", "",
     f"<html><head>{MOBILE}</head><body><div id='root'></div><script>app()</script></body></html>", set()),
    ("Beacon Hill Dentistry", "", "", "", {"no website listed"}),
]


def load() -> list[Lead]:
    leads = []
    for i, (name, site, phone, html, _) in enumerate(ROWS):
        lead = Lead(id=f"sample{i}", name=name, category="dentist", city="Sample city", website=site, phone=phone)
        if site:
            lead.site_status, lead.signals, lead.email = read_signals(html, site, "dentist", TODAY, name)
        else:
            lead.site_status = "not listed"
            lead.signals = {"no website listed": "No website is listed for this business on OpenStreetMap."}
        leads.append(lead)
    return leads
