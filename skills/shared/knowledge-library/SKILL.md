---
name: knowledge-library
description: "Knowledge library: books (book_ingest) and learned video lessons/formats (lesson_save); using them part by part (lesson_find)."
version: 5.3.0
author: Marketolog
metadata:
  hermes:
    tags: [Knowledge, Books, Lessons, Formats, Techniques, PDF, DOCX, Hooks, Storytelling, Library]
    related_skills: [video-script, content-plan]
---

# Knowledge library

Every agent has **its own library** (inside its profile); what several agents need lives in the **shared** library. Books and lessons are kept separately and never mixed.

| Library | Path |
|---|---|
| Your own | `/opt/marketolog/knowledge/<profile>/` — content-maker: `/opt/marketolog/knowledge/content-maker/`, copywriter: `/opt/marketolog/knowledge/copywriter/`, designer: `/opt/marketolog/knowledge/designer/`, Marketolog: `/opt/marketolog/knowledge/marketolog/` |
| Shared | `/opt/marketolog/knowledge/shared/` |

Don't read other agents' libraries.

```
<library>/
    INDEX.md                        ← what is there: topic → book/lesson, formats, techniques by part
    books/<author>/<book>/
        BOOK.md                     ← summary, principles, topic → chapters, one line per chapter
        references/chNN_<chapter>.md ← one chapter: ideas, frameworks, examples, quotes (with page)
        source.pdf / .docx / .txt
    lessons/<lesson>/
        LESSON.md                   ← summary, rules, timestamped steps, techniques by part, format template
        meta.json, history/vN.md
    inbox/                          ← files dropped in by hand, not read yet
```

A book is kept in its own language — an English book has English notes — under English headings ("Key ideas", "Use in content"); INDEX.md and the lesson files use Uzbek headings ("Formatlar"). Read them as they are and answer in the client's language. Don't edit the files by hand: only the tools write them (`book_ingest`, `lesson_save`, `book_delete`), and your file tools can't write there.

## Getting knowledge — one route: `lesson_find`

Before writing a hook, script, post, caption, CTA or idea, call **`lesson_find(parts)`** (for example `parts: ["hook"]`, `["cta", "caption"]`, `["editing", "music"]`). In one call it returns:
- `techniques` — learned video techniques for those parts, each with its lesson and source;
- `book_chapters` — file paths of book chapters on that topic.

Then read only the 1-3 chapters you need (not the whole book). Pick what fits: the hook may come from one video, the editing from another, a rule from a book — name each one's source briefly. If nothing fits — don't force it, write as usual.

`INDEX.md` — only for "what is in the library?" or an overview.

### "Only by this book"

`lesson_find(book: "<book title or author>", parts: [...])` — returns only that book's chapters and the client's account audit (`compare_with`). Take every rule from that book, don't mix in other sources. End the answer with one **Solishtirish** line: how the book's advice compares with the client's own results — which one is expected to work better for this client and why (if there is no audit — say the comparison rests on the book alone). If the difference is big — give a second variant.

### Several sources

- The source of each rule — the chapter's tag: `[Scientific Advertising, ch. 5, p. 27]`, `[Ofisdan walkthrough darsligi, 0:03]` (in an Uzbek answer the book tag reads `[Scientific Advertising, 5-bob, 27-bet]`).
- The same idea in two sources — one rule, both sources.
- If they contradict — show both and say, with evidence, which suits the client's audience better.
- Apply the rule, don't copy: don't repeat a book's or a video's example word for word.
- The "Use in content" items in chapters are our suggestions, not the author's.
- Don't attribute to a book or a video anything that is not in the library.

## Adding a book (`book_ingest`)

Don't save every book. Add to the library only:
- what the client asked for ("kutubxonaga qo'sh", "saqlab qo'y", "bundan doim foydalan");
- or an important book — on marketing, content, sales or brand, that will be needed later: don't save it silently, offer it in one sentence ("Kutubxonaga saqlab qo'yaymi? Keyingi ishlarda ham tayanaman"), and save if they agree. In Kanban the task body decides: "Save to the library: own" / "Save to the library: shared" → save it there; "Don't save" or nothing said → don't save, just read it with `document_read` and use it (you may offer saving in one line of the summary). In cron — never save.
Everything else (a one-off task, a brief, an article) — read with `document_read` and use it for that task.

Saving: `book_ingest(path, focus)` — `path` is the attached file's path or a name in `inbox/`; `focus` — what the client cares about. If several agents need it — `library: "shared"`. The same file is not read twice (`already_in_library`). It takes a few minutes depending on the book's size (a 116-page book took ~4 minutes). Then a short report (title, author, number of chapters, topics) and do the original task.

Errors: EPUB/DOC — ask for PDF or DOCX; Gemini 429 — try again later; "could not detect the structure" — the file is empty or damaged; `images_skipped` — if they matter, ask for the PDF version.

`p.` (page) — the PDF file's own page number (it may differ from the printed one); DOCX/TXT/MD have no pages, the source is the chapter only.

## Video lesson and format (`lesson_save`)

**When to save:**
- the client asks to study ("o'rganib chiq") a lesson, a course, a masterclass or a teaching video — right after studying it;
- the client says "shu formatda yasamoqchiman" (I want to make videos in this format), "shu uslubni saqlab qo'y" (save this style) — with the format template.
An ordinary Reels analysis or a competitor check is not saved.

**What goes in:** `summary`, `rules`, `steps` (with time), `examples`, `notes` (how it applies to the client), `topics` and **always `techniques`** — techniques part by part (hook, structure, editing, shot types, on-screen text, music, sound, speaking style, colour, CTA, caption, production). Each technique must be **general and reusable** ("birinchi soniyada yuz va joyni ko'rsat") — the client's or company's name, numbers and details of that one case don't go into a technique (they go into `examples`). Otherwise that case leaks into every later script. For a format — `format_name` and `format_template` (structure with time, hook type, editing rhythm, shots, music, on-screen text, CTA, what is filmed).

Saving the same source again makes a new version; parts not given stay unchanged.

**Using it — gradually, part by part:** don't repeat yesterday's video whole today. When a request touches one part — take that part's technique from `lesson_find`. The whole format only when the client explicitly asks ("o'sha formatda qil") — `INDEX.md` → "Formatlar" → `LESSON.md`, then the `video-script` skill.

Deleting: `book_delete` (by book or lesson name).
