# Lullaroo

**A LangGraph multi-agent studio for daily audio drama.**
Brief a room of specialist agents, hold four human gates, and ship an episode with
narration, animated picture, and a downloadable package.

<!-- The web studio lives in `frontend/`; the production line in the Python packages. -->

---

## What it makes

One brief becomes a complete episode:

1. **Outline** — two candidate spines, scored by an outline critic, looping until one clears the bar.
2. **Script** — drafted, continuity-checked, retention-polished, and scored by a quality critic (loop).
3. **Narration** — the voice director casts TTS voices and the production adapter renders timed audio.
4. **Picture** — Flux stills, a title card, and a Ken Burns cut assembled with ffmpeg.
5. **Package** — script, audio, video, manifest and bibles zipped together.
6. **Canon** — a final approval writes the episode into the series ledger.

Four human gates interrupt the graph: **outline → polished script → picture & sound → final approval**.
Every gate can be approved, edited inline, regenerated with notes, or rejected.

---

## Quickstart

```bash
# 0. prerequisites
#    Python 3.11+, uv, Node 20+, ffmpeg on PATH
ffmpeg -version

# 1. configure (everything has a working default)
cp .env.example .env
# Optional, for a live production:
#   DEEPSEEK_API_KEY  — outlines, scripts, critiques
#   OPENAI_API_KEY    — narration (tts-1)
#   FAL_KEY           — Flux.1 Schnell stills

# 2. install backend
uv sync --extra dev

# 3. install frontend
cd frontend && npm install && cd ..

# 4. run the API (terminal 1)
uv run uvicorn api.main:app --reload --port 8000

# 5. run the studio (terminal 2)
cd frontend && npm run dev
```

Open **http://localhost:3000**. With no keys the studio runs in deterministic
**demo mode**: a demo LLM, timed-silence narration, procedural covers, and a real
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
                    production (OpenAI TTS)              │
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
| Series Architect | Tends the world, season arc and canon ledger between episodes |
| Character Bible Keeper | Locks the cast, voices, secrets and relationships |
| Episode Plotter | Proposes scored candidate outlines |
| Script Writer | Writes the episode from the approved spine |
| Continuity Checker | Finds contradictions against bibles, history and the outline |
| Engagement Optimizer | Sharpens hooks, tension and retention; applies continuity fixes |
| Quality Critic | Scores pacing, tension, dialogue, payoff, continuity and cliffhanger |
| Style & Voice Adapter | Converts the script into a TTS segment plan with voices and directions |
| Production Adapter | Renders narration (OpenAI `tts-1`, or timed silence in demo) |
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
api/          FastAPI surface: lifecycle, resume, artifacts, SSE, bibles
graph/        LangGraph state, nodes, conditional edges, checkpointer runner
agents/       One module per specialist agent + the deterministic demo engine
tools/        ArtifactStore, OpenAI TTS, Flux images, ffmpeg/Ken Burns, packaging
memory/       SQLite store, Pydantic contracts, seed bibles
core/         Settings, LLM gateway, logging, utilities
frontend/     Next.js 15 studio (App Router, Tailwind v4, framer-motion)
scripts/      Probe utilities for media/API experiments
tests/        Routing, artifact safety, summary contract, JSON repair
```

- **Resumable by design.** LangGraph checkpoints live in `data/runtime/checkpoints.sqlite`.
  A browser refresh, API restart, or interrupted run can be resumed from the room.
- **Human-in-the-loop.** Gates use LangGraph `interrupt()`; decisions arrive via
  `POST /api/episodes/{id}/resume` and resume the same thread.
- **Persistent memory.** Series bible, character bible, episode cards and event logs
  live in `data/runtime/lullaroo.db`; bibles are mirrored to readable JSON files.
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
| `LLM_PROVIDER` | `deepseek` | `deepseek`, `openai`, or `custom` |
| `DEEPSEEK_API_KEY` / `OPENAI_API_KEY` | — | Text generation (DeepSeek is default) |
| `OPENAI_API_KEY` | — | Also enables OpenAI `tts-1` narration |
| `FAL_KEY` | — | Enables Flux.1 Schnell stills |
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

Costs stay intentionally low: DeepSeek Chat, `tts-1`, Flux Schnell (4 steps),
two outline candidates and five frames per episode by default.

---

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Engine status, feature flags, episode counts |
| `GET` | `/api/config` | Formulas, tones, lengths, voices, thresholds |
| `GET` | `/api/episodes` | Episode library (limit/offset) |
| `POST` | `/api/episodes` | Brief a new episode and start the graph |
| `GET` | `/api/episodes/{id}` | Rich episode summary + current gate |
| `GET` | `/api/episodes/{id}/stream` | SSE state stream |
| `POST` | `/api/episodes/{id}/resume` | Human gate decision (`approve`, `edit`, …) |
| `POST` | `/api/episodes/{id}/continue` | Resume an interrupted checkpoint |
| `POST` | `/api/episodes/{id}/cancel` | Stop the run |
| `GET` | `/api/episodes/{id}/artifacts/{key}` | Script, audio, video, package, … |
| `GET` | `/api/episodes/{id}/images/{name}` | Generated stills |
| `GET`/`PUT` | `/api/bibles/series` | Series bible |
| `GET`/`PUT` | `/api/bibles/characters` | Character bible |

---

## The studio

A warm, cinematic control room rather than a dashboard:

- **Studio** — featured episode, live production line, canon and engine memory.
- **Brief composer** — formula cards with tension/heat meters, tone, length,
  open threads and a live brief preview.
- **Production room** — stage rail, outline scoring, manuscript, cast, picture,
  room log, audio player, critic report, approval history, and the active gate.
- **Bibles** — editable series bible, canon ledger, and the full cast with voices,
  desires, fears, secrets and relationships.
- **Archive** — searchable shelf with status filters and live updates.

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
  lullaroo.db              series + character bibles, episodes, events
  checkpoints.sqlite       LangGraph resumable state
  bibles/                  readable mirrors of both bibles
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
| No narration | Set `OPENAI_API_KEY`; otherwise the line renders timed silence by design |
| No images | Set `FAL_KEY`; otherwise the line renders procedural title cards |
| Episode stuck after restart | Use **Continue the run** in the room; checkpoints are durable |
| CORS errors | Add the studio origin to `CORS_ORIGINS` |

---

## License

Private project. All rights reserved.
