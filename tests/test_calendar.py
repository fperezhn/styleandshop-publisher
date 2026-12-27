from publisher.calendar import Calendar, render_caption, validate, wa_link


def test_whatsapp_link_prefills_code():
    assert wa_link("50494819120", "SS12") == \
        "https://wa.me/50494819120?text=Hola%2C%20me%20interesa%20el%20c%C3%B3digo%20SS12"
    assert wa_link("50494819120") == "https://wa.me/50494819120"


def test_caption_per_platform(tmp_calendar):
    cal = Calendar.load(tmp_calendar)
    single = cal.posts[1]
    fb = render_caption(single, "facebook", cal.hashtags, "50494819120")
    ig = render_caption(single, "instagram", cal.hashtags, "50494819120")
    assert "https://wa.me/50494819120?text=" in fb and fb.endswith("#StyleAndShopHN")
    assert "enlace en la bio" in ig and "wa.me" not in ig
    carousel = render_caption(cal.posts[0], "facebook", "", "50494819120")
    assert "https://wa.me/50494819120\n" in carousel + "\n"  # several codes: plain link


def test_sold_items_come_out(tmp_calendar):
    cal = Calendar.load(tmp_calendar)
    cal.sold = {"SS01"}
    names = [p.name for p in cal.feed_for(cal.posts[0], "instagram")]
    assert names == ["00_portada.jpg", "02_SS02.jpg"]
    assert cal.is_sold_out(cal.posts[1])


def test_validate_ok_and_catches_wrong_size(tmp_calendar):
    cal = Calendar.load(tmp_calendar)
    assert validate(cal) == []
    from PIL import Image
    Image.new("RGB", (1080, 1080)).save(cal.posts[0].feed[1], "JPEG")
    assert any("expected 4:5" in p for p in validate(cal))


def test_stamping_real_images():
    from pathlib import Path
    from PIL import Image
    from publisher.calendar import Calendar
    from publisher.stamp import find_button, find_tiles, stamp_feed, stamp_story
    cal = Calendar.load(Path(__file__).resolve().parent.parent / "calendar" / "posts.yaml")
    for post in cal.posts:
        for img in post.feed:
            out = stamp_feed(img, post.codes)
            if "portada" in img.name:
                assert out != img, f"{img}: tiles not labelled"
                assert len(find_tiles(Image.open(img))) == min(6, len(post.codes))
            with Image.open(out) as im:
                assert im.size == (1080, 1350)
        for img in post.stories:
            if post.codes:
                assert find_button(Image.open(img)) is not None, img
            out = stamp_story(img, "WhatsApp +504 9481-9120", post.codes)
            with Image.open(out) as im:
                assert im.size == (1080, 1920) and im.format == "JPEG"
