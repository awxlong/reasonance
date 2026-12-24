# Reasonance

Reasonance turns a science concept into a short sung song, then quizzes the learner on it. Learners are any age and will be tested on the material later, so **factual accuracy and later recall matter more than musical polish**.

Everything runs locally and free. No cloud APIs, API keys, accounts or telemetry.

## User flow

1. Enter a concept, pick a genre (rap, pop, rock, lullaby, jazz) and level (beginner, intermediate).
2. The LLM writes a fact sheet, then lyrics built from those facts.
3. The learner sees the facts and lyrics and can edit or regenerate them.
4. The music model sings the lyrics. The lyrics are readable while audio renders.
5. Player: audio, waveform, highlighted lyric line.
6. Quiz: fill-in-the-blank plus understanding questions.
7. Results: score, explanations, missed facts, option to re-sing weak facts in another genre.

## Models

Two models do two separate jobs. Do not merge them.

| Job | Model | Runs as | Licence |
|---|---|---|---|
| Facts, lyrics, quiz | Qwen4 (`qwen4`, i.e. Qwen4-35B-A3B) | Ollama, `http://localhost:11434` | Apache 2.0 |
| Singing and music | ACE-Step 1.5 (`acestep-v15-turbo`) | Its own API server, `http://localhost:8001` | MIT |

Qwen4 writes text and cannot produce audio. ACE-Step takes lyrics plus a style description and returns a finished song with vocals.

### Memory: the main constraint

The default Ollama build of Qwen4 is about 37 GB. ACE-Step's turbo weights are about 4.7 GB of VRAM. Assume both will not fit at once:

- Run the stages in sequence, never in parallel.
- Before starting music generation, unload Qwen by sending Ollama a request with `"keep_alive": 0`.
- Make the LLM name configurable. If Qwen4 is too slow or too large, the user can switch to a smaller Ollama model by changing one variable.

ACE-Step setup by GPU memory (from its README):

| VRAM | Music model | ACE-Step planner LM |
|---|---|---|
| 6 GB or less | 2B turbo | none |
| 6-8 GB | 2B turbo | `acestep-5Hz-lm-0.6B` |
| 8-16 GB | 2B turbo | 0.6B, or 1.7B from 12 GB |
| 20 GB or more | XL turbo is an option | 1.7B |

Apple Silicon is supported through MLX.

## First session: check before building

Do these first and report the results to the user:

1. Detect OS, RAM, GPU and VRAM.
2. Run `ollama list`. Confirm the exact Qwen4 tag and put it in `.env`. The user said they have Qwen4 locally but not which build or which runner. If it is not in Ollama, ask how they run it; LM Studio and llama.cpp expose OpenAI-compatible endpoints, so only `llm.py` should need to change.
3. Check for Python 3.11 or 3.12 (required by ACE-Step), `uv`, Node and `ffmpeg`.
4. Ask before downloading models or installing system packages.

## Setup

ACE-Step lives **beside** this repo, not inside it:

```bash
git clone https://github.com/ACE-Step/ACE-Step-1.5.git ../ACE-Step-1.5
cd ../ACE-Step-1.5
uv sync
uv run acestep-api      # http://localhost:8001, downloads models on first run
```

On macOS use `start_api_server_macos.sh`; on Windows, `start_api_server.bat`.

Reasonance, once scaffolded (run each line in its own terminal, from the repo root):

```bash
cd backend && uv sync && uv run uvicorn app.main:app --reload --port 8000
cd frontend && npm install && npm run dev
```

`.env`, with a committed `.env.example`:

```bash
LLM_BASE_URL=http://localhost:11434
LLM_MODEL=qwen4
ACESTEP_BASE_URL=http://localhost:8001
MUSIC_BACKEND=acestep        # acestep | mock
SONG_SECONDS=60
DATA_DIR=./data
```

## Stack and layout

- Backend: Python, FastAPI, Pydantic, httpx, SQLite
- Frontend: React, TypeScript, Vite, plain CSS
- Tests: pytest, Vitest

```
backend/app/
  main.py          routes
  config.py        reads .env
  schemas.py       Pydantic models, the single source of truth for shapes
  llm.py           Ollama client; the only file that talks to the LLM
  music/base.py    MusicBackend interface
  music/acestep.py
  music/mock.py    returns a bundled audio file, for tests and UI work
  pipeline.py      facts -> lyrics -> quiz -> audio, with job status
  validate.py      checks described below
  db.py
  prompts/         one text file per prompt
backend/tests/
frontend/src/
data/              generated audio and SQLite; gitignored
```

Do not add Docker, auth, Redis, Celery or a component library unless asked.

## Backend API

| Route | Purpose |
|---|---|
| `GET /api/health` | Status of the app, Ollama and ACE-Step separately |
| `POST /api/songs` | `{concept, genre, level}` -> `{song_id}`; starts facts and lyrics |
| `GET /api/songs/{id}` | Status, facts, lyrics, audio URL |
| `PATCH /api/songs/{id}` | Save edited facts or lyrics |
| `POST /api/songs/{id}/audio` | Write the quiz from the approved lyrics, then generate music |
| `GET /api/songs/{id}/quiz` | Questions, without answers |
| `POST /api/songs/{id}/quiz/submit` | Score, explanations, missed facts |

