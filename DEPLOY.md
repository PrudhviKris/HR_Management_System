# Deploying HRMS online

This puts the full stack (MySQL, API, web app) on a Linux server behind HTTPS, with a free Let's Encrypt
certificate that renews itself. It covers two cases:

* **Public demo**: anyone can sign in with the published demo accounts. Actions that would break the demo
  for the next visitor are switched off, and the data is rebuilt every night.
* **Real company**: an empty company with a private admin password. Nothing is switched off.

## 1. What you need
* A Linux server (VPS) with **at least 2 GB of RAM** and a public IP address. Ubuntu 24.04 works well.
* A domain or subdomain you control, e.g. `hrms.yourname.dev`.
* [Docker Engine](https://docs.docker.com/engine/install/) with Docker Compose **2.24 or newer**
  (`docker compose version`).

## 2. Point the domain at the server
At your DNS provider, add an **A record** for the domain with the server's IP address (and an AAAA record if
the server has IPv6). Check it with `nslookup hrms.yourname.dev` before you continue: Caddy can only get the
certificate once the domain resolves to the server.

Open ports **80** and **443** (TCP, and UDP 443 for HTTP/3) in the server's firewall and in your cloud
provider's firewall. With `ufw`: `sudo ufw allow 80,443/tcp && sudo ufw allow 443/udp`. Do not open 3306 or
8000; MySQL and the API are only reachable inside Docker.

## 3. Configure
```bash
git clone https://github.com/PrudhviKris/HR_Management_System.git hrms && cd hrms
cp .env.docker.example .env
```
Edit `.env`:

| Setting | Public demo | Real company |
|---|---|---|
| `MYSQL_PASSWORD`, `MYSQL_ROOT_PASSWORD` | long random, letters and digits only | same |
| `JWT_SECRET_KEY` | `openssl rand -hex 32` | same |
| `DOMAIN` | `hrms.yourname.dev` | same |
| `SEED_DEMO` | `true` | `false` |
| `ADMIN_INITIAL_PASSWORD` | leave empty | a strong password |
| `DEMO_MODE` | `true` | `false` |

Then add these two lines to the end of `.env`, so a plain `docker compose` command always includes the
production overlay (and, for the public demo, the nightly reset):
```bash
COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml
COMPOSE_PROFILES=demo
```
(Leave out the `COMPOSE_PROFILES` line for a real company.)
`chmod 600 .env`: it holds your secrets.

## 4. Start
```bash
docker compose up -d --build
docker compose ps            # all services "running"; db and backend "healthy"
```
The first start takes a few minutes (image builds, database set-up, demo data). Then open
`https://hrms.yourname.dev`. If the browser shows a certificate error, wait a minute and check
`docker compose logs caddy`: usually DNS is not pointing at the server yet, or port 80/443 is blocked.

Quick check from anywhere: `curl https://hrms.yourname.dev/health` returns `{"status":"ok","database":"mysql"}`.

## 5. What the public demo mode does
With `DEMO_MODE=true` the API refuses, with the message "... is disabled in the public demo":
* changing, resetting or emailing passwords
* creating, editing or deleting roles, and changing a user's role
* company settings and email templates; resending emails
* uploading documents
* deactivating the three demo sign-in accounts or changing their email

Also, no real email is ever sent (only logged in the Email Center), and accounts are never locked after
failed sign-ins, so nobody can lock the demo accounts on purpose. The per-IP sign-in rate limit still applies.

Everything else works: adding employees, attendance, applying for and approving leave, payroll runs,
payslip PDFs, reports and the audit log. The `demo-reset` service wipes the database and loads fresh demo data
every day at `DEMO_RESET_HOUR` (default 3, in `APP_TIMEZONE`), which also keeps "today's" attendance current.
Check it with `docker compose logs demo-reset`.

## 6. Day-to-day
| Task | Command |
|---|---|
| Update to the latest code | `git pull && docker compose up -d --build` |
| Logs | `docker compose logs -f backend` (or `caddy`, `db`, `frontend`, `demo-reset`) |
| Reset the demo now | `docker compose exec backend python -m app.seed --reset` |
| Back up the database | `docker compose exec db sh -c 'mysqldump -u root -p"$MYSQL_ROOT_PASSWORD" hrms_db' > backup-$(date +%F).sql` |
| Stop | `docker compose down` (data stays in the Docker volumes) |

For a real company, also schedule the backup command (e.g. a daily cron job), copy the files off the server,
and set the `SMTP_*` settings in `.env` so onboarding and password-reset emails are delivered. `--reset`
deletes all data: never run it on a real company's server.
