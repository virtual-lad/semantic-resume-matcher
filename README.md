# Semantic Resume & Job Matching System

A Django semester project demonstrating **semantic similarity search with a vector database (Qdrant)**.

Users upload a resume PDF or paste their skills as text. The system converts the input into a 384-dimensional embedding using SentenceTransformers, queries Qdrant for the most cosine-similar jobs, and shows the top 5 matches with similarity scores.

The vector database is the star of the show - no keyword fallbacks, no fake search.

---

## 1. What this project teaches

### Embeddings
An embedding is a fixed-length list of numbers (a vector) that represents the *meaning* of a piece of text. We use the `all-MiniLM-L6-v2` model from SentenceTransformers, which maps any sentence into a 384-dimensional vector. Sentences with similar meaning end up close together in this 384-dimensional space - even if they share no words.

### Vector databases
A vector database stores these vectors and lets you search them by **similarity** instead of by exact match. Given a query vector, it efficiently finds the nearest neighbours among millions of stored vectors. We use **Qdrant**, an open-source vector DB written in Rust.

### Cosine similarity
The way we measure "closeness" between two vectors. Cosine similarity ignores vector length and only looks at the angle between them: `cos(θ) = (a · b) / (|a| × |b|)`. It ranges from `-1` (opposite) to `1` (identical). For our jobs/resumes, scores are usually in `[0, 1]`. We display them as percentages.

### Why semantic search beats keyword search
A keyword search for "Python backend" wouldn't match a job titled "Server-side Django Engineer" even though the meaning is identical. A semantic search using embeddings *would* - because both sentences land near each other in vector space.

### Why Qdrant
- Open-source, runs in a single Docker container.
- Native cosine distance support.
- A Python client that's simple to use.
- A web dashboard at `http://localhost:6333/dashboard` for inspecting collections.

---

## 2. Tech stack

| Layer | Tool                                                               |
|---|--------------------------------------------------------------------|
| Web framework | Django 5 (no DRF)                                                  |
| Templates | Django Templates + Bootstrap 5 (via CDN[Content Delivery Network]) |
| Relational DB | PostgreSQL                                                         |
| Vector DB | Qdrant (local Docker)                                              |
| Embeddings | `sentence-transformers` (`all-MiniLM-L6-v2`)                       |
| PDF parsing | PyMuPDF (`fitz`)                                                   |
| Rate limiting | `django-ratelimit`                                                 |
| Config | `python-dotenv`                                                    |

---

## 3. Project structure

```
.
├── manage.py
├── requirements.txt
├── .env.example
├── resume_matcher/         # Django project (settings, root URLs)
├── core/                   # Home page
├── resumes/                # Upload, list, delete, text-match
├── jobs/                   # Public list + detail (CRUD via /admin/)
├── matching/               # Shared match-results template
├── services/               # ★ All vector-DB & embedding logic
│   ├── embeddings.py
│   ├── qdrant_service.py
│   ├── pdf_parser.py
│   ├── matcher.py
│   └── retention.py
├── templates/              # base.html + 429.html
├── static/
└── media/resumes/          # Uploaded PDFs (auto-deleted after 24h)
```

`services/` keeps the views thin. Read those four files to understand the whole project.

---

## 4. Setup

### Prerequisites
- Python 3.10+
- PostgreSQL 14+
- Docker (for Qdrant)

### Step 1 - Start Qdrant
```bash
docker run -d --name qdrant -p 6333:6333 -p 6334:6334 qdrant/qdrant
```
Dashboard: <http://localhost:6333/dashboard>

### Step 2 - Create the Postgres database
```bash
sudo -u postgres psql
postgres=# CREATE DATABASE resume_matcher;
postgres=# CREATE USER postgres WITH PASSWORD 'postgres';   -- if not already set
postgres=# GRANT ALL PRIVILEGES ON DATABASE resume_matcher TO postgres;
postgres=# \q
```

### Step 3 - Python environment
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

