# Homeance Backend (FairShare POC)

Here's our working FairShare Proof of Concept and what we learnt building it:

- **How FairShare Works:** https://fairshare-poc.vercel.app/learn
- **Try the FairShare POC:** https://fairshare-poc.vercel.app/poc
- **API:** https://fairshare-poc.vercel.app/docs
- **Tech Research & What we learnt:** [docs/poc-learnings.md](docs/poc-learnings.md)
- **Tech Design:** [docs/architecture.md](docs/architecture.md)

Python + FastAPI + SQLite backend for our Homeance FairShare chore division POC.

It handles the 4-step household flow:
1. Seed chore durations from our Eurostat HETUS (`tus_00age` 2010) room catalogue
2. Generate a Week-1 50/50 split by weekly minutes
3. Collect completion feedback (actual minutes + Enjoy it / Like it / Neutral / Rather skip it / Dislike it) and update durations with EMA
4. Rebalance Week 2 with our Kajibuntan WEF1 solver to minimise total effort and rotate disliked chores.

---

## 1. What you need to install

- **Python 3.9+**: Check with `python3 --version` in your terminal. Install from [python.org](https://www.python.org/downloads/) or `brew install python` on a Mac.
- **IDE**: PyCharm, VS Code, or WebStorm all work fine. If you use PyCharm, set the project Python interpreter to `.venv/bin/python` so imports show no red underlines.
- **Database**: Nothing extra to install. Python already includes `sqlite3` out of the box, so `homeance.db` and its 8 tables are created automatically the first time you start the server.
- **Python libraries**: All listed in `requirements.txt` and installed inside your virtual environment (`fastapi`, `uvicorn[standard]`, `pydantic`, `httpx`, `pytest`).

---

## 2. Run the backend locally

Clone the repo and run it with one command (Mac / Linux):

```bash
git clone https://github.com/l3blonde/fairshare-poc.git
cd fairshare-poc
rm -rf .venv && python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt && uvicorn main:app --reload --port 8000
```

*(On Windows PowerShell, activate the venv with `.venv\Scripts\Activate.ps1` instead of `source .venv/bin/activate`.)*

Once the server is running, open:
- **5-Step POC Demo:** `http://127.0.0.1:8000/poc`
- **Swagger API Docs:** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/health`

*(Note: `homeance.db` is ignored by Git so everyone gets their own fresh local database. To reset your test data at any time, call `POST /api/dev/reset` or delete `homeance.db` and restart.)*

---

## 3. Run the tests and terminal demo

Make sure your virtual environment is active, then run:

```bash
# Run the 7 automated tests
python -m pytest -v

# Run a quick end-to-end terminal demo without opening a browser
python demo_poc.py
```

If you use PyCharm, you can also run the requests step by step in `test_main.http`.

---

## 4. Connect FastAPI to the frontend

You do not need an API key to connect the frontend and backend locally.

1. Keep this backend running on `http://127.0.0.1:8000`.
2. Start the frontend on `http://localhost:3000`.
3. In the frontend folder, create a `.env.local` file with:

```env
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```

4. Call the API from Next.js using `fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/...`)`.

CORS is already configured in `app/main.py` for `http://localhost:3000` and `http://127.0.0.1:3000`. The main endpoints the frontend uses are:
- `GET /api/chores/templates` — load the 17-room Eurostat chore catalogue
- `POST /api/fairshare/starter-plan` — create a household and Week-1 50/50 split
- `POST /api/chores/{chore_id}/complete` — save actual minutes (EMA) and partner feelings
- `POST /api/fairshare/rebalance` — calculate and save the Week-2 Kajibuntan WEF1 plan
- `GET /api/households/current` — fetch the full current state for the active household

---

## 5. Folder structure

- `app/api/` — FastAPI routers (HTTP endpoints only, no business logic)
- `app/schemas/` — Pydantic v2 request and response models
- `app/services/` — chore catalogue, EMA learning, Kajibuntan WEF1 solver, and Joy Jar logic
- `app/db/` — SQLite setup, queries, repository, and domain event logging (`sqlite3`)
- `app/static/` — minimal monochrome 5-step POC UI served at `/poc`
- `docs/architecture.md` — Clean Architecture and 8-entity database Mermaid diagrams
- `docs/poc-learnings.md` — 2026 tech research, team split, and POC results & learnings
- `tests/` — pytest suite covering the catalogue, chores, FairShare maths, and rewards
