"""Schemas the LLM sees for the content plan database."""

from .store import FORMATS, ITEM_STATUSES, NOTE_KINDS, PLAN_STATUSES, SCRIPT_STATUSES

_ITEM = {
    "type": "object",
    "properties": {
        "item_id": {"type": "integer", "description": "Existing item to change or delete; omit to add a new one"},
        "delete": {"type": "boolean", "description": "With item_id: remove this item from the plan"},
        "date": {"type": "string", "description": "Publish date YYYY-MM-DD"},
        "time": {"type": "string", "description": "Publish time HH:MM (Tashkent), if the client gives one"},
        "format": {"type": "string", "enum": FORMATS},
        "style": {"type": "string", "description": "Saved format (shablon) this post follows — its format_name in the "
                                                   "knowledge library, e.g. 'Ofisdan walkthrough'"},
        "pillar": {"type": "string", "description": "Content pillar, e.g. 'keys', 'ta'lim', 'sahna ortida', 'taklif'"},
        "topic": {"type": "string"},
        "idea": {"type": "string", "description": "The angle in 1-3 sentences: what is shown and why it works"},
        "hook": {"type": "string", "description": "First line / first 3 seconds / poster headline"},
        "goal": {"type": "string", "description": "What the post must achieve: reach, trust, leads, sales ..."},
        "service": {"type": "string", "description": "Which service it sells"},
        "cta": {"type": "string"},
        "status": {"type": "string", "enum": ITEM_STATUSES},
        "notes": {"type": "string", "description": "Production notes: who is filmed, design brief, references"},
        "url": {"type": "string", "description": "Link of the published post"},
        "result": {"type": "string", "description": "How it performed, e.g. '12 400 plays, 310 likes, 41 izoh (3 kun)'"},
    },
}

CONTENT_PLAN_SAVE = {
    "name": "content_plan_save",
    "description": (
        "Save a content plan to the team's database, or update one. Without plan_id it creates a plan with its "
        "items (posts). With plan_id it changes only what you pass, and the previous version stays in the history: "
        "change items by item_id, remove them (delete=true), add new ones; replace_range swaps every post in a date "
        "range for the items you pass (\"redo week 2\"); shift moves posts in a range by N days; replace_items "
        "swaps all posts; restore_version brings an earlier version back. The result's summary counts posts by "
        "format and week — check it against the request (e.g. 15 videos a month) before answering. When a post's "
        "topic/hook/format changes, its script is marked needs_update — rewrite it. Always save a plan you made or "
        "changed. Status 'approved' when the user approves it, 'archived' to retire it."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "plan_id": {"type": "integer", "description": "Existing plan to update; omit to create"},
            "title": {"type": "string", "description": "e.g. 'Noyabr 2026 — Instagram'"},
            "client": {"type": "string", "description": "Whose plan (default: the installation's default client)"},
            "period_start": {"type": "string", "description": "YYYY-MM-DD"},
            "period_end": {"type": "string", "description": "YYYY-MM-DD"},
            "goal": {"type": "string"},
            "audience": {"type": "string"},
            "request": {"type": "string", "description": "What the user asked for, in their words"},
            "notes": {"type": "string", "description": "Strategy notes: pillar mix, frequency, sources used"},
            "assumptions": {"type": "string", "description": "REQUIRED for a new plan: what you decided yourself "
                            "because neither the client nor the client profile said it — which services lead, who is "
                            "filmed (a person is named only as the profile names them; a name guessed from a username "
                            "goes here), posting days and hours, any offer. Short, in the client's language; it is "
                            "shown to the client as the \"Taxminlar:\" line. \"yo'q\" when nothing was assumed."},
            "status": {"type": "string", "enum": PLAN_STATUSES},
            "items": {"type": "array", "items": _ITEM},
            "replace_range": {"type": "object", "description": "Delete the posts dated in this range (optionally only "
                              "some formats), then add `items`: {\"date_from\": \"2026-11-09\", \"date_to\": \"2026-11-15\", "
                              "\"formats\": [\"reels\"]}",
                              "properties": {"date_from": {"type": "string"}, "date_to": {"type": "string"},
                                             "formats": {"type": "array", "items": {"type": "string", "enum": FORMATS}}}},
            "shift": {"type": "object", "description": "Move the posts dated in a range by `days` (negative = earlier)",
                      "properties": {"date_from": {"type": "string"}, "date_to": {"type": "string"},
                                     "days": {"type": "integer"},
                                     "formats": {"type": "array", "items": {"type": "string", "enum": FORMATS}}}},
            "replace_items": {"type": "boolean", "description": "Delete all posts first, then add `items` (full rebuild)"},
            "restore_version": {"type": "integer", "description": "Bring back this earlier version (see content_find history)"},
            "change_note": {"type": "string", "description": "When updating: what changed and why (e.g. user feedback)"},
        },
    },
}

