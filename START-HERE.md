# Start here

SunoSignal is a fictional disaster-assistance exercise. Use invented reports. The control room, Lotus Hospital, and all response teams are simulated.

## Run the exercise

From this folder, with Docker and Docker Compose installed:

```sh
cp .env.example .env
```

Set `POSTGRES_PASSWORD` in `.env` to a long random alphanumeric value. The control room works with blank provider keys. To enable the microphone with Groq, set `GROQ_API_KEY` in the same file. With Groq unset, use `OPENAI_API_KEY`. Set `WISPR_API_KEY` to use Wispr instead of OpenAI for transcription. `TTS_API_KEY` is optional.

```sh
docker compose up --build -d --wait
docker compose exec -T app python smoke_live.py
```

Visit [http://127.0.0.1:8000](http://127.0.0.1:8000). Open **Control room** to inspect the five fictional reports. To rehearse voice intake, choose **Community**, read the consent text, and allow microphone access after tapping record.

```sh
docker compose logs -f app db
docker compose down
```

`docker compose down` retains the named database volume. If you change the password after PostgreSQL initializes, update the existing database role as well as `.env`.

See [README.md](README.md) for SQLite development, automated checks, privacy, and Render deployment. See [the voice rehearsal](docs/voice-demo.md) for example dialogue and [verification](docs/verification.md) for checks executed in this reconstruction.
