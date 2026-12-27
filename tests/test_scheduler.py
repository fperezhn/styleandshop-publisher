from datetime import datetime

from publisher.calendar import Calendar
from publisher.graph import GraphError
from publisher.media_host import DryRunMediaHost
from publisher.scheduler import run_due
from publisher.state import State


class FakeFB:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail
    def post_multi_photo(self, paths, caption):
        if self.fail:
            raise GraphError("boom", code=100)
        self.calls.append(("feed", [p.name for p in paths], caption)); return "fb1"
    def post_story(self, path):
        self.calls.append(("story", path.name)); return "fbs1"


class FakeIG:
    def __init__(self):
        self.calls = []
    def post_carousel(self, urls, caption):
        self.calls.append(("feed", len(urls), caption)); return "ig1"
    def post_story(self, url):
        self.calls.append(("story", url)); return "igs1"


def run(cal, state, now, fb=None, ig=None):
    return run_due(cal, state, now=datetime.fromisoformat(now), fb=fb or FakeFB(), ig=ig or FakeIG(),
                   host=DryRunMediaHost(), whatsapp_number="50494819120")


def test_publishes_once_when_due(tmp_calendar, tmp_path):
    cal, state = Calendar.load(tmp_calendar), State(tmp_path / "s.json")
    fb, ig = FakeFB(), FakeIG()
    assert run(cal, state, "2026-12-28T11:59:00-06:00", fb, ig)["published"] == 0
    counts = run(cal, state, "2026-12-28T12:10:00-06:00", fb, ig)
    assert counts["published"] == 4  # fb feed, fb story, ig feed, ig story; unapproved post untouched
    assert fb.calls[0][1] == ["00_portada.jpg", "01_SS01.jpg", "02_SS02.jpg"]
    assert "wa.me" in fb.calls[0][2] and "enlace en la bio" in ig.calls[0][2]
    assert run(cal, state, "2026-12-28T12:20:00-06:00", fb, ig)["published"] == 0
    assert State(tmp_path / "s.json").done("carrusel", "ig_feed")


def test_late_posts_are_missed_not_posted(tmp_calendar, tmp_path):
    cal, state = Calendar.load(tmp_calendar), State(tmp_path / "s.json")
    fb = FakeFB()
    counts = run(cal, state, "2026-12-28T18:00:00-06:00", fb)
    assert counts["missed"] == 4 and fb.calls == []


def test_failures_retry_then_stop(tmp_calendar, tmp_path):
    cal, state = Calendar.load(tmp_calendar), State(tmp_path / "s.json")
    for i in range(5):
        run(cal, state, f"2026-12-28T12:0{i}:00-06:00", FakeFB(fail=True))
    e = state.entry("carrusel", "fb_feed")
    assert e["status"] == "failed" and e["attempts"] == 3


def test_sold_out_post_is_skipped(tmp_calendar, tmp_path):
    cal, state = Calendar.load(tmp_calendar), State(tmp_path / "s.json")
    cal.sold = {"SS01", "SS02"}
    counts = run(cal, state, "2026-12-28T12:05:00-06:00")
    assert counts["skipped"] == 4
