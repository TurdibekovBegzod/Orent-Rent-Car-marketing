"""What the LLM sees of the publishing tools (the team's own Instagram, Marketolog only)."""

INSTAGRAM_POST_PREPARE = {
    "name": "instagram_post_prepare",
    "description": (
        "Prepare a post for the client's OWN Instagram account — nothing is posted: checks the files, the caption "
        "and the time, and returns a post_id with the exact preview. kind reel (one mp4/mov video, optional cover "
        "picture), photo (one picture), carousel (2-10 pictures or videos, in order), story (one picture or video, "
        "no caption). Files are the team's own under /opt/data — the paths from the workers' results (MEDIA lines, "
        "artifacts) or files the user sent. The caption is used exactly as given: take the copywriter's final text, "
        "never write it yourself. Then show the user every file and the caption, and wait for their word."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": ["reel", "photo", "carousel", "story"]},
            "files": {"type": "array", "items": {"type": "string"},
                      "description": "File paths in posting order (a MEDIA:<path> line's path is fine)"},
            "caption": {"type": "string", "description": "The final caption with hashtags, exactly as it will appear "
                                                         "(up to 2200 characters, 30 hashtags)"},
            "cover": {"type": "string", "description": "Reels only: a cover picture path (optional)"},
            "share_to_feed": {"type": "boolean", "description": "Reels only: also show it in the profile grid "
                                                                "(default true)"},
            "publish_at": {"type": "string", "description": "'YYYY-MM-DD HH:MM' in the client's time zone to post "
                                                            "later (up to 30 days); empty — right after approval"},
        },
        "required": ["kind", "files"],
    },
}

INSTAGRAM_PUBLISH = {
    "name": "instagram_publish",
    "description": (
        "Post a prepared draft to the client's Instagram — everyone will see it. action publish: call it only in "
        "the user's chat, after the user has seen the preview (files and caption) and said to post it; Telegram "
        "then shows the user the post's summary with confirm / deny buttons, and nothing is posted without their "
        "tap. With a publish_at time the approved post waits and goes out at that time by itself. action discard: "
        "drops a draft or a scheduled post. action list: the latest posts and their status (published links, "
        "scheduled times, errors). Never call publish from a cron job, Kanban or on your own initiative."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "post_id": {"type": "string", "description": "The post_id from instagram_post_prepare"},
            "action": {"type": "string", "enum": ["publish", "discard", "list"], "description": "Default publish"},
        },
    },
}
