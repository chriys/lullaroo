# Lullaroo

**A LangGraph multi-agent studio for daily audio drama.**
Create a series from a curated genre engine, greenlight a concept, then brief a room
of specialist agents through four human gates and ship episodes with narration,
animated picture, and a downloadable package.

Lullaroo is **multi-series by design**: every world has its own genre engine, series
bible, cast, season question, continuity ledger and episode archive.

<!-- The web studio lives in `frontend/`; the production line in the Python packages. -->

---

## What it makes

One brief becomes a complete episode:

1. **Outline** — two candidate spines, scored by an outline critic, looping until one clears the bar.
2. **Script** — drafted, continuity-checked, retention-polished, and scored by a quality critic (loop).
3. **Narration** — the voice director casts TTS voices and the production adapter renders timed audio.
4. **Sound design** — self-hosted Stable Audio 3 renders the writer's `(SFX: ...)` cues plus
   ambience beds from the series sound signature; ffmpeg ducks them under narration and masters the mix.
5. **Picture** — Flux stills, a title card, and a Ken Burns cut assembled with ffmpeg.
6. **Package** — script, mixed audio, narration stem, SFX plan/manifest, video and bibles zipped together.
7. **Canon** — a final approval writes the episode into the series ledger.

Four human gates interrupt the graph: **outline → polished script → picture & sound → final approval**.
Every gate can be approved, edited inline, regenerated with notes, or rejected.

---

## A series before an episode

The studio starts at the **series shelf** (`/series`), not at a blank brief.

1. **Choose a genre engine** — 18 curated engines spanning romance + mystery,
   romance + thriller, revenge + social commentary, romantasy, dark academia,
   influencer mystery, time-loop romance, dystopian found family, heists,
   fake dating, cozy supernatural, celebrity romance, reality death games and more.
   Each engine carries a promise, audience tension, season question, episode loop,
   tropes, chemistry, visual/voice signature and pitfalls.
2. **Shape the season** — language (English or French), audience, platform,
   episode length, season length, heat/tension/humour and director notes.
3. **Compare three concepts** — the Concept Strategist returns three distinct
   greenlight-ready ideas with adult leads, a season arc, world rules, a pilot-worthy
   promise and a score across hook, trope clarity, emotional pull, serial engine,
   audience fit and freshness.
4. **Greenlight** — the chosen concept is scaffolded into a **series bible** and
   **character bible**. You can edit every field later.
5. **Brief an episode** — the composer inherits the series genre, tone, length and
   next season-arc beat. Every episode, cast change, continuity check and canon entry
   stays inside that series.

Genre engines are curated hypotheses, never a promise of virality. The catalog is
dated and meant to be refreshed by an editor; the room still has to earn the hook,
the chemistry and the cliffhanger.

**Language.** A series is written and voiced in English or French. Every agent
writing for a French series gets a language directive with its prompt (story text in
natural French; JSON keys, speaker labels and audio tags stay as the format needs),
the Pronunciation Scout respells for a French voice, Google Chirp 3 HD switches to its
`fr-FR` voices and ElevenLabs' multilingual voices read the French text. Change the
language in the series bible; the next episodes follow it.

**Faithful to the script.** The words spoken are the script's words: the
script is parsed line by line (scene markers, `(SFX: …)` cues and acting notes in
parentheses are never read aloud) and the voice director only adds a delivery note
and a pause per numbered line — it cannot rewrite, merge or drop a line. When the
director's call fails, the writer's own notes are used.

**Who is speaking.** One narrator performs every role, so by default the narrator
says a character's name before their line whenever the speaker changes ("Mara."),
unless the narration just named them. Turn it off per episode in the composer
(*Narrator announces who speaks*). Delivery is kept steady — small rate and
emotion changes, ElevenLabs v3 at its *Natural* stability — so the narration does
not speed up, slow down or swing in tone from line to line.

