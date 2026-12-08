**Prompt for Claude Code:**

Build a complete LangGraph-based multi-agent harness for daily AI audio story production with simple animated video support. Use DeepSeek as the default LLM for all agents for now.

### Goal
Create a production system that takes a genre/formula + short episode brief and produces:
1. Episode outline
2. Full script
3. Continuity-checked & engagement-polished script
4. TTS-ready formatted script
5. Audio (via ElevenLabs or Google Cloud Chirp 3 HD)
6. Simple animated video (Flux images + Ken Burns style motion)
7. Final packaged episode

The system must support human-in-the-loop gates and be usable through a clean web frontend.

### Core Requirements

**Backend (LangGraph)**
- Use LangGraph to orchestrate a stateful graph with the following nodes/agents:
  - Series Architect
  - Character Bible Keeper
  - Episode Plotter
  - Script Writer
  - Continuity Checker
  - Engagement Optimizer
  - Quality Critic
  - Style & Voice Adapter
  - Production Adapter
  - Animation / Video Composer

- Implement loops for:
  - Outline generation + scoring
  - Script + continuity + engagement polish
  - Final QC

- Human interrupt / approval gates at:
  - After outline
  - After polished script
  - After audio + video generation
  - Final approval

- Persistent memory: Series Bible, Character Bible, Episode History (use simple JSON or SQLite for now).

- Model: DeepSeek (via OpenAI-compatible API). Make the model easily swappable later.

**Tools the agents can use**
- File read/write (for bibles and scripts)
- ElevenLabs / Google Cloud Chirp 3 HD TTS
- Flux.1 Schnell image generation
- Basic video assembly (ffmpeg / moviepy style Ken Burns)

**Frontend**
- Simple but clean web UI (Next.js or Streamlit is fine, prefer Next.js if possible)
- Features:
  - Start new episode (genre/formula selector + brief)
  - View current graph state and agent outputs
  - Human approval / edit interface at each gate
  - Download final script, audio, and video
  - View Series Bible and Character Bible
  - History of previous episodes

**Project Structure**
- Clear separation: `graph/`, `agents/`, `tools/`, `memory/`, `frontend/`
- Environment variables for all API keys
- README with setup instructions

### Sample System Prompt (for agents)

```text
You are a specialized agent in a professional audio story production pipeline. 
Your only job is to perform your assigned role at the highest quality. 
Be concise, precise, and follow the series bible and character bible strictly. 
Never invent new major plot points or characters unless explicitly instructed. 
Output only the requested format.
```

### Sample User Prompt (episode start)

```text
Genre/Formula: Enemies-to-lovers with high tension and a major betrayal cliffhanger
Episode Goal: Escalate the forced proximity and plant the seed of betrayal
Target length: 15 minutes
Tone: Dark romantic suspense
Open threads from previous episode: [list]
```

### Additional Instructions
- Make the graph resumable (checkpointing).
- Add clear logging so we can see which agent is running.
- Include example Series Bible and Character Bible files.
- Keep costs low (DeepSeek + Flux Schnell + ElevenLabs / Chirp 3 HD).
- Code should be production-ready and well-commented.

Start by creating the full project structure, then implement the LangGraph workflow, agents, tools, and finally the frontend.
