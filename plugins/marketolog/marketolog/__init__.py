"""marketolog plugin — Marketolog delegates through Kanban; its tools act on the client's own accounts, each behind
the user's Telegram button:
- ads_activate: making the campaign of an ad that targetolog planned — switched on or paused, as the user says —
  after the user's button, or discarding the plan (ads/boost.py);
- instagram_post_prepare / instagram_publish: posting the team's finished work to the client's Instagram now or at a
  set time (publish/tools.py; a gateway thread posts the scheduled ones).
Two hooks guard both: pre_tool_call sends the call to Hermes' approval buttons in Telegram, post_approval_response
records the user's tap, and the tool refuses without that tap.
One transform hook on the final answer:
1. media_dedup — drops MEDIA lines for files a Kanban worker already delivered (otherwise the user gets them twice);
2. textfix — repairs Cyrillic letters or words that slipped into a Latin-script (Uzbek) answer.
Plus live_status — a gateway thread that keeps "typing…" on and one status message updated while Kanban workers run.
And a weekly refresh of the Instagram API token (social_media/instagram_api.py), so it never expires.
Hermes keeps only the first hook result, so both run inside one hook. ads/, common/ and social_media/ come from
plugins/shared/ (deploy.sh)."""

from .ads import boost, report as ads_report, schemas as ads_schemas
from .publish import schemas as publish_schemas, tools as publish
from .common import context_limit, panel_gate, start, textfix, uz_ui, voice
from . import live_status, quiet_done
from .social_media import instagram_api
from .media_dedup import strip_delivered


def transform_llm_output(response_text: str = "", **kwargs):
    uz_ui.expandable_quotes()      # the Telegram adapter may load after register(): patch it before the answer goes out
    text = strip_delivered(response_text) or response_text
    fixed = textfix.fix(text)
    if fixed is not None:
        return fixed
    return text if text != response_text else None


def pre_tool_call(**kwargs):
    return boost.pre_tool_call(**kwargs) or publish.pre_tool_call(**kwargs)


def post_approval_response(**kwargs):
    boost.post_approval_response(**kwargs)
    publish.post_approval_response(**kwargs)
    return None


def register(ctx):
    uz_ui.apply()   # "(Recommended)" → "(Tavsiya)", lone photo → Uzbek caption
    ctx.register_hook("transform_llm_output", transform_llm_output)
    ctx.register_hook("post_api_request", context_limit.post_api_request)   # context tokens per chat session
    ctx.register_hook("pre_transcription", voice.pre_transcription)   # a voice message: the client's language named
    # the client's panel decides who is answered (its Bot users page), at every message; the answers go there too
    ctx.register_hook("pre_gateway_dispatch", panel_gate.pre_gateway_dispatch)
    ctx.register_hook("pre_gateway_dispatch", panel_gate.behind(start.pre_gateway_dispatch))   # /start → greeting + new chat
    ctx.register_hook("pre_gateway_dispatch", panel_gate.behind(context_limit.pre_gateway_dispatch))   # limit reached → /new
    ctx.register_hook("pre_gateway_dispatch", panel_gate.behind(live_status.note_incoming))   # the user wrote: card goes under
    ctx.register_hook("pre_llm_call", panel_gate.pre_llm_call)
    ctx.register_hook("post_api_request", panel_gate.post_api_request)
    ctx.register_hook("post_llm_call", panel_gate.post_llm_call)
    ctx.register_hook("pre_tool_call", pre_tool_call)          # ads_activate, instagram_publish → Telegram buttons
    ctx.register_hook("post_approval_response", post_approval_response)   # the tap both tools require
    ctx.register_tool(name="ads_activate", toolset="ads", schema=ads_schemas.ADS_ACTIVATE, handler=boost.ads_activate)
    # Stopping an ad is the user's own chat with Marketolog too, behind the same button (2026-12-18: "to'xtatishga
    # targetologdan so'ra deyapti — Marketolog ham qila olsin"); a Kanban worker has nobody to tap it.
    ctx.register_tool(name="ads_pause", toolset="ads", schema=ads_schemas.ADS_PAUSE, handler=ads_report.ads_pause)
    ctx.register_tool(name="ads_report", toolset="ads", schema=ads_schemas.ADS_REPORT, handler=ads_report.ads_report)
    ctx.register_tool(name="instagram_post_prepare", toolset="publish",
                      schema=publish_schemas.INSTAGRAM_POST_PREPARE, handler=publish.instagram_post_prepare)
    ctx.register_tool(name="instagram_publish", toolset="publish",
                      schema=publish_schemas.INSTAGRAM_PUBLISH, handler=publish.instagram_publish)
    live_status.start()          # Telegram: typing + one live status message while Kanban workers run
    quiet_done.apply()           # private chat: no raw "✔ tayyor" notices; a step's files follow the answer
    instagram_api.keep_token_fresh()   # the Instagram token (60 days) is extended every week
    publish.start_scheduler()          # approved posts with a time go out when it comes
