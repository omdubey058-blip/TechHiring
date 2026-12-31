# TechHiring • Render + Neon launch guide

Start with a new Neon database and keep ads disabled. This version has no reminder emails and needs only one Render web service. Existing installations of the Connect version need no new database migration. No demo jobs, user accounts, passwords or live ads are created during deployment.

## 1. Push the source to GitHub

Extract the ZIP. Open the folder containing `manage.py` and `render.yaml` in VS Code. Create an empty GitHub repository. With Git installed, run these PowerShell commands in that folder, replacing YOUR_USERNAME and the repository name as needed.

```powershell
git init
git add .
git status --short
```

Check the list before committing. Keep `.env.example` and `.env.render.example` with their sample values. Never commit your real .env, Neon connection strings, QR codes, tokens or database dumps.

```powershell
git commit -m "Prepare TechHiring for Render and Neon"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/techhiring.git
git push -u origin main
```

If you already have a repository, use your usual pull and commit process instead. Keep the project at the repository root. GitHub Actions runs the test suite against a temporary PostgreSQL service.

## 2. Create a Neon database

1. In [Neon](https://console.neon.tech/), create a project near the Render service. The included Blueprint selects Singapore.
2. In **Connect** select the same branch, role and database for both URLs. Copy only the PostgreSQL URL, without `psql`, quotes or shell commands. Keep the TLS parameters provided by Neon.
3. With pooling enabled, copy the URL containing `-pooler` into the private Render field `DATABASE_URL`. With pooling disabled, use the direct URL for `DIRECT_DATABASE_URL`. The migration role needs permission to create tables. For a separate runtime role, grant access to the schema, tables and sequences, including future objects, before deployment.
4. Keep a private backup and test recovery. Moving from a local database does not copy local jobs, accounts or articles. Start clean or arrange a separate data migration with a backup first.

## 3. Deploy the Blueprint

In [Render](https://dashboard.render.com/), select **New → Blueprint**, connect the GitHub repository, and use `render.yaml`. Review the prices before creating resources. This creates one paid web service. The database remains on Neon. No Render database is provisioned.

| Requested value | Enter |
| --- | --- |
| DATABASE_URL | Neon pooled connection string |
| DIRECT_DATABASE_URL | Neon direct connection string |
| PUBLISHER | Your public name or business name |
| SUPPORT_EMAIL | A working contact address |

Render generates the application secret. The web build collects static files, the pre-deploy step migrates the database and prepares permissions and five unpublished page drafts. Gunicorn starts the site. The health endpoint `/healthz` checks the process without keeping Neon awake. Confirm that the homepage and `/jobs` also work to test the database.

The web service runs `bash start.sh`. It starts Gunicorn and a maintenance process that runs at startup and waits 15 minutes between runs. Maintenance updates job availability, checks links, cleans up old records and processes opted-in channel posts. It runs only while the service is up. Keep one web instance for this setup. You can check maintenance output in the web service logs. No separate Render Cron service, reminder email address or SMTP credentials are needed.

**If upgrading an existing Render deployment**, copy any Telegram or WhatsApp integration credentials you use from the old cron service to the web service using Render's private Environment panel. Suspend the old task during the switch. Sync the updated Blueprint, confirm the new web service is running and check its maintenance logs. Then delete only the old `techhiring-reminders` cron service if it exists. Removing it from the YAML alone leaves an existing resource in place. Keep the web service and Neon database. See [Render resource removal](https://render.com/docs/infrastructure-as-code#deleting-resources).

The initial site address is the assigned HTTPS Render address. Once a custom domain is serving over HTTPS, set `SITE_URL` to that exact origin on **techhiring**, for example `https://techhiring.in` if you control it. Do not include paths. Point your custom domain to Render and verify TLS first. Use the final domain for Search Console and AdSense. The app uses HTTPS redirects, secure cookies and HSTS. Ensure subdomains support HTTPS. Keep the proxy setting for Render's managed TLS edge.

Use the Render **Environment** panel to add the optional variables below. Save and redeploy the affected service. The tracked example is a reference, not a source for production secrets. Keep `ALLOW_DEMO=0`, `DEBUG=0` and `ADS_PREVIEW=0`. Ads and external announcements default to off.

## 4. Create your admin account

Open a **private interactive Shell** on the web service. Run the first command, then replace YOUR_USERNAME in the second with the account you created.

```sh
python manage.py createsuperuser
python manage.py staff_setup --user YOUR_USERNAME --otp
```

Scan the QR with an authenticator app and confirm the six-digit code. Keep the QR private. Wait for a new code before signing in. Visit `/admin/` from a phone or computer. Enter the username and password, select Continue, choose the Authenticator device and enter the new token. Keep an enrolled backup administrator for recovery.

- **Article Posting → Manage articles**. Edit About, Privacy, Terms, Disclaimer and Editorial policy. Confirm the details and disclosures are accurate, select owner review, preview and publish each page. Check that your new pages replaced the samples. Publish an original career guide as well.
- **Job Posting**. Enter a verified vacancy, preview it, check the destination and publish. Add the actual deadline when known. Do not run `seed_demo` on production.
- **Job Posting → Job verification**. Check soon covers jobs due in 48 hours, overdue jobs, pauses and link warnings. Closing soon covers deadlines in 48 hours. The active and closed tabs show the other listings. Check the official vacancy, tick the confirmation and select Reverify. This updates the live verification date without publishing your private edits or extending the application deadline. Edit and republish deliberately paused or closed jobs.
- **Open messages** on the verification screen leads to correction reports and enquiries.

Once real content is live and the scheduled task has run, check the web service in its Shell.

```sh
python manage.py preflight
```

It will flag missing setup on a new installation. Review the live site on mobile and check each Apply link before promotion. Test restoring your database before relying on backups.

## 5. Job verification and expiry

The default review interval is seven days. Change `REVIEW_DAYS` on the web service if needed. Deadlines and overdue checks remove openings from active results even between scheduled runs. The scheduler closes expired jobs, pauses overdue listings and purges contact messages older than 90 days.

The Blueprint enables daily link probes on the web service. Set `CHECK_JOB_LINKS=0` there to disable them. Each run checks up to 12 due public links with HTTPS HEAD requests. It skips private network addresses and never follows redirects. A redirect, network failure or error status is a prompt for manual review. Successful HTTP responses cannot confirm a vacancy is still open.

Each time you open or refresh the admin dashboard, the Job Posting card counts published jobs to check and active jobs closing in the next 48 hours. These counts come directly from the database using the current time. They work independently of background maintenance. Open **Job Posting → Job verification** when you want to check a link or renew a listing. There are no email reminders, even if legacy SMTP variables remain. Use a working SUPPORT_EMAIL for public enquiries.

## 6. Connect with us

Set one or more of these public URLs in **techhiring → Environment** on the Render web service, then save and redeploy. For local testing put the same keys in your private `.env` and restart Django. Replace the example names and codes with your own. Do not paste bot tokens here.

```dotenv
WHATSAPP_CHANNEL_URL=https://whatsapp.com/channel/YourChannelCode
INSTAGRAM_PROFILE_URL=https://www.instagram.com/your_profile/
YOUTUBE_CHANNEL_URL=https://www.youtube.com/@YourChannel
TELEGRAM_CHANNEL_URL=https://t.me/YourChannel
```

The floating people icon appears at bottom right across public pages even before you configure a channel. Hover, click or tap to open **Connect with us**. Each logo opens the corresponding channel or profile in a new tab. Click outside, tap the close button or press Escape to dismiss. The initial pulse stops after three cycles and respects reduced motion. Staff previews and the admin dashboard stay clear.

Use a WhatsApp **channel** URL, an Instagram **profile**, a YouTube handle or channel URL, and a Telegram channel link. The menu ignores query parameters and skips blank or invalid links. With no valid URLs, the menu shows four example icons and “Channel links coming soon”. They are inactive. As soon as you add a valid URL and restart, the menu shows only the configured channels. Run `python manage.py preflight` to identify malformed entries. Open each icon to confirm it lands on your own page.

**Job alert links** use the same Telegram and WhatsApp variables. Join buttons appear on the homepage, listings and job details. The separate share links on open jobs prepare a message for the user to send. For your own channel, open **Job verification → Active → Share job alert** and copy the ready-made message into your channel. The floating social menu opens profiles only and never posts automatically.

### Automatic Telegram posts

Create a bot with [BotFather](https://t.me/BotFather), add it as a channel admin with permission to post, and set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` on **web**. Use @YourChannel or the numeric channel ID. Then set `TELEGRAM_AUTO=1` on **web**. Test with a private destination first. See [Telegram sendMessage](https://core.telegram.org/bots/api#sendmessage).

### Optional automatic WhatsApp delivery

For manual sharing leave `WHATSAPP_AUTO=0`. For automatic delivery you need a compatible, authorized messaging provider or workflow. The included adapter sends an HTTPS POST to your own integration. A channel invite or a raw Meta Graph API endpoint is insufficient. Set `WHATSAPP_WEBHOOK_URL` and `WHATSAPP_WEBHOOK_TOKEN` on **web**, then set `WHATSAPP_AUTO=1` on **web**.

The receiver must authenticate the Bearer token, deduplicate by the `Idempotency-Key` header, route the content to the approved destination and return HTTP 2xx when accepted. The JSON object contains `title`, `text` and the public `url`. Use approved templates and opt-in recipients where applicable. Subscriber lists and phone numbers are never collected by this app.

Automatic delivery is queued only on the first public release of a real job. No historical blast, edits, renewals or previews. The scheduler skips inactive jobs and queue items older than 24 hours. Failures retry up to four total attempts. A network failure after a remote acceptance can result in a duplicate, especially on Telegram. Check **Job verification** for status. Turning off the web switch stops new queue entries. Remove the channel credentials as well to halt pending deliveries.

## 7. Connect Google Search Console

1. Open [Search Console](https://search.google.com/search-console/) and add a **URL prefix** property matching your final HTTPS origin exactly.
2. Choose **HTML tag**. Copy only the value inside `content="..."` into `GOOGLE_SITE_VERIFICATION` on the **web** service. Save and redeploy.
3. View the homepage source and check for `google-site-verification`. Click **Verify** in Google and keep the token configured. For a Domain property use Google's DNS record instead.
4. Open **Sitemaps** and submit `sitemap.xml`. Check `/robots.txt`, inspect a live job URL and test eligible jobs in [Rich Results Test](https://search.google.com/test/rich-results). Only use JobPosting markup for authorized, complete listings with the real posting date.

The sitemap updates automatically. Verification, indexing and search rankings remain under Google's control. See [ownership verification](https://support.google.com/webmasters/answer/9008080).

## 8. AdSense when you are ready

All ad settings belong to the **web** service. No source edits are required with the bundled Cookiebot integration.

| Stage | Settings |
| --- | --- |
| Launch | Leave defaults `ADS_MODE=off`, `ADS_APPROVED=0`, `ADS_KILL=1`. No placeholder ads or Google ad requests. |
| Request review | Set the real `ADSENSE_CLIENT_ID` and `ADS_MODE=verify`. Keep the kill switch on. Use the AdSense account meta tag for site verification when offered. Paste the exact seller line in `ADS_TXT_RECORD` and check `/ads.txt`. Request review in AdSense. |
| After approval | Set up Cookiebot for your final domain, configure IAB TCF and your privacy disclosures, then set `COOKIEBOT_ID` to the domain group UUID. Add the ad unit IDs below. Set `ADS_APPROVED=1`, `ADS_MODE=live`, `ADS_KILL=0`. Save and deploy. |
| Emergency stop | Set `ADS_KILL=1` and redeploy. |

Use manual placements with Auto ads off. Copy the 10-digit slot IDs from your own AdSense units. Leave unused slots empty.

- `ADSENSE_HOME_SLOT` below search and `ADSENSE_HOME_FEED_SLOT` between jobs three and four. Also copy the in-feed unit's `ADSENSE_HOME_FEED_LAYOUT_KEY`.
- `ADSENSE_JOB_SLOT` below the job heading and on the main jobs list. `ADSENSE_JOB_ARTICLE_SLOT` goes between description and eligibility.
- `ADSENSE_GUIDE_SLOT` in eligible guides with the ad option and a single `<!--ad-->` marker.

Verify the live consent dialog, withdrawal via Privacy choices, denied consent, mobile layout, CSP console and ads.txt. A missing provider or missing marketing permission blocks ad unit requests. Never click your own ads. Keep ads away from the Apply button. Neither approval nor revenue is guaranteed.

References include [Render Blueprints](https://render.com/docs/blueprint-spec), [Neon connections](https://neon.com/docs/connect/connect-from-any-app), [Google consent requirements](https://support.google.com/adsense/answer/13554116) and [Cookiebot TCF](https://support.cookiebot.com/hc/en-us/articles/360007652694).
