"""designer plugin — the designer's tools. The image itself comes from Hermes' own image_generate (toolset
image_gen, OpenAI GPT Image with the existing key, or FAL when FAL_KEY is set); this plugin adds what the image model
cannot do — exact text, the format checks — plus the shared modules from plugins/shared/ (joined in by
plugins/deploy.sh):

design/        design_text_layer / design_check / design_carousel_slice (Pillow: text over the image, format tests)
content/       content_plan_save / content_script_save / content_note_save / content_find (the shared database:
               upstream texts, brand_kit and design_log notes)
documents/     document_read (a brief or brand book the client sent), document_create (a brief, brand book or
               design report as Word / PDF), spreadsheet_create (Excel)
library/       book_ingest / lesson_find / book_delete (design books and learned techniques)
social_media/  instagram_profile / instagram_posts (reference posts, the client's feed — Apify, paid)
"""

from .content import schemas as content_schemas, tools as content_tools
from .design import schemas as design_schemas, tools as design_tools
from .documents import schemas as document_schemas, tools as document_tools
from .library import books, lessons, schemas as library_schemas
from .social_media import instagram, schemas as social_schemas

from .common import context_limit, panel_gate, progress, start, team_chat, textfix, uz_ui, voice


def register(ctx):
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
    ctx.register_tool(name="design_text_layer", toolset="design",
                      schema=design_schemas.DESIGN_TEXT_LAYER, handler=design_tools.design_text_layer)
    ctx.register_tool(name="design_check", toolset="design",
                      schema=design_schemas.DESIGN_CHECK, handler=design_tools.design_check)
    ctx.register_tool(name="design_carousel_slice", toolset="design",
                      schema=design_schemas.DESIGN_CAROUSEL_SLICE, handler=design_tools.design_carousel_slice)
    ctx.register_tool(name="content_plan_save", toolset="content",
                      schema=content_schemas.CONTENT_PLAN_SAVE, handler=content_tools.content_plan_save)
    ctx.register_tool(name="content_script_save", toolset="content",
                      schema=content_schemas.CONTENT_SCRIPT_SAVE, handler=content_tools.content_script_save)
    ctx.register_tool(name="content_note_save", toolset="content",
                      schema=content_schemas.CONTENT_NOTE_SAVE, handler=content_tools.content_note_save)
    ctx.register_tool(name="content_find", toolset="content",
                      schema=content_schemas.CONTENT_FIND, handler=content_tools.content_find)
    ctx.register_tool(name="document_read", toolset="documents",
                      schema=document_schemas.DOCUMENT_READ, handler=document_tools.document_read)
    ctx.register_tool(name="document_create", toolset="documents",
                      schema=document_schemas.DOCUMENT_CREATE, handler=document_tools.document_create)
    ctx.register_tool(name="spreadsheet_create", toolset="documents",
                      schema=document_schemas.SPREADSHEET_CREATE, handler=document_tools.spreadsheet_create)
    ctx.register_tool(name="book_ingest", toolset="library",
                      schema=library_schemas.BOOK_INGEST, handler=books.book_ingest)
    ctx.register_tool(name="lesson_find", toolset="library",
                      schema=library_schemas.LESSON_FIND, handler=lessons.lesson_find)
    ctx.register_tool(name="book_delete", toolset="library",
                      schema=library_schemas.BOOK_DELETE, handler=books.book_delete)
    ctx.register_tool(name="instagram_profile", toolset="instagram",
                      schema=social_schemas.INSTAGRAM_PROFILE, handler=instagram.instagram_profile)
    ctx.register_tool(name="instagram_posts", toolset="instagram",
                      schema=social_schemas.INSTAGRAM_POSTS, handler=instagram.instagram_posts)
