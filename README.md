# TechHiring.in

A Django job board for engineering students in India. Django renders HTML, plain CSS styles it and vanilla JavaScript enhances filters, sharing, bookmarks and consent. PostgreSQL handles search, eligibility and the editorial queue. Applications go directly to approved employer sites.

## Render and Neon release

**Start with [DEPLOY.md](DEPLOY.md)** for GitHub, Neon, Render, admin login, job verification, Telegram, WhatsApp, Search Console and AdSense. The GitHub repository root should contain manage.py and render.yaml. Use [.env.render.example](.env.render.example) as a reference. Keep real secrets in Render or a private .env.

Apply migration 0005 when updating. Job Posting now includes a **Job verification** view. The dashboard still has two main posting choices. The dashboard counts update when you open or refresh it. Email reminders are disabled. Public ads and automatic social announcements are off by default. The Render Blueprint uses one web service with built-in maintenance. No additional cron service is needed.

## Connect with us

The public pages include a floating social menu. Add your WhatsApp channel, Instagram profile, YouTube channel and Telegram channel URLs in the [web environment settings](DEPLOY.md#6-connect-with-us). The icon is visible even before setup. It shows “Channel links coming soon” until you add your first valid URL. Only configured links become active. Existing WhatsApp and Telegram links work automatically. This update from the Render and Neon package requires no new migrations. Redeploy to collect the new static files.

## Updating your existing Windows project

1. Stop the running server with Ctrl+C. Back up your current folder and local PostgreSQL database.
2. Extract the ZIP to a separate folder. Copy the **contents** of the extracted folder over your existing project, beside `manage.py`. Allow matching source files to be replaced. Keep your own `.env` and `.venv`. The ZIP has no database or credentials.
3. For a clean public site set `ALLOW_DEMO=0` in your existing `.env`. This hides fictional listings without deleting data. Keep `ADS_MODE=off` and `ADS_KILL=1` locally.
4. In PowerShell in the directory with `manage.py`, run the following commands.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Open [the dashboard](http://127.0.0.1:8000/admin/) with your existing administrator account. The included migrations add optional SEO fields and logo storage and make retired fields optional. Existing URLs are preserved. Existing employers, posted jobs, articles and accounts stay in PostgreSQL. No new database, demo seed or superuser is needed. For a deployed instance also rebuild static assets and apply migrations to the correct database.

## First run

Use Python 3.12, PostgreSQL 16 or newer and a shell in this directory. These commands assume a local development database role with permission to create a separate test database. On Windows activate the virtual environment with `.venv\Scripts\activate`.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cp .env.example .env
python -c "from secrets import token_urlsafe; print(token_urlsafe(56))"
```

Set the generated value as SECRET_KEY in your private .env. Create a **development-only** database using a local PostgreSQL administrator.

```sh
createuser --pwprompt --createdb techhiring
createdb --owner=techhiring techhiring
```

Use the chosen database password in DATABASE_URL, URL encoding special characters. Use ALLOW_DEMO=0 for an empty start. Never use the sample database password in production.

```sh
python manage.py migrate
python manage.py staff_setup
python manage.py createsuperuser
python manage.py maintain_jobs
python manage.py runserver 127.0.0.1:8000
```

Visit http://127.0.0.1:8000/ and http://127.0.0.1:8000/admin/ with the account you created. For optional fictional examples on a disposable development database only, set ALLOW_DEMO=1 and run `python manage.py seed_demo`. Demo posts also go stale. Refresh their verification dates through admin to continue a long-running demo. The simulated application page collects nothing.

**Optional Linux development database**. On Python 3.12 x86-64 without system Postgres, `pip install pgserver==0.1.4` and `python localdb.py` initialise a private socket-only PostgreSQL instance in .pg. Run as an ordinary user in a private directory without spaces. Set DATABASE_URL to `postgresql://dev@/postgres?host=/absolute/path/to/techhiring/.pg` using the real path. Skip createuser and createdb. This isolated helper is for development only. Run localdb.py again after a restart. The optional Cloud launcher dev_preview.py starts that database and the site on port 3000. Neither helper is a production process.

## Project map

| Directory | Purpose |
| --- | --- |
| config | Settings, staff site, URL routing, privacy switches, security headers and throttling |
| jobs | Employers, openings, eligibility, search, structured data, scheduler and CLI commands |
| publishing | Guides, policies, revision snapshots, publishing transitions and audit events |
| support | Contact and correction forms with a private inbox |
| templates and static | HTML, CSS, JavaScript, campus illustration, brand and icons |
| tests | PostgreSQL integration and browser checks |

## Daily publishing

The dashboard at `/admin/` has two posting options. Publishers and superusers can publish directly. Editors can work on drafts with existing employers. A publisher checks an editor’s work through **Manage jobs** or **Manage articles** and opens **Preview draft**.

### Job Posting

1. Select **Job Posting**. Enter the employer name directly. Matching names are reused without regard to capitalisation. Upload a company logo or keep the initial as a fallback. The application link is the only required URL. Existing employer destination restrictions still apply.
2. Enter the role, location, responsibilities, skills, application steps and byline. State your basis for publishing under **Right to publish**. Only use details you have verified. The four retired fields stay in the database to preserve prior posts. New jobs need no separate source, evidence, preparation tip or restrictions field.
3. Enter eligibility as comma-separated degrees, branches and graduation years. Each row is one valid combination. Use * for an explicitly unrestricted category. Blank criteria are recorded as unspecified. A blank slug is generated automatically. Under **Additional details**, set an employer posting date and tick the structured data option only when authorised to publish a complete job.
4. For a confirmed inclusive date, enter the deadline with local time 23:59:59 and select the date-only option. Leave an unknown deadline empty.
5. Choose **Preview Job**. It saves a private draft. Check the full application URL, its final destination and employer identity. Check any duplicate warning. Use **Edit Job** to make corrections. Your existing live copy stays unchanged while you edit.
6. **Publish Directly** confirms you checked the vacancy and link. The job goes live immediately and the browser opens its public page. This records the verification time and sets the next check using REVIEW_DAYS (default 7 days). A changed draft must be previewed again.
7. Under **Manage jobs**, pause or close jobs using the list actions. Recheck the opening, edit and preview before publishing again. Overdue or expired jobs leave the active list automatically. Republished jobs keep their first publication date.

### Permanently delete jobs

Open **Job Posting → Manage jobs** in the staff dashboard. A superuser can delete jobs. To give another staff member the option, explicitly grant **Can delete job** and access to view jobs in the Django user permissions. The Editor and Publisher groups do not gain deletion rights automatically. No new role setup or database migration is needed for this feature.

- **One job** — choose **Delete** next to its title, or **Delete job** on the edit screen.
- **Several jobs** — tick their checkboxes, choose **Delete selected jobs permanently** under Action, then select **Go**.
- Check the titles, companies, job IDs and public links in the confirmation dialog. Use **Cancel** or Escape to leave without removing anything. Without JavaScript, a separate review page offers the same choice.
- Only the final red confirmation button deletes data. The confirmation expires after 15 minutes. If a selected job changes, repeat the review. A single transaction removes the drafts, their released copies and associated eligibility rows. Old public URLs will return 404 and leave the sitemap. Existing bookmarks will show the job as unavailable.
- Deletion cannot be undone from the dashboard. The company, logo, other openings, articles and audit history remain. Use **Close or archive public copies** to keep the link and show a closed notice instead. Use **Pause public copies** for a temporary withdrawal.

### Individual job SEO

1. Open **Job Posting** to create a vacancy. For a previous listing use **Job Posting → Manage jobs** and select the job.
2. Expand **Job SEO** below Application. All five fields are optional. The preview updates as you type. It shows character counts and checks for a focus phrase in the search title, description and URL. The preview is an illustration. Search engines can display different wording.
3. Choose **Preview Job** to save a private draft and check the final URL and metadata. Use **Edit Job** to make corrections. Select **Publish Directly** when ready. Existing public metadata stays unchanged until publication.

| Field | Behaviour |
| --- | --- |
| SEO title | Enter the complete page title, including branding if you want it. The default is the role at the employer followed by the site name. |
| Meta description | Summarise the location, role and verified requirements. The default uses up to 160 characters from the job summary. The custom field allows up to 320 characters. |
| URL slug | For new postings enter a short phrase with hyphens, or let the site generate a unique slug from the employer and role. An automatic slug may receive a numeric suffix if the first choice is in use. A job’s URL is fixed after first publication. |
| Focus keyword | Private search phrase used for the wording check. It has no effect on whether a job can be published. |
| Additional keywords | Private comma-separated notes. Find your drafts by these phrases in Manage jobs. |

For example, for a verified hybrid role in Delhi and Mumbai you might use **Associate AI Engineer at Cornerstone in Delhi and Mumbai** as the title, **Explore this hybrid Associate AI Engineer role at Cornerstone for applicants with 1–3 years of experience. Check eligibility and apply on the employer site.** as the description, and **Associate AI Engineer** as the focus phrase.

The page title and description also populate the Open Graph sharing tags. The job card, public heading and JobPosting structured data keep the actual role title. Private keyword fields stay on working records. They do not produce a public keywords tag. Changing SEO text does not enable JobPosting markup by itself. Use the existing authorisation and employer date controls only for verified vacancies.

Set SITE_URL to your actual HTTPS origin when deploying. The canonical URL, preview URL and sitemap use this setting. Local development pages and staff previews are marked noindex. Unavailable postings leave the active sitemap. The SEO section does not submit pages to a search engine.

### Upload or change a company logo

From **Job Posting → Manage jobs**, open any job for the company. Use **Company logo** directly under **Employer** and select a PNG, JPG or WebP file up to 2 MB. A square image with transparent padding works well. The server accepts still images up to 8 megapixels, 4096 pixels per side. The upload is converted to a small PNG and stored in PostgreSQL. No separate file-storage service or company website URL is required.

Choose **Preview Job** to see it on the draft. **Publish Directly** applies the logo to all openings for that employer, including existing job cards, saved jobs and detail pages. Leaving the upload empty reuses the existing logo. To remove a logo, edit an existing job, expand **Additional details**, select **Remove this employer’s logo on publication**, preview and publish. The company initial returns for ordinary employers.

### Footer pages

About, Editorial policy, Privacy, Terms and Disclaimer have built-in sample copy if no published page is available. The samples carry a notice and are excluded from search indexing. Drafts stay private. A published site page immediately takes precedence. The **Contact** and **Corrections** forms remain functional. Messages are stored under `/admin/support/message/`. All seven footer URLs also work with a trailing slash.

To customise the five sample pages, set `PUBLISHER` to your real publishing name in the environment. Run `python manage.py prepare_pages` once. Open **Article Posting → Manage articles**, edit each site page, check **Owner review** under **Additional details**, preview and publish. If you previously created a page with the same slug, edit the existing record. Review the content before public launch. The samples do not count as approved pages for production checks. No demo jobs need to be loaded.

### Article Posting

Choose **Article Posting**, enter the title, author, summary and Markdown body, then **Preview Article** and **Publish Directly**. Use **Manage articles** to edit an existing article or policy page. Under **Additional details**, site pages still need owner review in production. Articles appear under Career Guides.

### Other staff tools

The dashboard hides secondary tools. Authorised staff can bookmark `/admin/support/message/` for contact reports, `/admin/publishing/event/` for audit records, `/admin/jobs/employer/` for existing company settings, `/admin/invite-editor/` for editor invitations and `/admin/auth/user/` for user management. Review corrections and delete sensitive messages promptly. Maintenance purges submissions after 90 days. No outbound mail service is enabled.

## Manual deployment on other hosts

For Render, use [the Blueprint guide](DEPLOY.md) instead of this section.

Set up DNS and a TLS certificate for techhiring.in with the host. If you also serve www.techhiring.in, redirect it to the apex domain at the edge. Use a fresh database and a Python host with private Postgres connectivity, a managed TLS endpoint and scheduled commands. Never deploy the development database, credentials or example vacancies. Use your own original content. Keep unpublished infrastructure private during setup.

- Install `requirements.txt`. Set ENVIRONMENT=production, DEBUG=0, ALLOW_DEMO=0, SITE_URL=https://techhiring.in, SITE_NAME=TechHiring.in, PUBLISHER, SUPPORT_EMAIL, a new SECRET_KEY and a secure DATABASE_URL. Keep secrets in the host's secret manager. Change locale or time zone centrally if needed. Only set TRUST_PROXY=1 if your trusted edge strips and rewrites X-Forwarded-Proto. Configure the edge to preserve real client IPs for rate limiting. Account for shared addresses. Verify HTTPS across subdomains before adopting the production HSTS settings.
- Use a separate schema owner for migrations. Grant the runtime role CONNECT on the database, USAGE on the schema, data access on app tables and USAGE on their sequences. Avoid superuser, DDL and public Postgres access. Configure default privileges for later migrations. Back up before migrating.
- Run the following release steps with the appropriate credentials. Run interactive enrolment only in a private terminal, never in CI logs.

```sh
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py check --deploy --fail-level WARNING
python manage.py staff_setup
python manage.py createsuperuser
python manage.py staff_setup --user OWNER_USERNAME --otp
python manage.py prepare_pages
python manage.py maintain_jobs
gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --timeout 45 --no-control-socket
```

The Procfile uses the hosting provider's PORT. Scan the enrolment QR code with an authenticator and confirm with its current code. Production admin asks for the password and then a one-time code. Keep a second enrolled trusted administrator for recovery. The first administrator can create a regular user in Django admin. Assign `python manage.py staff_setup --user USERNAME --role Publisher --otp` to a trusted operator. Publishers can use `/admin/invite-editor/` to create a restricted editor account. Deliver credentials privately and have the editor change their password. Enrol their device with `python manage.py staff_setup --user USERNAME --otp`. No automated invitation email is sent.

Schedule `python manage.py run_schedule` every 15 minutes using the deployment environment. Skip this step when using start.sh, which already runs maintenance. Alert on failures, missing runs, HTTP errors and storage pressure. Re-run the same command to retry. Retain daily encrypted database backups with a documented retention schedule. Test restoring a custom-format pg_dump into an isolated empty database with pg_restore. Verify counts, permissions, search and published examples. Roll back by redeploying the prior app and asset release with compatible migrations. For incompatible schema changes restore the tested backup into a new database and reconcile intervening writes before switching traffic.

Review and publish About, Terms, Disclaimer, Privacy and Editorial policy drafts created by prepare_pages. Edit the actual owner, contact, retention, providers, cookies, local storage, Google sharing and rights information. Confirm the legal basis and regional requirements with the operator. Test corrections and all Apply links. Remove empty features and publish original guides. Run `python manage.py preflight` before enabling public access. Test the real domain on mobile, verify sitemap.xml and robots.txt, access logs, privacy settings and staff MFA. Submit the sitemap in Search Console. Validate authorised pages in Google's Rich Results Test. Search eligibility is independent of advertising approval.

## AdSense activation

Keep ADS_MODE=off and ADS_KILL=1 during development and public launch. No real ad account or consent credentials ship with the app. A site needs substantial original content, transparent policies, easy navigation and a legitimate audience. Neither approval nor traffic is guaranteed.

1. Check [eligibility](https://support.google.com/adsense/answer/9724?hl=en), including the adult account holder rule, [site readiness](https://support.google.com/adsense/answer/7299563?hl=en) and [publisher policies](https://support.google.com/publisherpolicies/answer/10502938?hl=en). Make the public site crawlable and verify control of the actual domain.
2. Add the site in AdSense. If account meta verification is available, set ADSENSE_CLIENT_ID to your real ca-pub identifier and ADS_MODE=verify. Restart and inspect the public homepage source for google-adsense-account. Complete verification and request review in AdSense. No serving script runs in verify mode.
3. If provided, set ADS_TXT_RECORD to the exact authorised Google DIRECT line plus any other legitimate sellers on separate lines. Check /ads.txt as plain text at the root. A matching Google account is validated independently of the serving switch. See [ads.txt](https://support.google.com/adsense/answer/12171612?hl=en).
4. After approval, configure the real consent platform. For personalised ads in the EEA, UK or Switzerland use a Google-certified CMP with IAB TCF. Assess all other applicable requirements, including for non-personalised ads. See [Google consent guidance](https://support.google.com/adsense/answer/13554116?hl=en). For the built-in integration enter COOKIEBOT_ID on Render as described in DEPLOY.md and leave CMP_SCRIPT blank. For a custom consent provider only, CMP_SCRIPT must point to an audited HTTPS bridge for your chosen provider. It must expose window.TechHiringCMP before ads.js executes. Implement subscribe(callback) to emit the initial decision and changes, passing literal true only when the provider permits serving. Implement openSettings() to reopen privacy controls. Do not hard-code consent. The bridge and provider must honour withdrawal persistently. Unknown and denied decisions block requests. Revocation after loading forces a new page load. Review CSP domains against the actual provider in staging. Do not weaken the policy globally.
5. Keep Auto ads off. Create manual responsive ad units for the placements below. A publisher must opt in on a substantial guide and put the marker `<!--ad-->` between sections, well away from interactive controls. The internal 500-character minimum on each side is a conservative layout guard. It is not a Google rule. Check the preview and test the integration with mocked requests, consent denied, revoked, missing scripts and blocked ads. Verify only one unit appears on eligible guides. Never click live ads.
6. Once approved and reviewed set ADS_APPROVED=1, ADS_MODE=live and ADS_KILL=0 and restart. Monitor Policy Center, invalid traffic, loading and layout shifts. For immediate rollback set ADS_KILL=1, ADS_MODE=off and restart all workers. The account verification and seller record settings remain separately configurable. See [placements](https://support.google.com/adsense/answer/1346295?hl=en).

### Check the new ad positions locally

Keep your current database and account. In your local `.env`, set these four values and restart Django.

```dotenv
ENVIRONMENT=development
ADS_PREVIEW=1
ADS_MODE=off
ADS_KILL=1
```

Open the public homepage, then open an active job through **View details**. The yellow blocks illustrate placement only. They do not load ads. Set `ADS_PREVIEW=0` to hide them. Production ignores the preview switch.

- **Homepage** — the banner follows search and comes before the first opening. With at least four openings the second unit appears between cards three and four. It never appears at the end of a short list.
- **Open job** — the display ad follows the title and employer. The overview and description come next. The in-article placement separates the description from eligibility and skills. On mobile the application panel follows the content. On desktop it stays in the sidebar.
- **Other pages** — the separate unfiltered Jobs list keeps its prior single placement. Guides keep their existing optional marker. Empty job lists, closed or paused jobs, admin forms and draft previews do not get these new units.

### Configure the placements on Render

Open the web service’s **Environment** tab. Enter your own ad unit values, save and deploy. The new values are `ADSENSE_HOME_FEED_SLOT`, `ADSENSE_HOME_FEED_LAYOUT_KEY` and `ADSENSE_JOB_ARTICLE_SLOT`. Keep your existing publisher ID and consent configuration. Each slot setting takes the 10 digits from that unit’s data-ad-slot value. The layout key is a separate string. Copy it exactly, including any plus and minus signs.

| Variable | AdSense unit or value | Placement |
| --- | --- | --- |
| `ADSENSE_HOME_SLOT` | Responsive display, horizontal | Below homepage search |
| `ADSENSE_HOME_FEED_SLOT` | In-feed | After opening three, before four |
| `ADSENSE_HOME_FEED_LAYOUT_KEY` | data-ad-layout-key from the same in-feed unit | Required to enable the in-feed slot |
| `ADSENSE_JOB_SLOT` | Responsive display | Below the job header and on the separate Jobs list |
| `ADSENSE_JOB_ARTICLE_SLOT` | In-article | Between job description and eligibility |
| `ADSENSE_GUIDE_SLOT` | Responsive display | Eligible career guide at its marker |

The positions are independent. A missing slot disables that unit. If the in-feed layout key is missing, the in-feed unit stays off and preflight flags an incomplete setup. Create a dedicated native unit for each native format. A display unit does not provide an in-feed layout key.

The site loads a single AdSense script per page, after consent, and requests each available unit once. Repeated consent notifications do not create duplicates. Test consent and ad blocking in staging before launch. Google determines ad fill, creative dimensions and account approval. The fixed-size local examples do not predict live ad heights.

Google references are [In-feed layout keys](https://support.google.com/adsense/answer/9189959) and [In-article layout](https://support.google.com/adsense/answer/9189961).

## Tests and verification

Run database tests only with a local role allowed to create a temporary database. Use a clean development environment.

```sh
python -m playwright install chromium
ruff check .
python manage.py makemigrations --check
python manage.py test tests.test_site tests.test_launch tests.browser
```

The browser suite uses system Chromium when available. It tests mobile, tablet and desktop widths, filtering and back navigation, no-JavaScript browsing, staff controls, consent simulation and saved jobs. CI configuration is under .github/workflows. Check field performance after launch with real traffic, targeting p75 LCP ≤2.5s, INP ≤200ms and CLS ≤0.1. Lab checks are not field measurements.

Plus Jakarta Sans is locally served under static/fonts/OFL.txt. Lucide icons are distributed with static/img/LICENSE. The campus and brand illustrations are custom SVGs. The canonical domain is https://techhiring.in. Verify domain ownership, legal disclosures and source permissions before launch.
