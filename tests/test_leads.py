import json
import socket
from types import SimpleNamespace as NS

import pytest

from leads import agent, sample, score, site, sources
from leads.agent import Desk
from leads.sources import Lead


@pytest.fixture(autouse=True)
def no_saved_searches():
    sources._recent.clear()


@pytest.mark.parametrize("row", sample.ROWS, ids=lambda r: r[0])
def test_signals_match_labels(row):
    lead = next(x for x in sample.load() if x.name == row[0])
    assert set(lead.signals) == row[4]


def test_script_only_site_is_not_judged():
    lead = next(x for x in sample.load() if x.name == "Kiln Street Dental")
    assert lead.site_status == "script only" and score.score(lead, "website").score == 0


@pytest.mark.parametrize("body, theirs", [
    ("Horsforth news " + "Best online casino sites. " * 20 + "dentist", False),
    ("Custom tattoo designs by our artists. " * 10, False),
    ("Gentle dental care for all ages. " * 10, True), ("Welcome to Rothwell village. " * 10, True)])
def test_resold_domains_are_not_judged(body, theirs):
    status, signals, _ = site.read_signals(f"<p>{body}</p>", "http://a.example", "dentist", name="Rothwell Dental")
    assert (status == "ok") == theirs and bool(signals) == theirs


@pytest.mark.parametrize("link, booking", [("dental-appointment.html", True), ("/order-now-jassi.html", True),
                                           ("/plugins/order-hours/style.css", False), ("https://allensbooks.example/", False)])
def test_booking_links(link, booking):
    page = f"<p>{'Fresh food daily. ' * 20}</p><a href='{link}'>Go</a>"
    assert ("no online booking" not in site.read_signals(page, "https://a.example", "restaurant")[1]) == booking


def test_missing_domain_is_a_signal(monkeypatch):
    def gone(*a, **k):
        raise socket.gaierror(socket.EAI_NONAME, "unknown name")
    monkeypatch.setattr(socket, "getaddrinfo", gone)
    lead = site.inspect(Lead(id="1", name="A", category="cafe", city="Leeds", website="http://gone.example"))
    assert lead.site_status == "down" and score.score(lead, "website").score == 70


def test_only_general_business_emails_are_kept():
    page = "<p>" + "word " * 80 + "jane.smith@shop.example info@shop.example</p>"
    assert site.read_signals(page, "https://shop.example", "cafe")[2] == "info@shop.example"
    assert site.read_signals(page.replace("info@shop.example", ""), "https://shop.example", "cafe")[2] == ""


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.5", "169.254.169.254", "192.168.1.1", "::1"])
def test_private_addresses_are_refused(monkeypatch, ip):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", (ip, 80))])
    with pytest.raises(site.Blocked):
        site.fetch("http://looks-fine.example/")


@pytest.mark.parametrize("url", ["file:///etc/passwd", "http://a.example:8080/", "http://user:pw@a.example/"])
def test_unusual_urls_are_refused(url):
    with pytest.raises(site.Blocked):
        site.fetch(url)


def test_redirect_to_private_address_is_refused(monkeypatch):
    def fake(url, deadline):
        if "inside" in url:
            site.public_ip("127.0.0.1", 80)
        return 302, {"Location": "http://inside.example/"}, b""
    monkeypatch.setattr(site, "_request", fake)
    with pytest.raises(site.Blocked):
        site.fetch("http://a.example/")


def test_ranking_filters_and_order():
    top = score.rank(sample.load(), "booking app", ["no online booking"])
    assert [x.name for x in top] == ["Station Road Dentists", "Parkside Dental Rooms", "Millbrook Dental Studio"]
    assert all(x.score == min(100, sum(p for _, p, _ in x.reasons)) for x in top)


def test_csv_is_safe_for_spreadsheets():
    lead = Lead(id="1", name='=HYPERLINK("http://x")', category="cafe", city="Leeds", phone="+44 113 496 0101")
    text = score.to_csv([lead], {})
    assert "'=HYPERLINK" in text and ",+44 113 496 0101," in text