Statuses: `writing_facts`, `writing_lyrics`, `ready_for_review`, `writing_quiz`, `composing`, `ready`, `failed`. The frontend polls. A failure carries a readable message and can be retried from the failed stage.

Write the quiz only after the learner approves the lyrics, so edits cannot leave it out of date, and before Qwen is unloaded.

## LLM pipeline

Use separate calls. Use Ollama's structured output (`format` with a JSON schema) and validate every response with Pydantic. On invalid output, retry up to twice with the validation error included, then fail clearly.

1. **Facts**: 5-8 atomic facts, each with `id`, `statement`, `key_term`. Reject concepts that are not real, and ask for a narrower topic if one is too broad.
2. **Lyrics**: written from the facts only. Each line carries the `fact_ids` it teaches.
3. **Quiz**: written from the approved facts and lyrics. Each question carries a `fact_id`.

### Lyric rules

- Section tags on their own lines: `[Verse 1]`, `[Chorus]`, `[Verse 2]`.
- Short singable lines, roughly 6-10 syllables. About 12-16 lines for 60 seconds.
- The most important fact goes in the chorus.
- Never bend a fact to make a rhyme. A weak rhyme is better than a wrong statement.
- Spell formulas as sung: "C O two", not "CO2". Keep a separate display version.
- Original lyrics only. Do not imitate named artists or existing songs, in lyrics or style prompts.

### Quiz rules

- Per song: 3 fill-in-the-blank questions and 3 understanding questions.
- Blanks test memory of the lyric. Understanding questions apply the fact to a situation that is **not** in the song. Report the two scores separately, because a learner can memorise a song without understanding it.
- Four options, exactly one correct, distractors from the same category as the answer.
- Every question has a one-sentence explanation.

### `validate.py` checks in code

- Every fact is covered by at least one lyric line.
- Each blanked word really appears in the lyrics.
- Options are unique and the correct answer is among them.
- All `fact_ids` exist.

These checks catch structural mistakes, not false science. The LLM can be wrong, so the review step stays in the flow and the UI says facts are AI-generated and should be checked against course material.

## ACE-Step API

Submit with `POST /release_task`:

```json
{
  "prompt": "upbeat educational pop, clear lead vocal, bright synths",
  "lyrics": "[Verse 1]\n...",
  "vocal_language": "en",
  "audio_duration": 60,
  "bpm": 100,
  "inference_steps": 8,
  "batch_size": 1,
  "thinking": true,
  "audio_format": "mp3"
}
```

Poll with `POST /query_result` and `{"task_id_list": ["..."]}`. Download with `GET /v1/audio?path=...`.

Gotchas:

- Responses are wrapped: read `data`, and check `code` and `error`.
- `status` is an integer: 0 queued or running, 1 succeeded, 2 failed.
- `result` is a **JSON string** containing a list. Parse it a second time, then read `file`.
- `batch_size` defaults to 2. Always send 1.
- `thinking: true` uses ACE-Step's planner LM. Send `false` if that LM is not loaded.
- Leave `use_format` off. It lets the model rewrite the lyrics, which would break the facts and quiz.
- Copy finished audio into `DATA_DIR`; ACE-Step's own directory is temporary.
- If memory runs out, set `ACESTEP_OFFLOAD_TO_CPU=true` for the ACE-Step server.

The API can change. If a call fails, read `../ACE-Step-1.5/docs/en/API.md` rather than guessing.

Genre style prompts live in one dictionary. All of them ask for a clear, prominent vocal, since the words are the point.

### Lyric timing

The REST docs do not show lyric timestamps in the result. For v1, estimate line timing by spreading lines across the song in proportion to syllable count, and label the highlight approximate in code. ACE-Step advertises LRC timestamp generation; look at its Python API for exact timing after v1 works.

The singer can also mispronounce or skip words. Always show the lyrics, and provide a "sing it again" button that uses a new seed.

## Frontend

- Three screens: create, song, quiz and results.
- Clean and calm, purple accent `#534AB7`, light and dark modes.
- Usable from about age 10 upward: plain wording, large tap targets.
- Keyboard accessible, visible focus, contrast at WCAG AA. Never signal right or wrong by colour alone.
- Show the current stage while generating. Do not show invented percentages.
- If Ollama or ACE-Step is down, say which one and give the command to start it.

## Build order

Finish and demonstrate each milestone before starting the next.

1. **Text only**: health check, facts, lyrics, validation, driven from the command line.
2. **Quiz**: generation, scoring, tests.
3. **UI**: all screens using `MUSIC_BACKEND=mock`.
4. **Real music**: ACE-Step client, Qwen unloading, audio playback.
5. **Progress**: SQLite history, missed facts, re-sing in another genre, review reminders after 1, 3 and 7 days.

Done means: with dependencies and models already installed and the network disconnected, "how photosynthesis works" as beginner pop produces accurate facts, a playable sung song and a working quiz.

## Conventions

- Type hints throughout; TypeScript strict mode.
- Tests must not need a GPU or a live model: mock the LLM and use the mock music backend. Mark live tests `@pytest.mark.live` and skip them by default.
- Run tests before declaring a milestone complete.
- Prompts live in `prompts/`, never inline in code.
- Small commits, one concern each. Never commit audio, models or `.env`.
- Ask before adding a dependency or changing a model.

## Out of scope for now

Accounts, payments, deployment, mobile apps, voice cloning, subjects outside science.
