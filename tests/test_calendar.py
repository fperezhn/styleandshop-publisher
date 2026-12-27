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


def test_story_text_is_printed(tmp_calendar):
    from PIL import Image
    from publisher.stamp import stamp_story
    cal = Calendar.load(tmp_calendar)
    src = cal.posts[0].stories[0]
    out = stamp_story(src, "WhatsApp +504 9481-9120 · wa.me/50494819120")
    assert out != src and out.name == src.name
    with Image.open(out) as im:
        assert im.size == (1080, 1920) and im.format == "JPEG"
        assert im.getpixel((540, int(1920 * 0.925)))[0] < 250  # pill drawn over white
    assert stamp_story(src, "") == src
