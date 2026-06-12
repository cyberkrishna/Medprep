# MedPrep Analytics

Mock test and performance intelligence platform for medical exam aspirants (NEET UG/PG, NEXT, INI-CET, AIIMS, USMLE, PLAB). Assessment-focused: realistic timed mock tests, server-side scoring, and analytics that surface weak topics and performance trends.

## Stack

- **Frontend** — React 18, Vite, TypeScript, Tailwind CSS, Recharts
- **Backend** — FastAPI (Python 3.12), Motor (async MongoDB driver)
- **Database** — MongoDB
- **Auth** — Google Identity Services → backend-issued JWT, role-based access (student / admin)

## Project layout

```
medprep/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, lifecycle
│   │   ├── config.py            # env-driven settings
│   │   ├── database.py          # Motor client + index creation
│   │   ├── core/                # JWT, Google verification, auth dependencies
│   │   ├── models/schemas.py    # all Pydantic schemas + enums
│   │   ├── routers/             # auth, questions (admin), tests, analytics
│   │   └── services/            # test generation, scoring, analytics, CSV/XLSX import
│   └── scripts/seed.py          # load seed/sample_questions.csv into Mongo
├── frontend/
│   └── src/
│       ├── api/client.ts        # typed fetch wrapper with JWT injection
│       ├── auth/AuthContext.tsx # Google sign-in + session restore
│       └── pages/               # Login, Dashboard, CreateTest, TestAttempt,
│                                # Results, Analytics, AdminQuestions
├── seed/sample_questions.csv    # import format example (all 5 question types)
└── docker-compose.yml           # Mongo + backend
```

## First-time setup

### 1. Auth: dev mode now, Google later

For local development you can skip Google entirely: set `AUTH_DEV_MODE=true` in `backend/.env` and `VITE_DEV_AUTH=true` in `frontend/.env`. The login page then shows an email/name form (`POST /api/auth/dev`) that issues the same JWTs — an email listed in `ADMIN_EMAILS` gets the admin role.

For production, create an OAuth client (type: Web application) at the Google Cloud Console → APIs & Credentials. Add `http://localhost:5173` to **Authorized JavaScript origins**, put the client ID in both `.env` files, and set `AUTH_DEV_MODE=false` (the `/api/auth/dev` endpoint then returns 404). The Google sign-in path is fully wired; it only needs the client ID.

