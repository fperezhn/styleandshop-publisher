import json
from urllib.parse import parse_qs

import responses

from publisher.facebook import FacebookPage
from publisher.graph import Graph
from publisher.insights import metrics
from publisher.instagram import InstagramAccount

B = "https://graph.facebook.com/v24.0"


@responses.activate
def test_facebook_multi_photo(tmp_calendar):
    from publisher.calendar import Calendar
    cal = Calendar.load(tmp_calendar)
    ids = iter(["p1", "p2", "p3"])
    responses.add_callback(responses.POST, f"{B}/123/photos",
                           callback=lambda r: (200, {}, json.dumps({"id": next(ids)})))
    responses.add(responses.POST, f"{B}/123/feed", json={"id": "123_999"})
    responses.add(responses.GET, f"{B}/123", json={"access_token": "PAGE_TOKEN", "id": "123"})
    fb = FacebookPage(Graph("t", backoff=0), "123")
    assert fb.post_multi_photo(cal.posts[0].feed, "hola") == "123_999"
    assert all("access_token=PAGE_TOKEN" in c.request.url for c in responses.calls if c.request.method == "POST")
    body = parse_qs(responses.calls[-1].request.body)
    assert json.loads(body["attached_media[2]"][0]) == {"media_fbid": "p3"}
    assert b'name="published"' in responses.calls[1].request.body  # call 0 fetches the Page token


@responses.activate
def test_instagram_carousel():
    n = iter(range(10))
    responses.add_callback(responses.POST, f"{B}/ig/media",
                           callback=lambda r: (200, {}, json.dumps({"id": f"c{next(n)}"})))
    responses.add(responses.GET, f"{B}/c0", json={"status_code": "FINISHED"})
    responses.add(responses.GET, f"{B}/c1", json={"status_code": "FINISHED"})
    responses.add(responses.GET, f"{B}/c2", json={"status_code": "FINISHED"})
    responses.add(responses.POST, f"{B}/ig/media_publish", json={"id": "m1"})
    ig = InstagramAccount(Graph("t", backoff=0), "ig", poll_seconds=0)
    assert ig.post_carousel(["https://x/a.jpg", "https://x/b.jpg"], "hola") == "m1"
    bodies = [parse_qs(c.request.body or "") for c in responses.calls if c.request.method == "POST"]
    assert bodies[2]["media_type"] == ["CAROUSEL"] and bodies[2]["children"] == ["c0,c1"]


@responses.activate
def test_transient_error_is_retried():
    responses.add(responses.GET, f"{B}/x", json={"error": {"message": "busy", "code": 2}}, status=500)
    responses.add(responses.GET, f"{B}/x", json={"ok": 1})
    assert Graph("t", backoff=0).get("x") == {"ok": 1}


@responses.activate
def test_metrics_falls_back_one_by_one():
    responses.add(responses.GET, f"{B}/m/insights", json={"error": {"message": "bad metric", "code": 100}}, status=400)
    responses.add(responses.GET, f"{B}/m/insights", json={"data": [{"name": "reach", "values": [{"value": 50}]}]})
    responses.add(responses.GET, f"{B}/m/insights", json={"error": {"message": "bad metric", "code": 100}}, status=400)
    assert metrics(Graph("t", backoff=0), "m", ["reach", "views"]) == {"reach": 50}


@responses.activate
def test_instagram_publish_retries_when_media_not_ready(monkeypatch):
    import publisher.instagram as igmod
    monkeypatch.setattr(igmod.time, "sleep", lambda s: None)
    responses.add(responses.POST, f"{B}/ig/media", json={"id": "c9"})
    responses.add(responses.GET, f"{B}/c9", json={"status_code": "FINISHED"})
    responses.add(responses.POST, f"{B}/ig/media_publish",
                  json={"error": {"message": "Media ID is not available", "code": 9007}}, status=400)
    responses.add(responses.POST, f"{B}/ig/media_publish", json={"id": "m9"})
    ig = InstagramAccount(Graph("t", backoff=0), "ig", poll_seconds=0)
    assert ig.post_story("https://x/s.jpg") == "m9"
