# Verification

Run on 30 November 2026 from the reconstructed source and public packages.

| Check | Result | What it covers |
| --- | --- | --- |
| `python -m pytest -q` in `backend` | 20 passed | Workspace auth, expiry, hashing and isolation. Seed reports, assignment and notes. Location confirmation and uncertainty, relationship thresholds and conflicts, road graph and overrides. Audio validation, language detection, pending-turn replay, localized prompts and static aid transitions. An early human request remains visible if reply translation fails. |
| `npm run build` in `frontend` | Passed | Vite production HTML, CSS, JavaScript, favicon and self-hosted font assets. |
| `npm test` in `frontend` | 6 passed | Three Chromium workflows each at desktop and Pixel 7 viewports. The tests recorded actual-duration synthetic input with MediaRecorder, checked WAV conversion and mic track cleanup, and confirmed no language hint was sent. They exercised automatic Tamil follow-up, a short English reply without a language switch, pending retry after reload, and accepted-state preservation after playback failure. The operator flow verified assignments, links, retained uncertainty and the route count change. |
| Docker Compose and `python smoke_live.py` in the app container | Passed | The non-root app served the production frontend and a PostgreSQL 16-backed health endpoint. Separate workspaces, a stored assignment and note, persisted uncertainty and two-to-one route recalculation passed. |

The first container build encountered the managed environment's TLS proxy. The successful rerun passed the host trust bundle through the optional BuildKit secret, leaving TLS verification enabled. Build-cache cleanup addressed storage pressure on the managed Docker host. The trust bundle, local verification password and local Compose override are outside the deliverables. The backend suite emitted an AnyIO compatibility deprecation warning from Starlette's test client.

The browser harness mocks Wispr recognition and OpenAI interpretation, translation and speech. The emitted test audio is synthetic. OpenStreetMap tile requests are intercepted in the browser suite. The fictional overlay, route traversal and dashboard interactions ran with no tile dependency.

## Checks requiring outside access or unavailable source

- There were no supplied provider keys. Live Wispr REST request compatibility and language detection, live OpenAI structured interpretation and translation, and live TTS audio and pronunciation remain unverified. The Wispr request follows the supplied endpoint and Base64 WAV contract. Public Wispr materials did not establish the precise response fields for that endpoint. Verify your account access and response contract before a live rehearsal. [Wispr for developers](https://wisprflow.ai/developers) · [OpenAI speech guide](https://platform.openai.com/docs/guides/text-to-speech)
- Pixel 7 is browser emulation. Physical microphones, Android and iOS audio routing and autoplay, and live OpenStreetMap tile rendering were not checked here.
- The Render Blueprint was not applied. No judge URL or paid resources were created. The demonstration first-aid content has no clinical or translation review.
- The specification included no attachment. Original-lockfile or source equality, exact build asset names, historical tests, reference PNGs and incidental OS metadata could not be compared. The supplied tests were reconstructed from the described coverage. Run results in this document are from this reconstruction. The project uses the conventional spellings `compose.yaml`, `START-HERE.md` and `docs/architecture.md`.