### 2. Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # fill in GOOGLE_CLIENT_ID, JWT_SECRET, ADMIN_EMAILS
```

Start MongoDB (locally installed, or `docker compose up mongo -d` from the repo root), then:

```bash
python -m scripts.seed                    # load the 10 sample questions
python -m scripts.load_medmcqa --count 5000   # load previous-year questions (MedMCQA)
uvicorn app.main:app --reload             # API on http://localhost:8000, docs at /docs
```

`load_medmcqa` pulls AIIMS/NEET-PG previous-year recall questions from the MedMCQA dataset (Hugging Face) with explanations and subject/topic tags. Re-runs are idempotent (`source_id` dedup). The dataset has no difficulty labels, so difficulty is assigned by a deterministic hash (30/45/25 easy/medium/hard) until curated labels replace it.

### Previous-year NEET papers

Several loaders populate the **NEET UG** bank with real previous-year papers. All are idempotent (`source_id` dedup):

```bash
python -m scripts.load_neet_ug                 # NEET-UG biology MCQs (English, HF dataset)
python -m scripts.load_neet_nta                # NTA NEET 2020+2021 official papers (multilingual)
# Year-by-year extraction from question-paper PDFs in seed/pw_pdfs/:
python -m scripts.load_neet_pdf --paper seed/pw_pdfs/neet2024_1.pdf --key seed/pw_pdfs/ans_T3_careerpoint.pdf --code T3 --year 2024 --pattern neet200 --answers external
python -m scripts.load_neet_pdf --paper seed/pw_pdfs/neet2019.pdf --code P1 --year 2019 --pattern neet180 --answers inline
python -m scripts.load_neet_pdf --paper seed/pw_pdfs/neet2018.pdf --code AA --year 2018 --pattern neet180 --answers table
python -m scripts.load_neet_pdf --paper seed/pw_pdfs/neet2016.pdf --code AA --year 2016 --pattern neet180 --answers table
```

`load_neet_pdf` extracts NTA-booklet-format papers with column-aware text extraction (crops each page into left/right columns to preserve reading order), splits questions by their 1..N numbering, parses the four options, and tags subject by question-number range. It supports both the **200-question** format (2021–2024: Physics 1‑50, Chemistry 51‑100, Botany 101‑150, Zoology 151‑200) and the **180-question** format (2013–2020: 45/45/45/45), and three answer-key sources: a separate key PDF (`external`), a `Q.No/Ans` table embedded in the paper (`table`), or `Ans. (n)` after each question (`inline`). Questions are flagged `extraction: "pdf"` and `needs_review: true` — Physics/Chemistry scientific notation can be garbled by PDF text extraction, while Biology extracts cleanly.

**Loaded years:** 2016, 2018, 2019, 2024 (from PDFs, with verified answer keys) and 2020, 2021 (NTA datasets). 2015/2017/2022 are scanned image PDFs (would need OCR; quality is poor on equations).

### Practice questions with solutions (2023)

```bash
python -m scripts.load_neet_2023 --dry   # validate pairing only
python -m scripts.load_neet_2023         # load
```

`load_neet_2023` parses the 2023 "NEET Solved Paper" compilation, which carries a worked **solution** for every question (loaded as the question's `explanation`). Because that format interleaves questions and answer keys, each (question, solution) pair is **validated by keyword overlap** between the stem and the solution — pairs that don't clearly match are dropped rather than risk attaching a wrong answer. Yields ~136 practice questions with solutions across Botany/Zoology/Physics/Chemistry, tagged `practice` + `with-solution`.

Every question carries its `year`, which is shown in the test runner and results review (e.g. "NEET 2024").

### 3. Frontend

```bash
cd frontend
npm install
cp .env.example .env            # set VITE_GOOGLE_CLIENT_ID (same client ID)
npm run dev                     # http://localhost:5173 (proxies /api to :8000)
```

Sign in with a Google account listed in `ADMIN_EMAILS` to see the **Question bank** admin tab; any other account is a student.

## How the security model works

The client is never trusted with anything score-relevant:

- **Test generation is server-side.** `POST /api/tests` samples questions in MongoDB (`$sample`) against the locked filters and stores the chosen question IDs in the session document. The response contains questions **without** `correct_answers` or `explanation`.
- **Scoring is server-side.** `POST /api/tests/{id}/submit` loads the locked question list, validates selected option keys, applies per-type scoring (all-or-nothing for multiple-correct), and writes the attempt + a per-question `answer_log`.
- **Timing is server-side.** The countdown shown in the UI is derived from the server-issued `end_time`. The frontend auto-submits at zero; the backend independently rejects answers arriving past `end_time + grace` (default 30 s) and scores the session as expired.
- **Submission is idempotent.** A session can be submitted exactly once; resubmits return 409.

## Analytics design

Every scored answer becomes one `answer_log` document (`user_id, subject, topic, difficulty, is_correct, skipped, submitted_at`). All analytics are aggregation pipelines over this collection, which keeps queries fast and makes adding new dimensions (exam-wise, time-windowed, cohort) trivial.

**Weak topic rule (from the spec):** accuracy < 60% **and** ≥ 5 attempts. Both thresholds are configurable in `backend/app/config.py`.

## Bulk import format

CSV or XLSX with the header row (see `seed/sample_questions.csv`):

```
question_text, option_a..option_e, correct_answers ("A" or "A|C"), explanation,
exam_type, subject, topic, subtopic, difficulty, question_type, tags ("t1|t2"),
year, image_url, assertion, reason
```

Rows are validated independently — the import report lists failed rows with reasons, and good rows still insert.

## Extension points already stubbed

- **Negative marking / exam blueprints** → `backend/app/services/scoring.py` → `marks_for()` is the single place to add `+4/-1` NEET-style rules.
- **Personalized tests from weak topics** → `generate_test()` already accepts topic filters; a "practice my weak topics" button only needs to pass `analytics.weak_topics` into the existing request.
- **Image uploads (Cloudinary)** → `image_url` is plumbed end-to-end; add a signed-upload endpoint and store the returned URL.
- **Multilingual** → question documents can grow a `translations` map keyed by language code without schema migration (MongoDB).

## Production notes

- Set a strong `JWT_SECRET`; never ship the default.
- Serve the built frontend (`npm run build`) behind Nginx and reverse-proxy `/api` to uvicorn.
- Add MongoDB authentication and run it on a private network.
- Consider short-lived JWTs with refresh tokens before launch (current default is 24 h).
