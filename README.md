# Style & Shop publisher

Publishes Style & Shop's Facebook and Instagram posts on schedule through Meta's official Graph API, and writes a weekly results report. No third-party social media tools.

## How it works

- **`calendar/posts.yaml`** is the content calendar: time (Honduras), caption, images, product codes and `approved`. Nothing goes out until `approved: true`.
- **Publishing** runs every 10 minutes on GitHub Actions (`.github/workflows/publish.yml`). Each approved post goes out once per target: Facebook feed, Facebook story, Instagram feed, Instagram story. Carousels become multi-photo posts on Facebook (max 10 photos) and carousels on Instagram (max 20).
- **Captions**: `[ENLACE]` becomes the WhatsApp click-to-chat link (with the product code typed in when the post has one product) on Facebook, and "enlace en la bio" on Instagram.
- **Sold items**: add the code under `sold:` and it comes out of every post still to go; a post whose products are all sold is skipped.
- **Safety**: a post that couldn't go out within 3 hours is marked missed instead of going out late. Failures retry up to 3 times. `state/published.json` records every published item so nothing is posted twice.
- **Report**: every Monday 7:00 a.m. (`report.yml`) writes `reports/<date>.md` and `.csv`: reach, saves, shares and interactions per post and per product code, followers, and ad spend and cost per WhatsApp chat. Instagram story metrics are saved before they expire at 24 hours.
- **WhatsApp** Status and broadcasts stay manual: Meta has no API for Status.

Setup: [docs/SETUP_META.md](docs/SETUP_META.md).

## Commands

```bash
pip install -r requirements-dev.txt
python -m publisher validate          # check calendar, image sizes, Facebook/Instagram limits
python -m publisher plan              # list posts, approval and what has gone out
python -m publisher due --dry-run     # show what would publish now
python -m publisher check             # test token and account IDs (needs env vars)
python -m publisher report --days 7   # weekly report (needs env vars)
python -m pytest -q
```

## Limits (Meta, December 2026)

- Instagram: 100 API-published posts per 24 hours; a carousel counts as one. JPEG only; images fetched from a public URL.
- Facebook multi-photo post: 10 photos.
