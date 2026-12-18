import asyncio
import json
import logging

from dotenv import load_dotenv
from livekit.agents import (
    AgentServer,
    AgentSession,
    JobContext,
    cli,
    inference,
    llm,
)

from yappr_translator import YapprTranslator

logger = logging.getLogger("yappr-translator")

load_dotenv(".env.local")

server = AgentServer()

LANGUAGE_NAMES = {
    "en": "English",
    "hi": "Hindi",
    "bn": "Bengali",
    "mr": "Marathi",
    "ta": "Tamil",
    "te": "Telugu",
    "gu": "Gujarati",
    "kn": "Kannada",
    "ml": "Malayalam",
    "pa": "Punjabi",
    "ur": "Urdu",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "ja": "Japanese",
    "pt": "Portuguese",
    "ar": "Arabic",
}


@server.rtc_session(agent_name="yappr-translator")
async def entrypoint(ctx: JobContext):
    # ── Parse dispatch metadata ──────────────────────────────────
    meta = json.loads(ctx.job.metadata or "{}")
    session_id: str = meta.get("sessionId", "")
    my_lang: str = meta.get("myLanguage", "en")
    their_lang: str = meta.get("theirLanguage", "es")
    max_seconds: int = meta.get("maxSeconds", 300)

    my_name = LANGUAGE_NAMES.get(my_lang, my_lang)
    their_name = LANGUAGE_NAMES.get(their_lang, their_lang)

    ctx.log_context_fields = {
        "room": ctx.room.name,
        "sessionId": session_id,
        "languages": f"{my_lang}↔{their_lang}",
    }
    logger.info(
        "Translator session — %s ↔ %s, max %ds", my_name, their_name, max_seconds
    )

    # ── Mutable state ────────────────────────────────────────────
    direction = "auto"  # "auto", "me", "them"
    caption_id = 0
    last_original = ""
    last_original_lang = ""
    last_speaker: str = "me"

    # ── Build agent and session ──────────────────────────────────
    agent = YapprTranslator(my_lang, their_lang, my_name, their_name)

    session = AgentSession(
        stt=inference.STT(
            model="deepgram/nova-3",
            language="multi",
            extra_kwargs={"detect_language": True},
        ),
        tts=inference.TTS(model="fishaudio/s2.1-pro"),
    )

    # ── Background task tracking ─────────────────────────────────
    _bg: set[asyncio.Task] = set()

    def _fire(coro) -> None:
        task = asyncio.ensure_future(coro)
        _bg.add(task)
        task.add_done_callback(_bg.discard)

    # ── Caption helper ───────────────────────────────────────────
    async def publish_caption(
        cid: int,
        speaker: str,
        original: str,
        orig_lang: str,
        translation: str,
        trans_lang: str,
        final: bool,
    ) -> None:
        try:
            await ctx.room.local_participant.publish_data(
                json.dumps(
                    {
                        "id": str(cid),
                        "speaker": speaker,
                        "original": original,
                        "originalLang": orig_lang,
                        "translation": translation,
                        "translationLang": trans_lang,
                        "final": final,
                    }
                ),
                reliable=True,
            )
        except Exception:
            logger.exception("Caption publish failed")

    # ── Listen for direction overrides from client ───────────────
    @ctx.room.on("data_received")
    def on_data_received(dp):
        nonlocal direction
        try:
            raw = dp.data if hasattr(dp, "data") else dp
            if isinstance(raw, (bytes, bytearray)):
                payload = json.loads(raw.decode("utf-8"))
            else:
                payload = json.loads(str(raw))
            if payload.get("type") == "direction":
                direction = payload.get("speaker", "auto")
                agent.update_direction(direction)
                logger.info("Direction → %s", direction)
        except Exception:
            pass

    # ── Determine speaker from direction + detected language ─────
    def resolve_speaker(detected_lang: str | None) -> tuple[str, str, str]:
        """Returns (speaker, original_lang, translation_lang)."""
        if direction == "me":
            return "me", my_lang, their_lang
        if direction == "them":
            return "them", their_lang, my_lang
        # Auto: check detected language
        det = (detected_lang or "").lower()
        if det.startswith(their_lang):
            return "them", their_lang, my_lang
        return "me", my_lang, their_lang

    # ── Wire caption events ──────────────────────────────────────
    @session.on("user_input_transcribed")
    def on_user_transcribed(event):
        nonlocal caption_id, last_original, last_original_lang, last_speaker
        text = (event.transcript or "").strip()
        if not text:
            return

        detected = getattr(event, "language", None)
        speaker, orig_lang, trans_lang = resolve_speaker(detected)

        if event.is_final:
            caption_id += 1
            last_original = text
            last_original_lang = orig_lang
            last_speaker = speaker
            _fire(
                publish_caption(caption_id, speaker, text, orig_lang, "", trans_lang, False)
            )
        else:
            # Interim — use next id so it doesn't overwrite a finalized caption
            _fire(
                publish_caption(
                    caption_id + 1, speaker, text, orig_lang, "", trans_lang, False
                )
            )

    @session.on("conversation_item_added")
    def on_reply(event):
        if not isinstance(event.item, llm.ChatMessage) or event.item.role != "assistant":
            return
        text = (event.item.text_content or "").strip()
        if not text or not last_original:
            return

        trans_lang = their_lang if last_speaker == "me" else my_lang
        _fire(
            publish_caption(
                caption_id,
                last_speaker,
                last_original,
                last_original_lang,
                text,
                trans_lang,
                True,
            )
        )

    # ── Start session and connect ────────────────────────────────
    await session.start(agent=agent, room=ctx.room)
    await ctx.connect()

    # ── Signal frontend that the agent is ready ──────────────────
    await ctx.room.local_participant.publish_data(
        json.dumps({"type": "agent_joined"}),
        reliable=True,
    )
    logger.info("Agent joined signal sent")

    # ── Max-time timer ───────────────────────────────────────────
    async def _timer():
        await asyncio.sleep(max_seconds)
        logger.info("Timer expired after %d seconds", max_seconds)
        await asyncio.sleep(2)
        session.shutdown(drain=True)

    timer_task = asyncio.create_task(_timer())

    # ── User disconnect detection ────────────────────────────────
    @ctx.room.on("participant_disconnected")
    def on_participant_left(participant):
        logger.info("Participant disconnected: %s", participant.identity)
        timer_task.cancel()
        session.shutdown(drain=True)

    @session.on("close")
    def on_session_close():
        timer_task.cancel()


if __name__ == "__main__":
    cli.run_app(server)
