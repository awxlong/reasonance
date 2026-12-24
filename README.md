<p align="center">
  <img src="assets/brand/logo.svg" alt="Reasonance logo: a brain with a music note" width="140">
</p>

<h1 align="center">Reasonance</h1>

<p align="center"><strong>Turn any science topic into a song you can remember, then test yourself.</strong><br>
Local AI writes the facts, the lyrics and a quiz; a local music model sings it. Free, private, offline.</p>

<p align="center">
  <a href="https://awxlong.github.io/reasonance/"><strong>&#9654; Listen to a sample song and try its quiz</strong></a>
  &nbsp;&middot;&nbsp;
  <a href="https://awxlong.github.io/reasonance/demo.mp4">Watch the 1-minute demo with sound</a>
</p>

<p align="center">
  <a href="https://awxlong.github.io/reasonance/"><img src="docs/demo.gif" alt="Demo: typing 'how photosynthesis works', reviewing the AI-written facts and lyrics, playing the sung song with the current line highlighted, and taking the quiz" width="820"></a>
</p>

Type a topic, pick a style (pop, rap, rock, lullaby, jazz) and a level, and Reasonance:

1. writes a short fact sheet,
2. writes original lyrics built only from those facts,
3. lets the learner check and edit both,
4. sings the lyrics,
5. plays the song with the lyrics highlighted line by line,
6. quizzes the learner with fill-in-the-blank and understanding questions, scored separately,
7. shows the facts to review.

Factual accuracy and later recall matter more than musical polish. Facts are AI-generated, so the
review step stays in the flow and the app asks learners to check them against their course material.

Everything runs locally and free: no cloud APIs, keys, accounts or telemetry.

## How it works

| Job | Model | Runs as |
|---|---|---|
| Facts, lyrics, quiz | Qwen4-35B-A3B (any OpenAI-compatible or Ollama model works) | llama.cpp `llama-server` on :8080, or Ollama |
| Singing and music | ACE-Step 1.5 turbo with its 1.7B planner | its own API server on :8001, started per song |

The two models do not fit in memory together, so stages run in sequence and the language model is
unloaded before music generation. Every LLM answer is constrained to a JSON schema, validated with
Pydantic and checked in code (every fact taught by a lyric line, blanked words really in the song,
four unique options with the answer among them, valid fact ids); failures go back to the model up
to twice with the error.

```
backend/    FastAPI + Pydantic + SQLite (app/), prompts in app/prompts/, pytest tests
frontend/   React + TypeScript + Vite, plain CSS, Vitest tests
legacy/     the 2021 Studio&Play prototype
data/       generated audio and the SQLite database (not committed)
```

## Run it

Needs [uv](https://docs.astral.sh/uv/), Node 20+, and a local LLM server.

```bash
cp .env.example .env        # then set LLM_API / LLM_BASE_URL / LLM_MODEL for your server
```

Start each of these in its own terminal, from the repository root:

```bash
# 1. The language model, e.g. llama.cpp (--sleep-idle-seconds lets Reasonance free its memory before music)
llama-server -m <model.gguf> --port 8080 -c 8192 --sleep-idle-seconds 20

# 2. The backend
cd backend && uv sync && uv run uvicorn app.main:app --reload --port 8000

# 3. The frontend, then open http://localhost:5173
cd frontend && npm install && npm run dev
```

For real singing, install ACE-Step beside this repository (once):

```bash
git clone https://github.com/ACE-Step/ACE-Step-1.5.git ../ACE-Step-1.5
cd ../ACE-Step-1.5 && uv sync && uv run acestep-download
```

You do not need to start it. With `ACESTEP_MANAGED=true` (the default) Reasonance starts the ACE-Step
server for each song and stops it afterwards, because ACE-Step keeps its models (about 20 GB on
Apple Silicon) in memory until it exits. A song takes about two minutes on an M3 Max: the language
model goes to sleep, ACE-Step starts and loads, sings for about 30 seconds of compute, and stops.
With `MUSIC_BACKEND=mock` the app plays a placeholder tone instead, which is enough to try the flow.

Build a shareable demo page for any finished song (facts, the sung song with highlighted lyrics, the quiz):

```bash
cd backend && uv run python ../scripts/build_demo_page.py <song_id> <out_dir> [--video demo.mp4]
```

Command-line driver (from `backend/`):

```bash
uv run python -m app.cli health
uv run python -m app.cli song "how photosynthesis works" --genre pop --level beginner
uv run python -m app.cli quiz <song_id>
```

Tests need no GPU or live model: `cd backend && uv run pytest` and `cd frontend && npm test`.
Live tests against the real LLM: `uv run pytest -m live`.

## Status

- [x] 1. Text: health check, facts, lyrics, validation, CLI
- [x] 2. Quiz: generation, scoring, tests
- [x] 3. UI: create, song and quiz screens (mock music)
- [x] 4. Real music: ACE-Step client, LLM unloading, playback
- [ ] 5. Progress: history, missed facts, re-sing in another genre, review reminders

## Credits and licences

- **Text:** facts, lyrics and quiz come from [Qwen4](https://huggingface.co/Qwen) (Apache 2.0), run locally with llama.cpp or Ollama.
- **Music and voice:** [ACE-Step 1.5](https://github.com/ACE-Step/ACE-Step-1.5) (MIT code and weights). Its model card allows commercial use of outputs and asks users to disclose AI involvement.
- **The sample song** on the demo page is fully AI-generated, from original lyrics and a style prompt that names no artist or song. No voice was cloned. It is labelled as AI-generated wherever it is shown.
- Generated audio is never committed to this repository; the demo page is built with `scripts/build_demo_page.py` and hosted separately.

# Legacy

Reasonance (first called MindBeat) grew out of Studio&Play, a 2021 project. Its code is in [`legacy/`](legacy/). The original README follows.

## Studio&Play

I'm working on a project title Studio&Play, which explores how artificial intelligence can serve as a tool to support us in the field of education. 

Studio&Play is a natural language processing (NLP) model that transforms study notes into lyrics of a song. It's meant to help the user make study notes easier to remember through mnemonics, thus boosting memory recall performance. 

The project is in its planning and developing stage:

### 1. "Translating" study notes into song lyrics
I first want to decide which model architecture to use. I'm considering a long-short term memory seq2seq model, or the transformer architecture. If it's the former, I'll employ the code that's offered by Coursera's course on sequence models as part of the deep learning specialization by Prof. Andrew Ng. If it's the latter I plan to work on the template code for the transformer implementation available at http://nlp.seas.harvard.edu/2018/04/03/attention.html. 

#### 1.1 Training data
The training dataset is made up by me. It contains study notes for certain subject like Chemistry, and song lyrics belonging to a song adapted to some study notes that can be found at YouTube. They're separated by a ;

### 2. Melody composition out of the song lyrics
After the song lyrics are obtained, I want to pass it through a model discussed at https://deepai.org/publication/neural-melody-composition-from-lyrics or https://www.researchgate.net/publication/336022287_Komposer-Automated_Musical_Note_Generation_based_on_Lyrics_with_Recurrent_Neural_Networks to generate a melody out of them. 

The idea is that the model is multi-lingual, and can work for study notes that are in Chinese, Spanish and English. 

My project is open to be used for educational purposes, either by teachers of students, in order to make education more interactive and joyful. 

