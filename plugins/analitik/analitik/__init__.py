"""analitik plugin — the analyst's tools, all from plugins/shared/ (joined in by plugins/deploy.sh), by section:

social_media/  own account — instagram_insights (official API, free); competitors and other accounts —
               instagram_discovery first (official Business Discovery, free; toolset instagram_discovery, also open
               to teammates over A2A), then instagram_profile / instagram_posts / instagram_reels,
               youtube_channel / youtube_search (Apify),
               meta_ads (competitors' ads, Meta Ad Library)
ads/           ads_report only — the own Meta ad account's results, read-only, for the target history (toolset
               ads_read: pausing and boosting stay with the targetolog)
video/         video_watch (frames + transcript, deep editing analysis), video_study (long videos via Gemini)
content/       content_find / content_note_save (the notes the team reads: account_audit, competitor, trend,
               ads_history, audience_insights), content_plan_save (only the results of published plan items)
documents/     document_read / document_create / spreadsheet_create — reports and dashboards
"""

from .ads import funnel, report
from .ads import schemas as ads_schemas
from .content import schemas as content_schemas, tools as content_tools
from .business import schemas as business_schemas, tools as business_tools
from .documents import schemas as document_schemas, tools as document_tools
from .social_media import instagram, instagram_api, meta_ads, schemas as social_schemas, youtube
from .video import schemas as video_schemas, video_study, video_watch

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
    ctx.register_tool(name="instagram_insights", toolset="instagram",
                      schema=social_schemas.INSTAGRAM_INSIGHTS, handler=instagram_api.instagram_insights)
    ctx.register_tool(name="instagram_discovery", toolset="instagram_discovery",
                      schema=social_schemas.INSTAGRAM_DISCOVERY, handler=instagram_api.instagram_discovery)
    own_first = instagram_api.own_account_first      # the own connected account → instagram_insights, not Apify
    ctx.register_tool(name="instagram_profile", toolset="instagram",
                      schema=social_schemas.INSTAGRAM_PROFILE, handler=own_first(instagram.instagram_profile))
    ctx.register_tool(name="instagram_posts", toolset="instagram",
                      schema=social_schemas.INSTAGRAM_POSTS, handler=own_first(instagram.instagram_posts))
    ctx.register_tool(name="instagram_reels", toolset="instagram",
                      schema=social_schemas.INSTAGRAM_REELS, handler=own_first(instagram.instagram_reels))
    ctx.register_tool(name="youtube_channel", toolset="youtube",
                      schema=social_schemas.YOUTUBE_CHANNEL, handler=youtube.youtube_channel)
    ctx.register_tool(name="youtube_search", toolset="youtube",
                      schema=social_schemas.YOUTUBE_SEARCH, handler=youtube.youtube_search)
    ctx.register_tool(name="meta_ads", toolset="meta_ads",
                      schema=social_schemas.META_ADS, handler=meta_ads.meta_ads)
    ctx.register_tool(name="ads_report", toolset="ads_read", schema=ads_schemas.ADS_REPORT, handler=report.ads_report)
    # what the ads brought in money (the #target funnel, sales, ROMI): the client's panel counts it, read-only
    ctx.register_tool(name="sales_funnel", toolset="ads_read", schema=ads_schemas.SALES_FUNNEL, handler=funnel.sales_funnel)
    # the cars that stand idle (what to advertise now): the working fleet's rentals, read-only, no plate or owner
    ctx.register_tool(name="idle_cars", toolset="ads_read", schema=ads_schemas.IDLE_CARS, handler=funnel.idle_cars)
    ctx.register_tool(name="video_watch", toolset="video_watch",
                      schema=video_schemas.VIDEO_WATCH, handler=video_watch.video_watch)
    ctx.register_tool(name="video_study", toolset="video_watch",
                      schema=video_schemas.VIDEO_STUDY, handler=video_study.video_study)
    ctx.register_tool(name="content_find", toolset="content",
                      schema=content_schemas.CONTENT_FIND, handler=content_tools.content_find)
    ctx.register_tool(name="content_note_save", toolset="content",
                      schema=content_schemas.CONTENT_NOTE_SAVE, handler=content_tools.content_note_save)
    ctx.register_tool(name="content_plan_save", toolset="content",
                      schema=content_schemas.CONTENT_PLAN_SAVE, handler=content_tools.content_plan_save)
    ctx.register_tool(name="document_read", toolset="documents",
                      schema=document_schemas.DOCUMENT_READ, handler=document_tools.document_read)
    ctx.register_tool(name="document_create", toolset="documents",
                      schema=document_schemas.DOCUMENT_CREATE, handler=document_tools.document_create)
    ctx.register_tool(name="spreadsheet_create", toolset="documents",
                      schema=document_schemas.SPREADSHEET_CREATE, handler=document_tools.spreadsheet_create)
