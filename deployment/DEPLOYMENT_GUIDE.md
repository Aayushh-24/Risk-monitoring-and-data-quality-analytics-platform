# Deployment Guide

## A. Push to GitHub

```bash
cd risk-monitoring-analytics-platform
git init
git add .
git commit -m "Initial commit: Risk Monitoring & Data Quality Analytics Platform"
git branch -M main
git remote add origin https://github.com/<your-username>/risk-monitoring-analytics-platform.git
git push -u origin main
```

The bundled `.gitignore` already excludes `__pycache__/`, virtual environments, and (optionally) the generated CSV/DB files -- if you want the demo to work immediately for anyone who clones the repo (recommended), **comment out** the `data/db/*.db`, `data/raw/*.csv` and `data/clean/*.csv` lines in `.gitignore` before your first commit so the pre-populated demo data ships with the repo.

## B. Deploy to Streamlit Community Cloud

1. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
2. Click **New app** -> select your repository and branch.
3. Set **Main file path** to:
   ```
   dashboard/app.py
   ```
4. Under **Advanced settings**, set the Python version to match your local environment (3.11+ recommended).
5. Click **Deploy**.

Because `ensure_data_ready()` in `dashboard/common.py` automatically runs the full pipeline on first load if the database tables don't exist, the app will self-initialize even on a totally fresh deploy with no database -- no manual setup step required on Streamlit Cloud.

### Secrets / environment variables (optional -- only needed for production Postgres)

In the Streamlit Cloud app settings -> **Secrets**, add:

```toml
DATABASE_URL = "postgresql+psycopg2://user:password@host:5432/risk_platform"
```

`src/config.py` reads `DATABASE_URL` from the environment; Streamlit Cloud injects values from the Secrets manager as environment variables automatically.

## C. Running against a real PostgreSQL instance (e.g. Render, Supabase, RDS)

1. Provision a Postgres instance and grab its connection string.
2. Apply the schema and views:
   ```bash
   psql "$DATABASE_URL" -f sql/01_schema.sql
   psql "$DATABASE_URL" -f sql/02_views.sql
   ```
3. Export `DATABASE_URL` locally (or set it in Streamlit Cloud secrets) and re-run the pipeline:
   ```bash
   export DATABASE_URL="postgresql+psycopg2://user:password@host:5432/risk_platform"
   python scripts/run_pipeline.py
   ```
4. Deploy / restart the Streamlit app -- it will now read and write through Postgres instead of the bundled SQLite file.

## D. Local Docker (optional)

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN python scripts/run_pipeline.py
EXPOSE 8501
CMD ["streamlit", "run", "dashboard/app.py", "--server.port=8501", "--server.address=0.0.0.0"]
```

```bash
docker build -t risk-monitoring-platform .
docker run -p 8501:8501 risk-monitoring-platform
```

## E. Post-deploy checklist

- [ ] `streamlit run dashboard/app.py` loads with no exceptions locally
- [ ] `python tests/test_dashboard_pages.py` passes (all 5 pages, zero uncaught exceptions)
- [ ] `python scripts/run_pipeline.py` runs clean and writes a fresh `reports/generated/run_manifest.json`
- [ ] If using Postgres in production, `sql/01_schema.sql` and `sql/02_views.sql` have been applied
- [ ] `.streamlit/config.toml` theme renders as expected (ink sidebar, off-white canvas)
- [ ] CSV export buttons work on every page (Trigger Monitoring, Closure Tracking, Data Quality, Audit Center)
