# Architecture

## Request and data flow

React and Vite serve the Community and Control room views. In production FastAPI serves the built frontend and API on one origin. SQLAlchemy uses SQLite locally and PostgreSQL in Compose and Render. Each report and conversation is keyed by the workspace UUID and record ID. Workspace authentication hashes the browser's bearer token to look up an unexpired session.

1. The microphone uses MediaRecorder with echo cancellation and noise suppression. The browser stops the tracks when recording ends or the view unmounts. Web Audio resamples the recording to 16 kHz mono and the client packs signed PCM16 WAV. The client and server reject RMS below 0.005. The original numeric threshold and attempt limits were unavailable, so the reconstruction uses 0.005 and up to two attempts per question.
2. The API bounds the streamed request before passing validated WAV to Wispr as Base64 JSON with Bearer authentication. The adapter uses the returned language and transcript and sends no language parameter. Missing or invalid detection prompts the caller to record for longer.
3. A recognized transcript and request ID are persisted first. OpenAI returns a faithful English translation and a Pydantic-validated interpretation. Caller text is untrusted evidence. No output schema field allows coordinates from this interpretation.
4. Python implements transitions and commits a replay receipt, conversation state and report update together. A repeated recording ID returns its saved result without provider calls. A failed interpretation or reply translation retains the transcript and recording request ID for retry. The browser retains raw audio in memory for a recognition retry while the Community view stays open. Once recognition succeeds, a reload can resume with the saved transcript.
5. Speech is requested separately by persisted reply index, with the configured server key. A failure leaves the turn and the textual reply intact. The client stops outstanding playback before opening the microphone. TTS can be retried from the saved prompt.

## Voice workflow

The account opens an early case, with caller confirmation pending. Python asks about immediate danger independently of the injury count. It checks fictional landmark candidates and asks relevant missing questions. Explicit unknowns stay unset. Corrections to locality invalidate the former point. A recognized short reply inherits the ongoing conversation language. The reconstruction uses a 24-character cutoff for switching language on a substantive new account or correction. An active aid scenario stays in its current script language.

An injury can trigger the demonstration offer. A separate scenario confirmation gates each script. Python reads a fixed language-specific step and logs its version and index. Negative answers, unsupported injury situations and unavailable script languages route to a simulated human request. Changed injury types require a new scenario check. A request appears in the case as pending until the simulated operator acknowledges it. Case status is read back from the database.

The final summary names incident type, location, people, children, injuries, immediate danger and assistance. A correction reopens the affected question or produces a new summary. Only a yes in review finalizes the report. A submitted report can still be queried for status.

## Community intelligence

The graph suggests links when categories match, points are at most 350 metres apart and receipts are at most two hours apart. Conflicting people, injuries or road states are shown. Confirming a link preserves both accounts and counts. The graph renders confirmed edges solid and suggested edges dashed.

Four fictional road segments connect staging to the school and market junctions and onward to Lotus Hospital. Depth-first traversal enumerates both paths. Only active reports with confirmed points contribute to the impact. Several states on one road produce a conflicting flag. Operator road overrides require a note and preserve earlier settings and source cases. Unflagged means no active exercise flag. Use the result only for this exercise.

## Deployment and concurrency

The one-worker service serializes mutations and provider turns through bounded, workspace-keyed locks. Identical request IDs are idempotent and the two records commit in one database transaction. Provider budgets use a persisted workspace counter and process-local rolling limits. PostgreSQL has a private connection in Compose and Render. The container runs the app as a non-root user.
