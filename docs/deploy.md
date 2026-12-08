# Deploying Usjibush

Usjibush runs on the DigitalOcean droplet `usjibush` (SSH `root@usjibush.com`), next to other apps
in `/srv`. nginx on the host serves https://usjibush.com and forwards to the app on port 8000.

| What | Where |
| --- | --- |
| Checkout | `/srv/usjibush` (a git clone of this repo, on `master`) |
| Python environment | `/srv/usjibush/.venv` |
| Settings | `/srv/usjibush/.env` (see `.env.example`) |
| Service | `usjibush.service` (systemd), runs `/srv/usjibush/.venv/bin/python /srv/usjibush/src/app.py` |
| Logs | `journalctl -u usjibush` |

The database tables are created and updated by `src/schema.sql` every time the app starts, so there is
no separate migration step. Logins are kept in memory: a restart logs everyone out.

## Updating

Merge to `master` on GitHub first, then:

```bash
ssh root@usjibush.com
cd /srv/usjibush
git status                 # should be clean and on master
git log -1 --oneline       # note this commit, it is what you roll back to
```

1. **Back up the database** (recommended when `src/schema.sql` changed):

   The database runs Postgres 17 and the droplet's own `pg_dump` is version 15, which refuses to dump a
   newer server. Run version 17 in a throwaway container instead:

   ```bash
   set -a; . ./.env; set +a
   docker run --rm --network host -e PGPASSWORD="$DB_PASSWORD" -v /root:/backup postgres:17-alpine \
       pg_dump -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "${DB_NAME:-$DB_USER}" \
       -Fc -f /backup/usjibush-$(date +%F).dump
   ls -lh /root/usjibush-*.dump
   ```

   (If the database is ever upgraded, use the matching `postgres:<version>-alpine` image.)

2. **Get the code:**

   ```bash
   git pull --ff-only
   ```

3. **Python packages**, only when `requirements.txt` changed:

   ```bash
   .venv/bin/pip install -r requirements.txt
   ```

4. **Review form JavaScript**, only when `src/client/` changed. The bundle
   (`src/static/js/app.review_burger.min.js`) is not in git. Build it on your own PC, since `npm ci` can stall on
   the 1 GB droplet, and copy it up:

   ```powershell
   cd <your checkout>\src\client
   npm ci
   npx webpack --no-watch
   scp ..\static\js\app.review_burger.min.js root@usjibush.com:/srv/usjibush/src/static/js/
   ```

   Always pass `--no-watch`: `webpack.config.js` turns watching on, so `npm run build` never exits.

5. **Restart and check the log:**

   ```bash
   systemctl restart usjibush
   systemctl status usjibush --no-pager
   journalctl -u usjibush -n 50 --no-pager
   ```

   Then log in on https://usjibush.com and open the pages that changed.

## Rolling back

```bash
cd /srv/usjibush
git checkout <commit you noted>
systemctl restart usjibush
```

Schema changes only add things (`IF NOT EXISTS`), so older code keeps working on the updated database.
Go back to `master` with `git checkout master` before the next update. To restore the database itself, use
`pg_restore` with the dump from step 1, through the same `postgres:17-alpine` container.