**Listening.** Lines are rendered one by one and then assembled (`tools/assembly.py`):
each clip is resampled to 44.1 kHz, trimmed of the provider's silence and faded at the
edges; each voice gets one gain so characters sit at the same level; characters get a
fixed, subtle place in the stereo field (narrator centred); gaps follow the script's
pauses, with a longer floor when the speaker changes; the track is normalised and
encoded once. The episode's **Listen & read** tab puts the player beside the script: coloured
speaker bands, who is speaking now, and the script following the audio line by line —
click a line to hear it.

**Hear a voice before choosing it.** Every voice picker (greenlight, series bible,
episode brief) has a play button that reads a short line in the series' language.
The pick on the series becomes its narrator: each new episode starts with it, and a
brief can still override it. A sample is spoken once by the provider (a few
credits) and kept under `DATA_DIR/voice-samples/`, keyed by provider, model, voice,
language and text, so every replay — by anyone — is free.

**Translate a series.** *Translate to Français / English* on a series page makes a
new series in the other language; the original and its episodes stay as they are.
The writing model translates the series bible, the characters and the story so far
(the continuity ledger) in small chunks of numbered strings that are put back in
place, so names, ids, scores and settings cannot change. Image prompts stay in
English, which image models read best. The series voice comes along, and new
episodes in the copy are written and voiced in the new language.

**Immersive audio novel.** Episodes are told like a novel read aloud: the narrator carries
60-70% of the words or more and describes gestures, looks and the emotional atmosphere all
along, so the scene can be seen without images (`agents/storytelling.py`). The narrator's
share and the length are measured: a draft under 50% narration or 85% of the target length
gets one deepening pass, the retention pass may not strip or shorten the narration, and the
critic scores with the measured share. The brief (*How it is told*) can switch an episode
back to *Audio cinema*, led by dialogue and sound. The target length is the
same in both.

**Tell your own story.** *New series → Tell my own story* takes something you lived or
imagined (up to 12,000 characters) and an episode count, from a single episode up. The
Story Keeper (`agents/own_story.py`) splits it into parts and lists its people and facts
without inventing any; you check the result before the greenlight. The text is kept in the
bible as `source_story` and given to the plotter, writer, continuity checker and critics
with rules that outrank the usual ones: same people, events, order and ending, no added
twist. You can correct it later in the series bible.

**One episode, several languages.** A finished episode can exist in English and
French with the same script. In **Listen & read**, pick the other language: the script
is translated line by line (scene markers, sound cues, speakers and acting notes stay
identical, and a script that comes back incomplete is refused), voiced by the same
narrator and mixed with the sound effects the episode already has. It can also be
asked for in the brief (*Also make this episode in …*) or set as the series' default in
its bible; it then starts when the finished episode is approved. Versions live in
`episodes/<id>/versions/<lang>/`; a retry reuses the translated script, and a version is
flagged when the original script changes. The video is not remade per language, and
pronunciation respellings apply to the original only.

Existing databases migrate in place: the original Salt House bible becomes series
`#1` and prior episodes are assigned to it automatically.

---

## Quickstart

```bash
# 0. prerequisites
#    Python 3.11+, uv, Node 20+, ffmpeg on PATH
ffmpeg -version

# 1. configure (everything has a working default)
cp .env.example .env
# Optional, for a live production:
#   DEEPSEEK_API_KEY   — outlines, scripts, critiques (used first when set)
#   GEMINI_API_KEY     — otherwise Gemini (gemini-3.5-flash-lite, effort low)
#   ELEVENLABS_API_KEY — cinematic narration (default provider)
#   GOOGLE_TTS_API_KEY — Google Cloud Chirp 3 HD narration (alternative)
#   FAL_KEY            — Flux.1 Schnell stills

# 2. install backend
uv sync --extra dev

# 3. install frontend
cd frontend && npm install && cd ..

# 4. run the API (terminal 1)
uv run uvicorn api.main:app --reload --port 8000

# 5. run the studio (terminal 2)
cd frontend && npm run dev
```

