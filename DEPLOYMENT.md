# Deploying MedPrep (Vercel + Render + MongoDB Atlas)

Three free services, ~20 minutes. Frontend → **Vercel**, backend → **Render**,
database → **MongoDB Atlas**. Order matters: DB first, backend next, frontend last.

```
 Vercel (React)  ──HTTPS──▶  Render (FastAPI)  ──▶  MongoDB Atlas
 your-app.vercel.app        medprep-api.onrender.com    cluster0.mongodb.net
```

> **Auth note:** these steps deploy with `AUTH_DEV_MODE=true` so anyone can sign
> in with just an email/name — convenient for letting testers in, but **not
> secure**. Don't put real/private data in this deployment. To lock it down
> later, set up a Google OAuth client, set `AUTH_DEV_MODE=false`, and fill
> `GOOGLE_CLIENT_ID` (backend) + `VITE_GOOGLE_CLIENT_ID` (frontend).

---

## 0. Push the code to GitHub

Both Render and Vercel deploy from a Git repo. From the project root:

```bash
git add -A
git commit -m "Prepare for deployment"
# create an empty repo on github.com first, then:
git remote add origin https://github.com/<you>/medprep.git
git push -u origin main
```

---

## 1. MongoDB Atlas (database)

1. Create a free account at <https://www.mongodb.com/cloud/atlas/register>.
2. Build a **free M0 cluster** (any cloud/region).
3. **Database Access** → add a database user (username + password). Save them.
4. **Network Access** → Add IP Address → **Allow access from anywhere**
   (`0.0.0.0/0`) — Render's IPs are dynamic on the free tier.
5. **Connect → Drivers** → copy the connection string. It looks like:
   `mongodb+srv://<user>:<password>@cluster0.xxxxx.mongodb.net/?retryWrites=true&w=majority`
   Replace `<password>` with the real one. This is your `MONGO_URI`.

### Load the question bank into Atlas

From `backend/` with the venv active and your local MongoDB running:

```bash
python -m scripts.copy_to_atlas --target "mongodb+srv://<user>:<password>@cluster0.xxxxx.mongodb.net"
```

This copies all ~6,500 questions to Atlas. (Re-runnable; users/attempts are not copied.)

---

## 2. Render (backend)

1. Create an account at <https://render.com> and connect your GitHub.
2. **New → Blueprint**, pick this repo. Render reads [`render.yaml`](render.yaml)
   and creates the `medprep-api` Docker service.
3. When prompted, fill the secret env vars:
   - `MONGO_URI` → the Atlas string from step 1
   - `ADMIN_EMAILS` → your email (gets the admin question-bank tab)
   - `CORS_ORIGINS` → leave blank for now; set it in step 4 once you have the Vercel URL
   - (`JWT_SECRET` is auto-generated; `AUTH_DEV_MODE=true` and `MONGO_DB=medprep` are preset)
4. Deploy. When it's live, note the URL, e.g. `https://medprep-api.onrender.com`.
   Check `https://medprep-api.onrender.com/api/health` → `{"status":"ok"}`.

> Free Render services sleep after ~15 min idle; the first request then takes
> ~30–60 s to wake. Fine for testing.

---

## 3. Vercel (frontend)

1. Create an account at <https://vercel.com> and connect your GitHub.
2. **Add New → Project**, import this repo.
3. Set **Root Directory** to `frontend` (Vercel auto-detects Vite).
4. Add **Environment Variables**:
   - `VITE_API_BASE` → your Render URL (e.g. `https://medprep-api.onrender.com`)
   - `VITE_DEV_AUTH` → `true`
5. Deploy. You'll get a URL like `https://medprep.vercel.app`.

---

## 4. Connect the two (CORS)

Back in **Render → medprep-api → Environment**, set:

```
CORS_ORIGINS = https://medprep.vercel.app
```

(Add any Vercel preview URLs too, comma-separated, if testers use them.) Save —
Render redeploys. Done.

Open your Vercel URL, sign in with any email (the one in `ADMIN_EMAILS` gets
admin), and share the link with testers.

---

## Troubleshooting

- **CORS errors in the browser console** → `CORS_ORIGINS` on Render doesn't
  exactly match the Vercel origin (scheme + host, no trailing slash).
- **Login/API calls fail** → `VITE_API_BASE` on Vercel is wrong, or the Render
  service is asleep (wait for the first request to wake it).
- **No questions appear** → the `copy_to_atlas` step didn't run, or `MONGO_URI`
  points at the wrong database (`MONGO_DB` must be `medprep`).
- **502/timeout on first load** → Render free tier cold start; retry after a minute.
