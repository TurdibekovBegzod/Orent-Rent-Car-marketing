"""Schema the LLM sees for book_ingest."""

BOOK_INGEST = {
    "name": "book_ingest",
    "description": (
        "Add a book or document (PDF — scanned too, DOCX, TXT, MD) to this agent's knowledge library (or the "
        "shared one). Gemini reads "
        "the whole book — text AND pictures: diagrams, charts, tables, screenshots and ad samples, including the "
        "text written inside them. Each book gets its own folder books/<author>/<book>/ and is never merged with "
        "other books: BOOK.md (short: summary, core principles, which chapters cover which topic, a one-line "
        "index of every chapter) and references/chNN_<chapter>.md (one chapter's full notes: ideas, frameworks, "
        "checklists, examples, figures, quotes with page numbers). Each library has an INDEX.md listing its books and topics. Do not add every file you get: use it only "
        "when the user asks to keep a book in the library, or after they agree to keep an important marketing / "
        "content / sales / brand book you offered to save. For a one-off task just read the file with "
        "document_read. A book already in the library is not read again. Takes 2-5 minutes."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "path": {"type": "string",
                     "description": "Path to the file: the attachment path from the chat, an absolute path, or a "
                                    "file name inside the library inbox/"},
            "focus": {"type": "string",
                      "description": "Optional: what the user cares about most, e.g. 'hooks' or 'storytelling for Reels'"},
            "title": {"type": "string", "description": "Optional: book title, if the file does not show it"},
            "author": {"type": "string", "description": "Optional: author, if the file does not show it"},
            "library": {"type": "string", "enum": ["own", "shared"],
                        "description": "Whose library: 'own' (default) = this agent's library; 'shared' = the "
                                       "library every agent reads — only for books several roles need"},
        },
        "required": ["path"],
    },
}


BOOK_DELETE = {
    "name": "book_delete",
    "description": (
        "Delete a book or a video lesson from this agent's knowledge library (or the shared one): removes its folder "
        "(BOOK.md, chapters, source file) and updates INDEX.md. Use it when the user asks to remove a book or a "
        "book is not useful for marketing. File tools cannot delete folders — use this tool, not terminal rm."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "book": {"type": "string", "description": "Book title, short name or author (as in INDEX.md)"},
            "library": {"type": "string", "enum": ["own", "shared"], "description": "Default 'own'"},
            "all_matches": {"type": "boolean",
                            "description": "Delete every book that matches (default false: asks to be precise)"},
        },
        "required": ["book"],
    },
}


LESSON_SAVE = {
    "name": "lesson_save",
    "description": (
        "Keep what was learned from a video lesson in the knowledge library, next to the books "
        "(lessons/<lesson>/LESSON.md, listed in INDEX.md under 'Video darsliklar'). Use it when the user asked to "
        "study / learn from a tutorial, course, masterclass or lesson video (after video_watch / video_study), and "
        "when the user says they want to make videos in a video's format ('shu formatda yasamoqchiman') — then also "
        "fill format_template and format_name, so tomorrow 'make it in that format' finds it. Do not save every "
        "video you watch. Saving the same source again makes a new version (old one kept in history/)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "Lesson name, e.g. 'CapCut'da avtomatik subtitr'"},
            "short_name": {"type": "string", "description": "Short name for INDEX.md"},
            "source": {"type": "string", "description": "Video URL or file path"},
            "author": {"type": "string", "description": "Author / channel"},
            "duration": {"type": "string"},
            "topics": {"type": "array", "items": {"type": "string", "enum": ["hooks", "storytelling", "copywriting", "offers", "sales",
                                                                         "psychology", "content-strategy", "video-production",
                                                                         "branding", "testing", "other"]}},
            "summary": {"type": "string", "description": "What the lesson teaches, 3-6 sentences"},
            "rules": {"type": "string", "description": "Key rules / principles (Markdown list)"},
            "steps": {"type": "string", "description": "Step-by-step how-to with timestamps (Markdown), e.g. '1. 3:14 — ...'"},
            "examples": {"type": "string", "description": "Examples shown in the video"},
            "format_name": {"type": "string", "description": "Name of the reusable format, e.g. 'Ofisdan walkthrough Reels'"},
            "format_template": {"type": "string", "description": "The format as a template (Markdown): structure with "
                                "timings, hook type, editing rhythm, shot types, music, on-screen text, CTA, what to film"},
            "notes": {"type": "string", "description": "How it applies to our brand / client"},
            "techniques": {
                "type": "array",
                "description": "The lesson's techniques ONE BY ONE, by part, so later scripts can reuse a single part "
                               "(a hook from this video, editing from another). Always fill it: 3-10 items. Write each "
                               "as a GENERAL, reusable method ('show the face and the place in the first second') — no "
                               "client or company names, no numbers, no details of this one case (those go to `examples`), "
                               "otherwise the case leaks into every later script.",
                "items": {"type": "object", "properties": {
                    "part": {"type": "string", "enum": ["hook", "structure", "storytelling", "editing", "shots",
                                                        "on_screen_text", "music", "sound", "voice", "color", "cta",
                                                        "caption", "production", "other"]},
                    "name": {"type": "string", "description": "Short name, e.g. 'Savol + yuz yaqin planda'"},
                    "how": {"type": "string", "description": "How it is done, concretely"},
                    "when": {"type": "string", "description": "When it fits (goal, audience, type of video)"},
                    "example": {"type": "string", "description": "Where in the video, e.g. '0:01 — ...'"}}}},
            "library": {"type": "string", "enum": ["own", "shared"], "description": "Default 'own'"},
        },
        "required": ["title"],
    },
}

LESSON_FIND = {
    "name": "lesson_find",
    "description": (
        "Find what the knowledge library knows about specific parts of a video or post — hook, structure, editing, "
        "shots, on-screen text, music, sound, voice, colour, CTA, caption, production: learned techniques from every "
        "saved video lesson (with the lesson and source), and the book chapters on those topics (file paths to "
        "read). It is THE way to reach the library: call it before writing hooks, scripts, captions, posts or CTAs and "
        "when giving ideas — take the fitting part from one lesson, another from another, and the rule from a book "
        "chapter. With `book` it serves 'only from this book' requests. Cheaper than reading INDEX/BOOK files."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "parts": {"type": "array", "items": {"type": "string", "enum": ["hook", "structure", "storytelling",
                      "editing", "shots", "on_screen_text", "music", "sound", "voice", "color", "cta", "caption",
                      "production", "other"]}, "description": "Which parts (empty = all)"},
            "query": {"type": "string", "description": "Optional words that rank matching techniques first (nothing is filtered out)"},
            "book": {"type": "string", "description": "When the user wants ONE book only ('faqat shu kitob bo'yicha'): its "
                                                     "title or author. Returns only that book's chapters plus the client's "
                                                     "account audit to compare with"},
            "client": {"type": "string", "description": "Whose account audit to compare with (default: the installation's default client)"},
            "limit": {"type": "integer", "description": "Default 20"},
        },
    },
}