Open **http://localhost:3000** and add your own keys under **Settings** (see
[Bring your own key](#bring-your-own-key)). With `DEMO_MODE=on` the studio runs
in deterministic **demo mode** instead and needs no keys: a demo LLM, timed-silence narration, procedural covers, and a real
ffmpeg Ken Burns cut. The whole pipeline remains exercisable end to end at zero cost.

The API is at **http://127.0.0.1:8000** (docs at `/docs`, health at `/api/health`).

---

## The room

```
                       ┌──────────────┐
        brief ───────▶ │   prepare    │  bibles + episode history
                       └──────┬───────┘
                              ▼
                     ┌────────────────┐
                     │ series architect│  world, season arc, canon
                     └────────┬───────┘
                              ▼
        ┌───────────┐   ┌───────────┐   ┌───────────────┐
        │  plotter  │──▶│  outline   │──▶│  outline gate │── human
        │ (n spines)│◀──│  critic    │   └───────┬───────┘
        └───────────┘   └───────────┘           ▼
                                          character keeper
                                                 ▼
        ┌───────────┐   ┌────────────┐   ┌───────────┐
        │   writer  │──▶│ continuity │──▶│engagement │──┐
        └─────▲─────┘   └────────────┘   └───────────┘  ▼
              │                                    ┌───────────┐
              │                                    │  quality  │
              │        ┌────────────┐              │  critic   │
              └────────│ script gate│◀─────────────└─────┬─────┘
                       └──────┬─────┘                    │ loop
                              ▼                          │
                       voice adapter                     │
                              ▼                          │
               production (ElevenLabs / Chirp 3 HD)      │
                              ▼                          │
                 animation (Flux + ffmpeg)               │
                              ▼                          │
                       ┌────────────┐                    │
                       │ media gate │──── revise ────────┘
                       └──────┬─────┘   regenerate audio/visuals
                              ▼
                          packager
                              ▼
                       ┌────────────┐
                       │ final gate │── revise ──▶ writer
                       └──────┬─────┘
                              ▼
                          finalize ──▶ canon ledger
```

### Agents

| Agent | Job |
| --- | --- |
| Concept Strategist | Turns a genre engine into three greenlight-ready series concepts and their bibles |
| Series Architect | Tends the world, season arc and canon ledger between episodes |
| Character Bible Keeper | Locks the cast, voices, secrets and relationships |
| Episode Plotter | Proposes scored candidate outlines |
| Script Writer | Writes the episode from the approved spine |
| Continuity Checker | Finds contradictions against bibles, history and the outline |
| Engagement Optimizer | Sharpens hooks, tension and retention; applies continuity fixes |
| Quality Critic | Scores pacing, tension, dialogue, payoff, continuity and cliffhanger |
| Style & Voice Adapter | Converts the script into a TTS segment plan with cast voices and acting directions |
| Production Adapter | Renders narration on ElevenLabs or Google Cloud Chirp 3 HD (timed silence without a key) |
| Animation / Video Composer | Plans scenes, generates Flux stills, builds the Ken Burns cut |

Agents share a single provider-agnostic gateway (`core/llm.py`) with strict JSON
validation, one repair retry, per-episode token accounting, and no hidden globals.

### Human gates

| Gate | Happens after | Actions |
| --- | --- | --- |
| Outline | Scoring loop settles or hits its iteration cap | approve · edit · regenerate · reject |
| Script | Quality loop settles or hits its cap | approve · edit · regenerate · reject |
| Media | Audio and picture are rendered | approve · regenerate visuals · regenerate audio · revise · reject |
| Final | Package is assembled | approve (ship to canon) · revise · reject |

Every decision is recorded in the episode's approval history and room log.

---

## Architecture

```
api/          FastAPI surface: series, concepts, lifecycle, resume, artifacts, SSE
              genres.py = the curated genre-engine catalog
graph/        LangGraph state, nodes, conditional edges, checkpointer runner
agents/       One module per specialist agent + the deterministic demo engine
tools/        ArtifactStore, ElevenLabs/Chirp 3 HD TTS, SFX planner/client/mixer,
              Flux images, ffmpeg/Ken Burns, packaging
services/sfx/ Stable Audio 3 sidecar (FastAPI, CPU/GPU, fake backend for tests)
memory/       SQLite store (series-scoped), Pydantic contracts, seed bibles
core/         Settings, LLM gateway, logging, utilities
frontend/     Next.js 15 studio (App Router, Tailwind v4, framer-motion)
scripts/      Probe utilities for media/API experiments (probe_sfx.py)
tests/        Routing, artifact safety, summary contract, SFX plan/client/mixer
```

- **Resumable by design.** LangGraph checkpoints live in `data/runtime/checkpoints.sqlite`.
  A browser refresh, API restart, or interrupted run can be resumed from the room.
- **Human-in-the-loop.** Gates use LangGraph `interrupt()`; decisions arrive via
  `POST /api/episodes/{id}/resume` and resume the same thread.
- **Persistent memory.** Series records, per-series bibles, episode cards and event
  logs live in `data/runtime/lullaroo.db`; bibles are mirrored to readable JSON files
  under `data/runtime/bibles/<series>/`.
- **Live control room.** The API exposes an SSE stream that pushes a new
  `EpisodeSummary` whenever the fingerprint changes; the frontend also falls back to polling.

### Data contracts

`memory/models.py` is the single source of truth for briefs, outlines, reports,
TTS segments, scene plans and manifests. The API serialises one rich
`EpisodeSummary` shape (`api/summary.py`) used by both the page load and the SSE stream.

---

## Configuration

Copy `.env.example` to `.env`. The important switches:

| Variable | Default | Meaning |
| --- | --- | --- |
| `LLM_PROVIDER` | `auto` | `auto` (DeepSeek if its key is set, else Gemini), `deepseek`, `gemini`, `openai`, or `custom` |
| `DEEPSEEK_API_KEY` / `GEMINI_API_KEY` / `OPENAI_API_KEY` | — | Text generation (DeepSeek takes precedence over Gemini) |
| `TTS_PROVIDER` | `elevenlabs` | Default narrator: `elevenlabs` or `google_chirp3` (overridable per episode) |
| `ELEVENLABS_API_KEY` | — | Enables ElevenLabs narration with acting tags |
| `GOOGLE_TTS_API_KEY` | — | Enables Google Cloud Chirp 3 HD narration |
| `FAL_KEY` | — | Enables Flux.1 Schnell stills |
| `SFX_ENABLED` | `false` | Enables the self-hosted Stable Audio 3 sidecar |
| `SFX_SIDECAR_URL` | `http://127.0.0.1:8765` | SFX inference service base URL |
| `SFX_MODEL` | `small-sfx` | `small-sfx` (CPU) or `medium` (GPU) |
| `DEMO_MODE` | `auto` | `auto` = demo when no LLM key; `on`/`off` to force |
| `OUTLINE_SCORE_THRESHOLD` | `8.0` | Minimum critic score to reach the outline gate |
| `MAX_OUTLINE_ITERATIONS` | `3` | Outline regeneration cap |
| `SCRIPT_SCORE_THRESHOLD` | `8.0` | Minimum critic score to pass the script loop |
| `MAX_SCRIPT_ITERATIONS` | `3` | Script rewrite cap |
| `MAX_SCENES` | `5` | Flux frames per cut (plus title card) |
| `VIDEO_WIDTH` / `VIDEO_HEIGHT` | `1280` / `720` | Ken Burns output |
| `MAX_CONCURRENT_RUNS` | `2` | Simultaneous background graph runs |
| `DATA_DIR` | `./data/runtime` | Episodes, DB, checkpoints |
| `CORS_ORIGINS` | `localhost:3000,…` | Allowed studio origins |

Swap models without touching agent code:

```bash
LLM_PROVIDER=openai LLM_MODEL=gpt-4.1-mini      # OpenAI text
LLM_PROVIDER=custom LLM_BASE_URL=… LLM_API_KEY=… LLM_MODEL=…
```

Costs stay intentionally low: DeepSeek Chat, one premium narrator pass
(ElevenLabs or Chirp 3 HD), Flux Schnell (4 steps), two outline candidates and
five frames per episode by default.

---

## Self-hosted sound design

Stable Audio 3 Small-SFX renders the script's `(SFX: ...)` cues and a low
ambience bed per scene. The mix is built once with ffmpeg, loudness-normalised
to −16 LUFS, and written back to `audio/episode.mp3`; the narration stem stays
at `audio/narration.mp3`. `SFX_ENABLED=false` keeps the old narration-only path.

### What it needs

- Linux x86_64 VM: 4 vCPU, 16 GB RAM, 30 GB SSD, no GPU (PyTorch Small-SFX).
  The optimized TFLite backend fits 4 vCPU/8 GB if you need a smaller box.
- Docker + Compose; ffmpeg/ffprobe in the API image.
- An HF account that has accepted the
  [Stable Audio 3 Community License](https://huggingface.co/stabilityai/stable-audio-3-small-sfx);
  a read token in `.hf_token` (or `HF_TOKEN_FILE`).
- ~3.5 GB of weights, baked into the sidecar image at build time.
- One API replica: SQLite, checkpoints and the in-process run registry assume a
  single owner. Caddy provides TLS; the app has no auth.
- The license is free under US $1M annual revenue; above that, an Enterprise
  license is required. “Powered by Stability AI” appears in the studio footer,
  the sound panel and the SFX manifest; see `NOTICE` and `LICENSES/`.

### Local (`fake` backend, no weights)

```bash
SA3_BACKEND=fake uv run uvicorn services.sfx.app:app --port 8765
# .env
SFX_ENABLED=true
SFX_SIDECAR_URL=http://127.0.0.1:8765
```

The fake backend returns a deterministic stereo tone so the planner, client,
mixer, API and UI can be exercised without a model download.

### Local (real model)

```bash
# one-time: sidecar environment (torch + Stable Audio 3)
uv sync --project services/sfx
HF_TOKEN=hf_... HF_HOME=./data/hf PYTHONPATH=. \
  SA3_MODEL=small-sfx SA3_DEVICE=cpu SA3_THREADS=4 \
  uv run --project services/sfx uvicorn services.sfx.app:app --port 8765
uv run python scripts/probe_sfx.py --url http://127.0.0.1:8765
```

First run downloads ~3.5 GB. `scripts/probe_sfx.py` prints 2/8/24 s latency,
real-time factor, sample rate and channels.

### Production

Narration only (no sidecar, ~2 vCPU / 4 GB RAM):

```bash
cp .env.prod.example .env       # keys, SITE_ADDRESS, NEXT_PUBLIC_API_URL, CORS_ORIGINS
docker compose up -d --build    # caddy + studio + api
```

Caddy is the only public entry (ports 80/443): `/api/*` goes to the API,
everything else to the studio. Set `SITE_ADDRESS` to a domain for automatic
HTTPS, or leave `:80` to serve HTTP on the server IP. The API and studio ports
publish no host ports, so they never clash with other apps on the server.
If another proxy already owns 80/443, set `HTTP_PORT=8080` and `HTTPS_PORT=8443`
in `.env`, keep `SITE_ADDRESS=:80`, and add `:8080` to `NEXT_PUBLIC_API_URL` and
`CORS_ORIGINS` (plain HTTP: automatic certificates need ports 80/443; passwords
and keys then cross the network unencrypted, so prefer HTTPS for real users).

### Accounts

The studio is invite-only. Put the first admin in `.env`; it is created when
the app starts and has no admin yet, and takes over your existing series:

```
ADMIN_EMAIL=you@example.com
ADMIN_PASSWORD=at-least-10-characters
```

It is never changed afterwards (change the password in Settings). Without them,
the logs say so; you can also create an admin by hand:
`docker compose exec api python -m api.admin_cli create-admin --email you@example.com`.

Then sign in at `/login` and open **Team** to invite people (single-use links,
valid 7 days — send them yourself), make someone admin, disable an account, or
create a password-reset link. **Series ownership** on the same page hands a
series (with its episodes) to another account. Members see only their own series and episodes;
admins see everything. Locked out? `python -m api.admin_cli reset-link --email …`
prints a reset link.

- Passwords are hashed with scrypt; sessions are an HttpOnly, SameSite=Lax
  cookie (Secure when served over HTTPS) lasting `SESSION_DAYS` (30).
- Ten failed sign-ins from one address within 15 minutes are refused for a while.
- `AUTH_ENABLED=false` turns accounts off (everyone is a local admin) — only for
  local experiments.

### Bring your own key

Under **Settings** each director can enter their own writing-model key (any
OpenAI-compatible API: Gemini, DeepSeek, OpenAI, Groq, OpenRouter, Mistral…), a
narration key (ElevenLabs or Google Cloud TTS) and a fal.ai key for pictures.
**Test keys** checks each one with its cheapest call. `KEY_MODE` decides whose
keys pay:

| `KEY_MODE` | Director with keys | Director without keys |
| --- | --- | --- |
| `fallback` (default) | their keys, part by part | the server's `.env` keys; refused only if the server has none either |
| `user` | their keys only | refused (401) |
| `server` | the server's keys (theirs are ignored) | the server's keys |

- Keys are saved to the director's account, encrypted (Fernet) with
  `KEYS_SECRET` — or, when that is empty, a secret the studio creates once
  at `DATA_DIR/.keys_secret`. They survive a refresh, signing out and in,
  and work from any browser. Back up the data folder with its secret: a
  database restored without it cannot decrypt saved keys (directors would
  simply enter them again).
- Each run gets its own runtime built from the keys, held in memory until
  it pauses or ends; keys never reach logs, checkpoints or episode files,
  and error messages are scrubbed.
- With accounts off, keys can also come as `X-LLM-*`, `X-ElevenLabs-API-Key`,
  `X-Google-TTS-API-Key` and `X-Fal-Key` headers (keys saved to the
  account win).
- The older `REQUIRE_USER_KEYS=true|false` still works (`user` / `server`).

With sound design:

```bash
echo "hf_..." > .hf_token       # token whose account accepted the license
# .env: SFX_ENABLED=true
docker compose --profile sfx up -d --build
```

The sidecar has no published port; the API reaches it at `http://sfx:8765`.
Weights are baked into the image (`PREFETCH_WEIGHTS=1`, BuildKit secret
`hf_token`); set `PREFETCH_WEIGHTS=0` only for fake/no-model images. The
sidecar is one worker deliberately: CPU generation is serialised.

Optional higher quality: `SA3_MODEL=medium` on a CUDA host (FlashAttention 2,
≥8 GB VRAM, ~6.5 GB peak, 380 s max). The included image installs CPU PyTorch,
so build a CUDA variant with `--index-url .../cu126` and `flash-attn`; the
`/v1/sfx` contract is unchanged. Point `SFX_SIDECAR_URL` at the GPU box and set
`SFX_MODEL=medium`. Stable Audio 3 Large is API/enterprise-only and cannot be
self-hosted.

---

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Engine status, feature flags, episode counts |
| `GET` | `/api/config` | Formulas, tones, lengths, voices, thresholds |
| `GET` | `/api/genres` | Curated genre engines + catalog review date |
| `GET` | `/api/series` | Series shelf with counts, engine and cover |
| `POST` | `/api/series/ideas` | Generate three concepts from a genre engine |
| `POST` | `/api/series/own-story` | Prepare a story the director wrote |
| `POST` | `/api/series` | Greenlight a concept and scaffold both bibles |
| `GET` | `/api/series/{id}` | Series detail, bibles and metadata |
| `PATCH` | `/api/series/{id}` | Update title/logline/audience/language/narrator voice or archive/restore |
| `POST` | `/api/series/{id}/translate` | New copy of the series in the other language |
| `POST` | `/api/voices/preview` | Hear a narrator voice (cached after the first play) |
| `GET` | `/api/series/{id}/episodes` | Episodes scoped to the series |
| `GET` | `/api/series/{id}/bibles` | Scoped series + character bibles |
| `GET`/`PUT` | `/api/series/{id}/bibles/series` | Series bible |
| `GET`/`PUT` | `/api/series/{id}/bibles/characters` | Character bible |
| `GET` | `/api/episodes` | Library (`limit`, `offset`, optional `series_id`) |
| `POST` | `/api/episodes` | Brief an episode (`series_id` required in the UI) |
| `GET` | `/api/episodes/{id}` | Rich episode summary + current gate |
| `GET` | `/api/episodes/{id}/stream` | SSE state stream |
| `POST` | `/api/episodes/{id}/resume` | Human gate decision (`approve`, `edit`, …) |
| `POST` | `/api/episodes/{id}/continue` | Resume an interrupted checkpoint |
| `POST` | `/api/episodes/{id}/cancel` | Stop the run |
| `GET` | `/api/episodes/{id}/artifacts/{key}` | Script, audio, video, package, … |
| `GET`/`POST` | `/api/episodes/{id}/versions` | Language versions: list, or make one |
| `GET` | `/api/episodes/{id}/versions/{lang}/{audio,script}` | A version's audio or script |
| `GET` | `/api/episodes/{id}/images/{name}` | Generated stills |
| `GET`/`PUT` | `/api/bibles/…?series_id=` | Legacy aliases, scoped by series |

---

## The studio

A warm, cinematic control room rather than a dashboard:

- **Studio** — featured episode, live production line, series shelf and engine memory.
- **Series shelf** — every world with status, genre engine, episode/canon/cast counts.
- **Greenlight wizard** — your own story, or a genre engine → audience/format → three scored concepts →
  greenlight; scaffolds both bibles.
- **Brief composer** — choose the series first; formula cards, tone, length, open
  threads and a live brief preview, preloaded from the next season-arc beat.
- **Production room** — stage rail, outline scoring, manuscript, cast, picture,
  room log, audio player, critic report, approval history, and the active gate.
- **Bibles** — scoped series bible, season question, tropes, production signature,
  canon ledger, and the full cast with voices, desires, fears and relationships.
- **Archive** — searchable shelf with status and series filters, live updates.

Stack: Next.js 15 (App Router) · React 19 · Tailwind CSS v4 · framer-motion ·
lucide-react · react-markdown. Instrument Serif + Inter + IBM Plex Mono.

---

## Development

```bash
uv run pytest                      # tests
uv run ruff check .                # backend lint
cd frontend && npm run typecheck   # TypeScript
cd frontend && npm run build       # production build
```

The demo engine is deterministic, so the test suite and local runs never spend tokens.
`DEMO_MODE=off` will force live calls even without keys (and fail loudly) — useful
for catching configuration mistakes.

### Runtime data

```
data/runtime/
  lullaroo.db              series, scoped bibles, episodes, events
  checkpoints.sqlite       LangGraph resumable state
  bibles/<series-id>/      readable mirrors of both bibles
  episodes/<episode-id>/
    outline.md  outline_candidates.json  outline_review.json
    script.md  polished_script.md  continuity.json  critic.json
    tts_script.json  audio/  images/  scene_plan.json
    video/episode.mp4  package/episode.zip  package/manifest.json
```

This directory is gitignored and safe to delete; seed bibles are restored from
`memory/seed/` on the next boot.

---

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| “Studio engine is unreachable” | Start the API on port 8000; check `NEXT_PUBLIC_API_URL` |
| Video step fails | Install `ffmpeg`/`ffprobe` and ensure they are on PATH |
| No narration | Set `ELEVENLABS_API_KEY` or `GOOGLE_TTS_API_KEY`; otherwise the line renders timed silence by design |
| No images | Set `FAL_KEY`; otherwise the line renders procedural title cards |
| Episode stuck after restart | Use **Continue the run** in the room; checkpoints are durable |
| CORS errors | Add the studio origin to `CORS_ORIGINS` |

---

## License

Private project. All rights reserved.
