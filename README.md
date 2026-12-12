# Roman-Urdu Text-to-SQL Analytics Assistant (Olist e-commerce)

Ask questions like *"Kitne orders deliver ho chuke hain?"* and get SQL, results, a Roman Urdu explanation and an auto chart.
The project also **measures how reliable** LLM-generated SQL is, with an ablation study over six prompt/pipeline designs.

Course: Introduction to Data Science Lab, Bahria University Karachi. Team: Ali Arsalan Siddiqui, Ansa Batool.

## Structure
```
src/          config, db, validator (SELECT-only), schema_context, prompts, fewshot, llm (Gemini/Groq/Ollama), pipeline, service, load_data
sql/          schema.sql, readonly_role.sql
backend/      FastAPI (/ask {question, explain, lang: ur|en}, /health, /examples?lang=, /warmup) + rate limit
frontend/     streamlit_app.py  and  index.html (static, for Vercel)
evaluation/   questions.json (62 questions in Roman Urdu AND English + gold SQL), compare, run_experiments, analyze, error_analysis, verify_gold
notebooks/    01 profiling+EDA, 02 results analysis
tests/        validator, comparison, prompts, pipeline (mock LLM), gold-SQL sanity, leakage
docs/         evaluation_protocol.md
```

## Setup (all free)
1. `python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`
2. Create a free PostgreSQL on **Supabase** or **Neon**; copy `.env.example` to `.env`, fill `DATABASE_URL_ADMIN` (use the direct / session connection, not the transaction pooler, for loading).
3. Get a free LLM key (Google AI Studio for Gemini, or Groq). Set `LLM_PROVIDER`, `LLM_MODEL`, key, and `LLM_RPM` from the provider's *current* limits. Model names change; override `LLM_MODEL` if needed. Offline option: Ollama.
4. Download the data (see `data/README.md`), then `python -m src.load_data --ro-password 'Your-Strong-Pass-1'`. Put the read-only URL (user `text2sql_ro`) in `DATABASE_URL_RO`.
5. Verify the gold SQL on real data: `python -m evaluation.verify_gold`.

## Run the experiments
```
python -m evaluation.run_experiments --configs all --runs 3      # both languages (Roman Urdu + English), resumable, cached
# add --languages roman_urdu to run only one language; analyze/error_analysis take --language english|roman_urdu
python -m evaluation.analyze                                     # CIs, McNemar, tables, figures -> images/
python -m evaluation.error_analysis                              # results/error_analysis.csv (add manual_category)
```
Try `--qids E01,E02,M01 --runs 1` first to check quotas.

## Run the app
```
uvicorn backend.main:app --reload --port 8000
streamlit run frontend/streamlit_app.py        # BACKEND_URL set -> uses API; empty -> in-process (English / Roman Urdu switch in the sidebar)
```
Static UI (English / Roman Urdu toggle, dark mode, chart, copy-SQL, recent questions): edit `frontend/config.js` with your backend URL and open `frontend/index.html` (or deploy `frontend/` on Vercel).

## Deploy
* Backend: Render free web service (`render.yaml`); set `DATABASE_URL_RO`, `GEMINI_API_KEY` in the dashboard. First request after idle is slow (spin-down).
* Frontend: Vercel (`frontend/`) or Streamlit Community Cloud (secrets: `DATABASE_URL_RO`, `GEMINI_API_KEY`, `LLM_PROVIDER`).
* Test: open the public URL, ask a question, then try `DROP TABLE orders` style inputs and an unanswerable question.

## Safety layers
Validator (single SELECT, forbidden keywords/functions, no system schemas, optional sqlglot table whitelist) -> row-limit wrapper -> read-only DB role -> `READ ONLY` transaction -> statement timeout -> per-IP rate limit. Secrets live only in environment variables.

## Tests
`pytest -q` (the pipeline tests use a mock LLM and SQLite; they need no keys).

## Honest status notes
* Code was unit-tested on synthetic data in a sandbox without network. **Not yet run against real Olist/PostgreSQL or a live LLM**: run `verify_gold` first and expect small fixes (gold-query ties, model names, quotas).
* No accuracy numbers are claimed; they must come from your experiments.
* Add the final `report.pdf` and the deployed URL here.
