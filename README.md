# SunoSignal

## [▶ Watch the SunoSignal demo on YouTube](https://youtu.be/zpZ7d4wiOus)

SunoSignal is a voice-only prototype for an India disaster-assistance exercise. A caller records a fictional account, answers spoken questions, and confirms a read-back. The control room reviews original accounts and translations, records simulated case updates, links related reports, and sees potential disruption to two exercise routes to fictional Lotus Hospital.

Start with [START-HERE.md](START-HERE.md). No live emergency service, hospital or clinician participates. The first-aid examples are unapproved demonstration scripts. No clinical or translation sign-off was obtained.

## Docker Compose

Requirements are Docker with BuildKit and Docker Compose v2. From the project root:

```sh
cp .env.example .env
```

Edit `.env`. Choose a long random **alphanumeric** `POSTGRES_PASSWORD` so it can be used in the Compose database URL. For a Groq voice exercise set `GROQ_API_KEY`. Groq handles transcription and interpretation, and the browser reads replies using an available voice. With Groq unset, set `OPENAI_API_KEY` for transcription, interpretation, and spoken replies. Add `WISPR_API_KEY` to use Wispr for transcription. A separate `TTS_API_KEY` is optional and otherwise uses the OpenAI key. Defaults are `gpt-4o-mini`, `tts-1`, and `alloy`. Keep the keys out of Git, shell output, and shared files. The header reports whether keys are present. Valid credentials, assigned API access, and supported languages must be checked with the providers.

```sh
docker compose up --build -d --wait
docker compose ps
docker compose exec -T app python smoke_live.py
docker compose logs -f app db
```

