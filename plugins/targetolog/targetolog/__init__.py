"""targetolog plugin — the targetolog's tools, all from plugins/shared/ (joined in by plugins/deploy.sh), only what
the job needs:

ads/           ads_report (toolset ads_read — the own ad account's results, computed in code), ads_check (ads_read too
               — can an ad be launched now: a real test, nothing created or spent); cron gets only these two,
               ads_pause, ads_boost_prepare (toolset ads — a plan of an ad
               from an own post or a file: nothing is made in the ad account); ads_activate (toolset ads_activate — enabled only for the targetolog's own
               Telegram bot, never in Kanban: starts a boost after the user's approval button, the same two locks
               as Marketolog's)
social_media/  instagram_insights only — the own account's posts, to pick the one worth boosting (official API, free)
content/       content_find / content_note_save — the client brief, audience insights, competitors, the ads log
documents/     document_read — an Ads Manager export or a file the client sends; document_create — the analysis or
               plan as Word / PDF; spreadsheet_create — campaign tables as Excel
video/         video_watch only (frames + transcript of a video the client sends — the Reels to boost, an ad to judge;
               toolset video_watch, not for cron); no video_study (Gemini, paid)
"""

from .ads import boost, check, report, schemas as ads_schemas
from .content import schemas as content_schemas, tools as content_tools
from .business import schemas as business_schemas, tools as business_tools
from .documents import schemas as document_schemas, tools as document_tools
from .social_media import instagram_api, schemas as social_schemas
from .video import schemas as video_schemas, video_watch

from .common import context_limit, panel_gate, progress, start, team_chat, textfix, uz_ui, voice


def register(ctx):
    ctx.register_tool(name="business_stats", toolset="business", schema=business_schemas.BUSINESS_STATS,
                      handler=business_tools.business_stats)   # the client's CRM numbers, read-only
    uz_ui.apply()   # "(Recommended)" → "(Tavsiya)", lone photo → Uzbek caption
    ctx.register_hook("transform_llm_output", textfix.transform_llm_output)   # repairs slipped Cyrillic words
    ctx.register_hook("post_api_request", context_limit.post_api_request)   # context tokens per chat session
    ctx.register_hook("pre_transcription", voice.pre_transcription)   # a voice message: the client's language named
    # the client's panel decides who is answered (its Bot users page), at every message; the answers go there too
    ctx.register_hook("pre_gateway_dispatch", panel_gate.pre_gateway_dispatch)
    ctx.register_hook("pre_gateway_dispatch", panel_gate.behind(start.pre_gateway_dispatch))   # /start → greeting + new chat
    ctx.register_hook("pre_gateway_dispatch", panel_gate.behind(context_limit.pre_gateway_dispatch))   # limit reached → /new
    ctx.register_hook("pre_llm_call", panel_gate.pre_llm_call)
    ctx.register_hook("post_api_request", panel_gate.post_api_request)
    ctx.register_hook("post_llm_call", panel_gate.post_llm_call)
    ctx.register_tool(name="team_post", toolset="team",   # talk in the team group (Kanban)
                      schema=team_chat.TEAM_POST, handler=team_chat.team_post)
    ctx.register_hook("pre_tool_call", progress.pre_tool_call)   # live progress lines for the user's chat (Kanban)
    ctx.register_hook("pre_tool_call", boost.pre_tool_call)          # ads_activate → the user's Telegram buttons
    ctx.register_hook("post_approval_response", boost.post_approval_response)   # the tap ads_activate requires
    ctx.register_tool(name="ads_activate", toolset="ads_activate",
                      schema=ads_schemas.ADS_ACTIVATE, handler=boost.ads_activate)
    ctx.register_tool(name="ads_report", toolset="ads_read",          # read-only: the only ads tool cron runs get
                      schema=ads_schemas.ADS_REPORT, handler=report.ads_report)
    ctx.register_tool(name="ads_check", toolset="ads_read",           # a test: reads and Meta's validate_only
                      schema=ads_schemas.ADS_CHECK, handler=check.ads_check)
    ctx.register_tool(name="ads_audiences", toolset="ads_read", schema=ads_schemas.ADS_AUDIENCES,
                      handler=report.ads_audiences)   # saved audiences for retargeting, read-only
    ctx.register_tool(name="ads_pause", toolset="ads", schema=ads_schemas.ADS_PAUSE, handler=report.ads_pause)
    ctx.register_tool(name="ads_boost_prepare", toolset="ads",
                      schema=ads_schemas.ADS_BOOST_PREPARE, handler=boost.ads_boost_prepare)
    ctx.register_tool(name="instagram_insights", toolset="instagram",
                      schema=social_schemas.INSTAGRAM_INSIGHTS, handler=instagram_api.instagram_insights)
    ctx.register_tool(name="content_find", toolset="content",
                      schema=content_schemas.CONTENT_FIND, handler=content_tools.content_find)
    ctx.register_tool(name="content_note_save", toolset="content",
                      schema=content_schemas.CONTENT_NOTE_SAVE, handler=content_tools.content_note_save)
    ctx.register_tool(name="document_read", toolset="documents",
                      schema=document_schemas.DOCUMENT_READ, handler=document_tools.document_read)
    ctx.register_tool(name="document_create", toolset="documents",
                      schema=document_schemas.DOCUMENT_CREATE, handler=document_tools.document_create)
    ctx.register_tool(name="spreadsheet_create", toolset="documents",
                      schema=document_schemas.SPREADSHEET_CREATE, handler=document_tools.spreadsheet_create)
    ctx.register_tool(name="video_watch", toolset="video_watch",
                      schema=video_schemas.VIDEO_WATCH, handler=video_watch.video_watch)
