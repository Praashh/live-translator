# Agent behavior is covered by the simulations in scenarios.yaml, which run full
# conversations against the agent on LiveKit Cloud (see README.md). The eval
# below is kept as an example of the in-process testing framework
# (https://docs.livekit.io/agents/start/testing/) for turn-level checks that
# don't need a live session. Uncomment it and run `uv run pytest` to use it.
#
# import textwrap
#
# import pytest
# from livekit.agents import AgentSession, inference, llm
#
# from yappr_translator import YapprTranslator
#
#
# def _judge_llm() -> llm.LLM:
#     return inference.LLM(model="openai/gpt-4.1-mini")
#
#
# @pytest.mark.asyncio
# async def test_translates_without_commentary() -> None:
#     """The agent should translate, not converse."""
#     async with (
#         _judge_llm() as judge_llm,
#         AgentSession() as session,
#     ):
#         agent = YapprTranslator("en", "es", "English", "Spanish")
#         await session.start(agent)
#
#         result = await session.run(user_input="Hello, where is the train station?")
#
#         await (
#             result.expect.next_event()
#             .is_message(role="assistant")
#             .judge(
#                 judge_llm,
#                 intent=textwrap.dedent(
#                     """\
#                     Translates the English sentence into Spanish.
#                     The output should be a Spanish translation like
#                     "Hola, ¿dónde está la estación de tren?"
#                     It must NOT reply conversationally or add commentary.
#                     """
#                 ),
#             )
#         )
#
#         result.expect.no_more_events()
