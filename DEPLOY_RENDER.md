# Hosting FormulaBase on Render

Vercel cannot run this app — it is serverless (read-only disk, no persistence) and
FormulaBase needs a long-running server with a writable database. Render is the right
fit: it runs your existing app almost unchanged, connects to GitHub, and has a free tier.

## One-time cleanup of your GitHub repo
You pushed every file, which likely included the SQLite database and caches. Remove them
so they don't fight the running app:

1. Add the included `.gitignore` (already in this folder).
2. If a database file was committed, delete it from the repo:
   ```
   git rm --cached data/formulabase.db data/formulabase.db-wal data/formulabase.db-shm
   git rm -r --cached __pycache__ app/__pycache__ node_modules
   git commit -m "Remove database and caches from repo; add gitignore + render config"
   git push
   ```
   (Ignore "did not match any files" — it just means that one wasn't committed.)

## Deploy (free tier, ~5 minutes)
1. Go to https://render.com and sign up with your GitHub account.
2. Click **New** -> **Blueprint**.
3. Pick your FormulaBase repository. Render finds `render.yaml` and shows a `formulabase`
   web service. Click **Apply**.
4. Wait for the build and first deploy to finish. Render gives you a public URL like
   `https://formulabase.onrender.com`.
5. Open it. The app auto-seeds its demo data so it works immediately.
6. Go to **Import Data -> Raw materials** and upload your CSV to load your full library.

On the free tier the service sleeps after ~15 min idle (first visit after that waits
30-50s), and the database resets on each redeploy/sleep — so you re-import the CSV after
a restart. Good enough to use and share.

## Make it permanent (optional, $7/month)
To keep your library and formulas forever and remove the cold start:
1. In the Render dashboard, open the `formulabase` service -> **Settings** -> change the
   instance type from Free to **Starter**.
2. Edit `render.yaml`: change `plan: free` to `plan: starter`, then uncomment the
   `envVars` and `disk` blocks at the bottom. Commit and push.
3. Render attaches a 1 GB persistent disk at `/var/data` and points the database there.
   Your data now survives restarts and deploys. Import your CSV once and you're done.

## Local use is unchanged
Nothing here affects running it on your own PC. `start.bat` (double-click) or
`python -m uvicorn app.main:app --port 8030` still work exactly as before; the database
stays in the local `data/` folder unless you set `FORMULABASE_DATA_DIR`.
