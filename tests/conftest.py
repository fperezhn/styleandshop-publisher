import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def tmp_calendar(tmp_path):
    media = tmp_path / "media" / "p"
    media.mkdir(parents=True)
    for name in ["00_portada.jpg", "01_SS01.jpg", "02_SS02.jpg"]:
        Image.new("RGB", (1080, 1350), "white").save(media / name, "JPEG")
    Image.new("RGB", (1080, 1920), "white").save(media / "historia_00_portada.jpg", "JPEG")
    cal = tmp_path / "calendar"
    cal.mkdir()
    (cal / "posts.yaml").write_text("""
hashtags: "#StyleAndShopHN"
sold: []
posts:
  - id: carrusel
    at: "2026-12-28T12:00:00-06:00"
    approved: true
    title: Carrusel prueba
    codes: [SS01, SS02]
    caption: |
      Desliza 👉
      Escríbenos con el código: [ENLACE]
    feed: [media/p/00_portada.jpg, media/p/01_SS01.jpg, media/p/02_SS02.jpg]
    stories: [media/p/historia_00_portada.jpg]
  - id: producto
    at: "2026-12-28T19:00:00-06:00"
    approved: false
    title: Producto
    codes: [SS01]
    caption: "Código SS01: [ENLACE]"
    feed: [media/p/01_SS01.jpg]
""", encoding="utf-8")
    return cal / "posts.yaml"
