"""content_maker plugin — content-maker's hands-on tools, one folder per job.
(Marketolog, the team lead profile, has no plugin: it delegates via Kanban.)

All modules come from plugins/shared/ (one source for every worker — the same content
database and library format), joined in by plugins/deploy.sh:

common/        shared clients: profile env, Apify, Gemini
video/         video_watch (short clips: frames + transcript), video_study (long videos via Gemini) — reference videos
               for scripts and video lessons; accounts, competitors and trends are the analitik's (no social_media here)
content/       content_plan_save / content_script_save / content_note_save / content_find (plans and scripts database)
documents/     document_read / document_create / spreadsheet_create / content_export (read and make Word, PDF, Excel, PowerPoint)
library/       book_ingest / lesson_save / lesson_find / book_delete (books -> chapter notes in the knowledge library)

Every folder keeps its tool schemas (what the LLM sees) in its own schemas.py.
"""

from .content import schemas as content_schemas, tools as content_tools
from .business import schemas as business_schemas, tools as business_tools
from .documents import schemas as document_schemas, tools as document_tools
from .library import books, lessons, schemas as library_schemas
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
    ctx.register_tool(name="video_watch", toolset="video_watch",
                      schema=video_schemas.VIDEO_WATCH, handler=video_watch.video_watch)
    ctx.register_tool(name="video_study", toolset="video_watch",
                      schema=video_schemas.VIDEO_STUDY, handler=video_study.video_study)
    ctx.register_tool(name="book_ingest", toolset="library",
                      schema=library_schemas.BOOK_INGEST, handler=books.book_ingest)
    ctx.register_tool(name="lesson_save", toolset="library",
                      schema=library_schemas.LESSON_SAVE, handler=lessons.lesson_save)
    ctx.register_tool(name="lesson_find", toolset="library",
                      schema=library_schemas.LESSON_FIND, handler=lessons.lesson_find)
    ctx.register_tool(name="book_delete", toolset="library",
                      schema=library_schemas.BOOK_DELETE, handler=books.book_delete)
    ctx.register_tool(name="content_plan_save", toolset="content",
                      schema=content_schemas.CONTENT_PLAN_SAVE, handler=content_tools.content_plan_save)
    ctx.register_tool(name="content_script_save", toolset="content",
                      schema=content_schemas.CONTENT_SCRIPT_SAVE, handler=content_tools.content_script_save)
    ctx.register_tool(name="content_note_save", toolset="content",
                      schema=content_schemas.CONTENT_NOTE_SAVE, handler=content_tools.content_note_save)
    ctx.register_tool(name="content_find", toolset="content",
                      schema=content_schemas.CONTENT_FIND, handler=content_tools.content_find)
    ctx.register_tool(name="document_create", toolset="documents",
                      schema=document_schemas.DOCUMENT_CREATE, handler=document_tools.document_create)
    ctx.register_tool(name="spreadsheet_create", toolset="documents",
                      schema=document_schemas.SPREADSHEET_CREATE, handler=document_tools.spreadsheet_create)
    ctx.register_tool(name="document_read", toolset="documents",
                      schema=document_schemas.DOCUMENT_READ, handler=document_tools.document_read)
    ctx.register_tool(name="content_export", toolset="documents",
                      schema=document_schemas.CONTENT_EXPORT, handler=document_tools.content_export)