> Heads-up: the first time the app runs, `sentence-transformers` downloads the
> `all-MiniLM-L6-v2` model (~90 MB) into your cache. Subsequent runs are instant.

### Step 4 - Configure environment
```bash
cp .env.example .env
# Edit .env: at minimum set SECRET_KEY and confirm Postgres creds.
```

### Step 5 - Migrate and seed
```bash
python manage.py makemigrations jobs resumes     # generates migration files for Job + Resume
python manage.py migrate                         # applies all migrations
python manage.py createsuperuser                 # for /admin/
python manage.py seed_jobs                       # inserts ~45 sample jobs into Postgres + Qdrant
```

> If you forget `makemigrations` you'll see errors like
> `relation "resumes_resume" does not exist` the first time a view touches
> the Resume or Job tables. The fix is just to run the two commands above
> and retry.

### Step 6 - Run
```bash
python manage.py runserver
```
Open <http://localhost:8000>.

---

## 5. Using the app

- **Home**: choose "Upload Resume" or "Enter Skills".
- **Upload Resume**: pick a PDF. The system extracts text, embeds it, stores everything, and redirects to the top-5 matches.
- **Enter Skills**: paste skills/experience text (min 30 chars). Stateless - nothing is stored.
- **Jobs**: browse all jobs. Admins add/edit/delete jobs via `/admin/`.
- **Match results**: each card shows similarity %. Anything above 60% is a strong semantic match.

---

## 6. Auto-deletion of resumes

Because the app has no authentication, uploaded PDFs are treated as ephemeral:

- **TTL**: 24 hours from upload (`RESUME_TTL_HOURS` in `.env`).
- **Global cap**: at most 50 stored resumes (`MAX_STORED_RESUMES`). Oldest is purged when a new upload would exceed the cap.
- **Lazy purge**: the upload view runs the purge before processing - so even without cron the system self-cleans.
- **Cron (optional, recommended)** - purge hourly:
  ```cron
  0 * * * * /path/to/.venv/bin/python /path/to/manage.py purge_old_resumes
  ```
- **Manual**: `python manage.py purge_old_resumes`

A purge removes the PDF file, the database row, **and** the Qdrant point in lockstep.

---

## 7. Spam protection

Per-IP rate limits (via `django-ratelimit`):
- Resume uploads: **10 / hour**
- Text-input matches: **30 / hour**

Exceeding either returns a friendly 429 page.

---

## 8. How matching works (the algorithm)

1. Take the input text (resume text or pasted skills).
2. Encode it into a 384-dim vector with `all-MiniLM-L6-v2`.
3. Query the Qdrant `jobs` collection with cosine distance, `limit=5`.
4. Qdrant returns the top 5 hits sorted by score (highest first).
5. For each hit, fetch the `Job` row from Postgres by its `qdrant_point_id` and display it with its similarity percentage.

That's it. No keyword tricks. The relevance comes entirely from the geometry of the embedding space.

See `services/matcher.py` for the commented implementation.

---

## 9. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `relation "resumes_resume" does not exist` (or `jobs_job`) | Migrations not generated. Run `python manage.py makemigrations jobs resumes && python manage.py migrate`. |
| First request hangs ~10s | `sentence-transformers` is downloading the model. One-time. |
| "Vector service unavailable" alert | Qdrant container isn't running. `docker start qdrant`. |
| `psycopg.OperationalError` on `migrate` | Postgres credentials in `.env` don't match. |
| Matches look weak (<40%) | Add more diverse jobs via `/admin/` - the seed set may not cover your input. |
| Resumes vanished | Expected - 24h TTL. |

---

## 10. License

Copyright © 2026 Junaid Tariq (F24BDOCS1M01235)

Permission is hereby granted to use, copy, modify, and evaluate this software
for academic, educational, and non-commercial purposes only.

You are NOT allowed to:
- use this project for commercial purposes
- redistribute it as your own work without attribution
- claim ownership of the original implementation

This project is provided "as is" without any warranties.