CONTENT_SCRIPT_SAVE = {
    "name": "content_script_save",
    "description": (
        "Save a finished script to the database, or a new version of one: a Reels/Shorts scenario, carousel slide "
        "texts, a poster/design brief, story or post text. Link it to a plan item with item_id (the item's "
        "status then follows the script's). With script_id it saves a new version and keeps the old one in the "
        "history — use it for the client's edits; put their comments in feedback and the reason in change_note."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "script_id": {"type": "integer", "description": "Existing script to update; omit to create"},
            "restore_version": {"type": "integer", "description": "With script_id: bring back this earlier version"},
            "item_id": {"type": "integer", "description": "Plan item this script is for"},
            "plan_id": {"type": "integer", "description": "Plan, when there is no item"},
            "format": {"type": "string", "enum": FORMATS},
            "style": {"type": "string", "description": "Saved format (shablon) the script follows — format_name from "
                                                       "the knowledge library; copied to the plan item"},
            "title": {"type": "string"},
            "body": {"type": "string", "description": "The full script in Markdown, in the format the content-plan "
                                                      "skill gives for this content type"},
            "status": {"type": "string", "enum": SCRIPT_STATUSES},
            "feedback": {"type": "string", "description": "The client's / Marketolog's comments on this version"},
            "change_note": {"type": "string", "description": "When updating: what changed and why"},
        },
    },
}

CONTENT_FIND = {
    "name": "content_find",
    "description": (
        "Look up the team's saved content plans, plan items, scripts and notes (account audits, competitor and "
        "trend research, the client's answers). Call it BEFORE making a plan, a script or an audit: if one exists "
        "for that period, topic, post or account, return or update it instead of making it again. With "
        "plan_id it returns the whole plan with its items (and which have scripts); with script_id the full "
        "script; history=true adds earlier versions. Otherwise it searches: query (words in titles, topics, "
        "hooks, script texts), kind, format, status, client, date range."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "kind": {"type": "string", "enum": ["any", "plan", "item", "script", "note"]},
            "note_id": {"type": "integer"},
            "note_kind": {"type": "string", "enum": NOTE_KINDS},
            "account": {"type": "string", "description": "Instagram/YouTube account the note is about"},
            "plan_id": {"type": "integer"},
            "script_id": {"type": "integer"},
            "format": {"type": "string", "enum": FORMATS},
            "style": {"type": "string", "description": "Posts / scripts made in this saved format (part of its name)"},
            "status": {"type": "string"},
            "client": {"type": "string"},
            "date_from": {"type": "string", "description": "YYYY-MM-DD"},
            "date_to": {"type": "string", "description": "YYYY-MM-DD"},
            "history": {"type": "boolean"},
            "version": {"type": "integer", "description": "With plan_id or script_id: show that earlier version in full"},
            "include_archived": {"type": "boolean"},
            "limit": {"type": "integer", "description": "Default 20"},
        },
    },
}


CONTENT_NOTE_SAVE = {
    "name": "content_note_save",
    "description": (
        "Save what was learned so it is not researched or asked again: an account audit (what the client's account "
        "posts, which videos worked and why, running series, gaps), competitor or trend research, or a client "
        "brief (the client's answers: goals, tone, banned topics, who can be filmed, whether to review Instagram), "
        "a brand kit (colours, fonts, logo files, photo style, the prompt modifier), a design log (the prompts, "
        "models and settings that worked) or an ads log (what was launched, tested, paused or scaled and why, with "
        "the numbers). With note_id it saves a new version (old one kept). A note is the team's memory: it grows. "
        "To add or refresh ONE part of an existing note (a weekly report inside the audit, a new dated research "
        "section) send only that part with `section` — the rest of the note stays as it is; sending a whole body "
        "much shorter than the saved one is refused. Read these with content_find before planning."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "note_id": {"type": "integer", "description": "Existing note to update; omit to create"},
            "kind": {"type": "string", "enum": NOTE_KINDS},
            "client": {"type": "string", "description": "Default: the installation's default client"},
            "account": {"type": "string", "description": "Account handle, e.g. brand_uz"},
            "title": {"type": "string"},
            "body": {"type": "string", "description": "Markdown: findings with numbers and links. With `section`: "
                     "only that section's text."},
            "section": {"type": "string", "description": "With note_id: the heading of the one section this call "
                        "replaces or adds (matched by its first words, e.g. \"Oxirgi hisobot\" matches "
                        "\"## Oxirgi hisobot (15.12 – 22.12)\"); every other section is kept."},
            "replace": {"type": "boolean", "description": "With note_id and no section: true to rewrite the whole "
                        "note with a shorter body on purpose"},
            "change_note": {"type": "string"},
        },
    },
}