def test_duplicates_and_chains_are_skipped(monkeypatch):
    rows = [({"name": "A", "website": "a.example"}, "node", 1), ({"name": "a"}, "way", 2),
            ({"name": "Big", "brand": "Big"}, "node", 3)]
    monkeypatch.setattr(sources, "geocode", lambda c: (1.0, 1.0, c))
    monkeypatch.setattr(sources, "_overpass", lambda *a: rows)
    leads, _ = sources.search("cafe", "Leeds")
    assert [(x.name, x.website) for x in leads] == [("A", "http://a.example")]


def test_backup_source_is_used(monkeypatch):
    monkeypatch.setattr(sources, "geocode", lambda c: (1.0, 1.0, c))
    monkeypatch.setattr(sources, "_overpass", lambda *a: None)
    monkeypatch.setattr(sources, "_nominatim", lambda *a: [({"name": "B"}, "node", 9)])
    assert "Nominatim" in sources.search("cafe", "Leeds")[1]


def test_slow_server_does_not_block_the_fast_one(monkeypatch):
    def fake(url, data=None, timeout=15):
        if url == sources.OVERPASS[0]:
            raise OSError("busy")
        return {"elements": [{"tags": {"name": "C"}, "type": "node", "id": 5}]}
    monkeypatch.setattr(sources, "_get", fake)
    assert sources._overpass(1.0, 1.0, "cafe", "Leeds", 8000) == [({"name": "C"}, "node", 5)]


def test_repeat_search_uses_saved_rows(monkeypatch):
    calls = []
    monkeypatch.setattr(sources, "geocode", lambda c: calls.append(c) or (1.0, 1.0, c))
    monkeypatch.setattr(sources, "_overpass", lambda *a: [({"name": "D"}, "node", 1)])
    first, second = sources.search("cafe", "Leeds")[0], sources.search("cafe", "leeds ")[0]
    assert len(calls) == 1 and first[0] is not second[0]


class FakeLLM:
    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, messages, **_):
        self.seen.append([dict(m) for m in messages])
        r = self.replies.pop(0)
        calls = None if isinstance(r, str) else [
            NS(id="c1", function=NS(name=r[0], arguments=r[1] if isinstance(r[1], str) else json.dumps(r[1])))]
        return NS(choices=[NS(message=NS(content=r if isinstance(r, str) else "", tool_calls=calls))])


def test_agent_runs_the_whole_search():
    llm = FakeLLM(("find_businesses", {"category": "dentist", "city": "Leeds"}), ("inspect_websites", {}),
                  ("rank_leads", {"service": "booking app", "required_signals": ["no online booking"]}), "Done.")
    desk = Desk(use_sample=True)
    result = agent.run("dentists without booking", desk, llm)
    assert "3 made the shortlist" in result.reply and len(result.trace) == 3 and len(desk.ranked) == 3


def test_bad_tool_calls_become_errors_not_crashes():
    llm = FakeLLM(("rank_leads", {"service": "website"}), ("find_businesses", "{oops"), ("call", {}),
                  ("find_businesses", {"nope": 1}), "Stopped.")
    trace = agent.run("x", Desk(use_sample=True), llm).trace
    assert all("error" in step["result"] for step in trace)


def _lead():
    return score.score(next(x for x in sample.load() if x.name.startswith("Parkside")), "booking app")


GOOD = ("Subject: Online booking for Parkside Dental Rooms\n\nHello, I couldn't find a way to book online from your "
        "homepage. We build booking apps for local businesses. Would a short call be useful?")


def test_good_draft_passes_and_gets_an_opt_out():
    text, note = agent.write_email(_lead(), "booking app", "Sam", "Acme", FakeLLM(GOOD))
    assert "passed" in note and text.endswith(agent.OPT_OUT)


@pytest.mark.parametrize("bad", ["We have helped 40 clinics.", "Visit www.acme.example today.",
                                 "You are losing patients.", "You don't have a website.",
                                 "We are a small software company in Sample city."])
def test_unsupported_claims_fall_back_to_the_template(bad):
    text, note = agent.write_email(_lead(), "booking app", "Sam", "Acme", FakeLLM(GOOD + bad, GOOD + bad))
    assert note.startswith("Template used") and bad not in text


def test_templates_pass_the_same_checks():
    for service in score.POINTS:
        for lead in score.rank(sample.load(), service):
            body = agent.template_email(lead, service, "Sam", "Acme")
            assert agent.problems(body.replace(agent.OPT_OUT, ""), lead) == []
