# yappr-translator

The LiveKit voice agent for **Yappr** — a real-time bidirectional translator. Two people speak
different languages into one phone. This agent transcribes, translates, and speaks the translation
so each person hears the other in their own language.

This repo contains ONLY the voice agent. The web app (Next.js) lives in a separate repo (`Yappr`).

## Tech Stack

- **Runtime:** Python 3.10+ with `uv` package manager
- **Framework:** LiveKit Agents SDK v1.8 (`livekit-agents~=1.8`)
- **STT:** AssemblyAI via LiveKit Inference (`assemblyai/assemblyai-stt-3-7-realtime-agent`)
- **LLM:** Google Gemma 4 31B via LiveKit Inference (`google/gemma-4-31b-it`)
- **TTS:** Fish Audio S2.1 Pro via LiveKit Inference (`fishaudio/s2.1-pro`)
- **Linting:** Ruff

## Architecture

```
src/
├── agent.py              # Entry point: AgentServer, session handler, captions, timer
├── yappr_translator.py   # YapprTranslator(Agent) class: translation instructions
└── __init__.py
tests/
├── test_agent.py         # In-process tests
scenarios.yaml            # Simulation scenarios for `lk agent simulate text`
```

## Agent Contract (with the Yappr web app)

### Agent name
Must register as `yappr-translator` — matches what the web app dispatches.

### Dispatch metadata
The web app dispatches this agent into a room named `tr_<sessionId>` with metadata JSON:

```json
{
  "sessionId": "cm4x7abc0000108l5ghij1234",
  "myLanguage": "en",
  "theirLanguage": "hi",
  "maxSeconds": 160
}
```

- `myLanguage`: the language of the user who started the session ("me").
- `theirLanguage`: the language of the other person ("them").
- `maxSeconds`: max session length in real seconds (already divided by translator rate).

Access via `ctx.job.metadata` (raw string — parse with `json.loads()`).

### What the agent must do
1. **Join the room and send `{ "type": "agent_joined" }`** via data channel so the client knows the agent connected.
2. **Listen to mic audio**, transcribe via STT, translate via LLM, and speak via TTS.
3. **Send captions** via data channel for each utterance:
   ```json
   {
     "id": "1",
     "speaker": "me",
     "original": "Hello, how are you?",
     "originalLang": "en",
     "translation": "नमस्ते, आप कैसे हैं?",
     "translationLang": "hi",
     "final": true
   }
   ```
4. **Listen for direction overrides** from the client:
   ```json
   { "type": "direction", "speaker": "auto" | "me" | "them" }
   ```
5. **Stop** when `maxSeconds` elapses or the user disconnects. No HTTP callbacks needed — the web app handles billing.

### Pipeline
```
Mic audio → STT (auto-detect language) → LLM (translate only) → TTS (target language) → Speaker
```

### Echo rule
The AgentSession framework handles echo cancellation internally — it mutes STT while TTS is playing.

## Key SDK Patterns

### Reading dispatch metadata
```python
meta = json.loads(ctx.job.metadata or "{}")
```

### Speech events
- `session.on("user_input_transcribed")` — fires with `event.transcript`, `event.is_final`, `event.language`
- `session.on("conversation_item_added")` — fires when LLM response is committed (`event.item.role`, `event.item.text_content`)

### Data channel
```python
# Publish to all participants (no topic filter needed)
await ctx.room.local_participant.publish_data(
    json.dumps(payload), reliable=True
)

# Listen for data from participants
@ctx.room.on("data_received")
def on_data(dp):
    payload = json.loads(dp.data)
```

### Timer
```python
asyncio.create_task(asyncio.sleep(max_seconds))
# then session.shutdown(drain=True)
```

### User disconnect
```python
ctx.room.on("participant_disconnected")  # room-level
session.on("close")                       # session-level
```

## Environment Variables

| Variable | Description |
|---|---|
| `LIVEKIT_URL` | LiveKit server URL (e.g. `wss://your-project.livekit.cloud`) |
| `LIVEKIT_API_KEY` | LiveKit API key |
| `LIVEKIT_API_SECRET` | LiveKit API secret |

No web app URL or shared secret needed — the agent communicates via LiveKit data channels only.

## Commands

```bash
uv sync                  # Install dependencies
uv run src/agent.py dev  # Run in dev mode (connects to LiveKit Cloud)
uv run ruff format       # Format code
uv run ruff check        # Lint
uv run pytest            # Run tests
lk agent console         # Talk to agent in terminal
lk agent debugger start  # Start text debugger
lk agent simulate text --scenarios scenarios.yaml  # Run simulations
```

## Also read
- `AGENTS.md` — LiveKit-specific best practices (workflows, testing, debugging, deployment)