The UI and API share [http://127.0.0.1:8000](http://127.0.0.1:8000). The PostgreSQL port is internal. Boot waits for database health, and `/api/health` checks the database and reports its dialect. Leave voice keys blank to use the seeded control room. The smoke test uses temporary fictional workspaces and deletes its records.

```sh
docker compose down
```

This stops the exercise and keeps PostgreSQL data in the `pgdata` volume. If builds run behind a trusted organization-issued TLS proxy, the Dockerfile accepts an optional BuildKit secret called `build_ca` containing a PEM bundle for the package download steps. Pass that bundle through a local Compose build-secrets override. TLS verification is enabled.

## SQLite development and tests

Use Python 3.12 and Node 22 or newer. Set provider variables only in the backend environment if running live voice. The following POSIX commands assume the project root:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --index-url https://pypi.org/simple -r backend/requirements.txt
(cd backend && python -m pytest -q)
(cd frontend && npm ci && npm run build)
```

Serve the production build via FastAPI using SQLite:

```sh
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The app uses `backend/sunosignal.db` when run from that directory with no database URL. For React hot reload, keep the backend running and use `cd frontend && npm run dev` in a separate root shell. The Vite server proxies API calls to `127.0.0.1:8000` by default. When running production with Uvicorn directly, set its port with `--port`. The image reads `PORT` automatically.

Run the desktop and Pixel 7 browser tests from the project root after building:

```sh
. .venv/bin/activate
cd frontend
npx playwright install chromium
npm test
```

The suite runs its own loopback-only backend and mocks outgoing provider requests. On Linux, if supported system Chromium is already installed, use `CHROMIUM_EXECUTABLE=/usr/bin/chromium npm test`. Set `SUNOSIGNAL_PYTHON` to the Python executable if dependencies were installed outside the active shell. No human microphone is used. Tests generate a temporary synthetic recording and check actual duration and WAV format.

## Run a judge rehearsal

- Open **Community**. Consent to exercise audio processing, record, then tap stop. Follow the next spoken prompt. The read-only transcript shows each turn and there is a replay control if browser audio fails.
- Say yes during the final read-back to confirm. Correct any inaccurate details aloud and wait for the updated read-back. Ask for status after a simulated operator has updated the case.
- Open **Control room** in the same browser workspace to review cases, log notes, acknowledge a human request, assign a simulated team, and resolve. Confirming the two overlapping flood reports preserves both original accounts and counts.
- The seeded map starts with two affected routes. Under **Record exercise road condition**, select School Road and Clear, add a note, then save. One route remains affected. The uncertain voice report remains stored and visible.
- Use **Reset exercise** to restore the five starting cases or **Delete my data** to remove the current workspace. Use a separate browser profile for a second isolated judge workspace.

See [voice-demo.md](docs/voice-demo.md) for suggested rehearsal dialogue.

## Host with the Render Blueprint

The repository root contains `render.yaml` for a free Docker web service and a free managed PostgreSQL 16 instance in Singapore. The web service sleeps after 15 minutes of inactivity, and the free database expires after 30 days. Open the HTTPS app before a live demo to allow it to wake up. [Render Blueprint reference](https://render.com/docs/blueprint-spec) · [Render free tier limits](https://render.com/docs/free)

1. Create a personal GitHub repository. Put the **contents** of this project at its root so `render.yaml` and `Dockerfile` are at the top level. Commit the lockfile and source. Verify `.env` is ignored and exclude databases, dependency directories and test outputs.
2. In Render, choose **New > Blueprint**, connect your repository, and review the plan and database changes. Supply `GROQ_API_KEY` in Render’s environment settings. For OpenAI mode, leave Groq empty and add `OPENAI_API_KEY` manually. To use a separate speech key, add `TTS_API_KEY` to the web service environment there.
3. Apply the Blueprint when ready. Render supplies `DATABASE_URL` through its private connection and an HTTPS URL for the web service. Keep one instance and one Uvicorn worker.
4. Check the host-supplied HTTPS URL and `/api/health`. If voice is enabled, rehearse with fictional speech before sharing. Share the root URL without an identifier or token. The hosted service runs independently of your laptop.

Use HTTPS for microphone access outside loopback. The Blueprint was not applied in this reconstruction.

## Workspaces, data and costs

- A browser receives a random bearer token stored locally. The database stores only its SHA-256 hash. API operations scope records to the authenticated workspace. The root share URL contains no token. Both citizen and operator screens are available to that browser in this exercise.
- Workspaces expire 24 hours after creation. Expired tokens stop working immediately. Expired rows are purged on subsequent workspace creation. Reset deletes its conversations, edits, links and overrides before restoring fixtures. Delete removes the current workspace records and token. Neither action resets another browser's records. Clear local site data or use a different profile to separate browsers.
- The application retains the spoken transcript, English translation, structured fields and state. A pending recognized transcript is retained for retry. Raw audio is held in memory for processing and is sent to the configured transcription provider (Groq, Wispr, or OpenAI) on consent. Transcripts go to Groq or OpenAI for interpretation. In Groq mode the browser reads replies, and in OpenAI mode reply text goes to the speech endpoint. Workspace deletion covers only the app database. Review the provider account settings and policies before sharing the demo. [Wispr privacy](https://wisprflow.ai/privacy) · [OpenAI data controls](https://platform.openai.com/docs/guides/your-data)
- The app allows 12 conversations per workspace, 40 accepted turns per conversation, and up to 120 provider calls per workspace. Reset leaves the spent provider allowance intact. The process limits workspace creations to 30 and outbound provider calls to 120 per rolling five minutes. Failed provider calls count. The shared in-memory caps require one worker and one instance. Set provider-side spend limits before making the demo available.
- Recording stops at 85 seconds in the UI. The server accepts 0.3 to 90 seconds and caps upload bytes. No geolocation is requested. The map uses OpenStreetMap tiles. The exercise overlay and route list use fictional data and remain available when tiles cannot load. [OpenStreetMap tile policy](https://operations.osmfoundation.org/policies/tiles/)

Further reading: [architecture](docs/architecture.md), [verification and known limits](docs/verification.md), [source assets](docs/previews/README.md).
