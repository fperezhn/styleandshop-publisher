# Setup: Meta, image storage and GitHub

About 45 minutes, once. Every step happens in your own accounts; no password or token is ever put in the code.

## 1. Facebook Page and Instagram in one Business portfolio

1. Open [Meta Business Suite](https://business.facebook.com) → Settings → Accounts.
2. Check that the Style & Shop **Facebook Page** and the **Instagram account** are both listed.
3. The Instagram account must be a **professional (business) account** linked to the Page.
4. Under WhatsApp accounts, link the WhatsApp Business number +504 9481-9120 to the Page (used for the WhatsApp button and click-to-WhatsApp ads).
5. If you'll run ads: Settings → Ad accounts → note the ad account ID and add a payment method.

## 2. Meta developer app

1. Go to [developers.facebook.com/apps](https://developers.facebook.com/apps) → **Create app**.
2. Name it `Style & Shop Publisher`, connect it to your Business portfolio, and choose the use cases for managing a Page and Instagram content (and Ads if offered).
3. In the app, add the products **Instagram API with Facebook Login** and **Marketing API** (Marketing API is only needed to read ad results).
4. The app only acts on accounts your business owns, so it should not need Meta's App Review. If Meta asks for review for a permission, tell me which one.

## 3. A token that doesn't expire (system user)

1. Business Settings → Users → **System users** → Add → name `publisher`, role **Admin**.
2. **Assign assets** to it: the Page (full control), the Instagram account (full control), the ad account (view performance), and the app.
3. **Generate new token** → choose the app → token expiration **Never** → tick these permissions:
   `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `read_insights`,
   `instagram_basic`, `instagram_content_publish`, `instagram_manage_insights`,
   `business_management`, `ads_read`.
4. Copy the token once; it goes into GitHub in step 6.

## 4. Find the IDs

- **Page ID**: Page → About → Page transparency, or Business Settings → Pages.
- **Instagram user ID**: in [Graph API Explorer](https://developers.facebook.com/tools/explorer), with the token, run `GET /<PAGE_ID>?fields=instagram_business_account`. The number returned is the Instagram user ID.
- **Ad account ID**: the number after `act_` in Ads Manager.

## 5. Image storage (Instagram fetches images from a public address)

Recommended: **Cloudflare R2** (pay-as-you-go storage with no download fees; our ~50 MB a month costs cents).

1. Cloudflare dashboard → R2 → **Create bucket** `styleandshop-media`.
2. Bucket → Settings → **Public access** → enable the r2.dev address (or connect a domain). Copy that address, e.g. `https://pub-xxxx.r2.dev`.
3. R2 → **Manage API tokens** → Create token with **Object Read & Write** on that bucket. Copy the Access Key ID, Secret Access Key, and the S3 endpoint `https://<account-id>.r2.cloudflarestorage.com`.

AWS S3 works too; leave `S3_ENDPOINT_URL` empty and use an S3 bucket with public read on `media/`.

## 6. GitHub settings

Repository → Settings → Secrets and variables → Actions.

**Secrets**

| Name | Value |
| --- | --- |
| `META_ACCESS_TOKEN` | the system user token |
| `MEDIA_ACCESS_KEY_ID` | R2 access key ID |
| `MEDIA_SECRET_ACCESS_KEY` | R2 secret access key |

**Variables**

| Name | Value |
| --- | --- |
| `FB_PAGE_ID` | Page ID |
| `IG_USER_ID` | Instagram user ID |
| `META_AD_ACCOUNT_ID` | ad account ID (optional) |
| `MEDIA_BUCKET` | `styleandshop-media` |
| `MEDIA_PUBLIC_BASE_URL` | `https://pub-xxxx.r2.dev` |
| `S3_ENDPOINT_URL` | `https://<account-id>.r2.cloudflarestorage.com` |
| `GRAPH_API_VERSION` | current version shown in Graph API Explorer, e.g. `v24.0` |
| `WHATSAPP_NUMBER` | `50494819120` |
| `PUBLISH_PAUSED` | `true` while testing, then `false` |

## 7. Test, then go live

1. Actions → **Check Meta connection** → Run workflow. All three lines should say OK.
2. Actions → **Publish due posts** → Run workflow with *dry run* ticked: it lists what would go out.
3. In `calendar/posts.yaml`, set `approved: true` on the posts you want, and set `PUBLISH_PAUSED` to `false`.
4. From then on, every 10 minutes the workflow publishes approved posts whose time has come and records them in `state/published.json`. Every Monday at 7:00 a.m. a report lands in `reports/`.

## 8. Reliable timing (Cloudflare cron)

GitHub's built-in schedule is best-effort: on 27 Dec it ran 2 times in 7 hours instead of every 10 minutes. A small Cloudflare Worker starts the publish workflow every 5 minutes instead. It costs nothing extra on the Workers free allowance.

1. **GitHub token:** GitHub → Settings → Developer settings → Fine-grained tokens → Generate new token. Repository access: only `styleandshop-publisher`. Permissions: **Actions: Read and write**. Expiration: the longest offered (set a reminder to renew). Copy the token.
2. **Worker:** Cloudflare dashboard → Workers & Pages → Create → Create Worker → name `styleandshop-publisher-cron` → Deploy. Then **Edit code**, replace everything with the contents of `worker/index.js` from this repository, and **Deploy**.
3. **Secret:** the Worker → Settings → Variables and Secrets → Add → type **Secret**, name `GITHUB_TOKEN`, value the token from step 1.
4. **Schedule:** the Worker → Settings → Trigger events → Add → **Cron trigger** → `*/5 * * * *`.
5. **Test:** open the Worker's URL (`https://styleandshop-publisher-cron.<your-subdomain>.workers.dev`). It should say `GitHub answered 204`, and a new "Publish due posts" run appears in Actions.

The publisher only posts approved posts that are due and records each one, so runs every 5 minutes never post twice.
