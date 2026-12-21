"""Schemas the LLM sees for video_watch and video_study."""

VIDEO_WATCH = {
    "name": "video_watch",
    "description": (
        "Watch a video or post from a link — the first tool for any link: Instagram (Reels, video posts, photo "
        "posts, carousels), YouTube (videos, Shorts, playlists), TikTok, other sites, plain .mp4 links, or a local "
        "file. The video is downloaded to this server (directly; paid Apify only as a fallback) and YOU watch it: "
        "it returns metadata (title, author, caption, views, likes), the speech transcript ([H:MM:SS] marks on long "
        "videos) and contact-sheet images — grids of frames across the video, the first ones dense on the opening "
        "seconds (the hook). Then call vision_analyze on each contact sheet. Works for videos up to 2 hours: long "
        "ones get about one frame a minute; to look closely at a part (steps on screen, settings, text) call again "
        "with start/end for dense, larger frames — the download is cached. Carousels and photo posts return every "
        "slide in order (image paths; video slides with their own frames and transcript). A playlist link returns "
        "the list of its videos — then watch them one by one. If the download fails (YouTube often blocks this "
        "server), the error says to use video_study, which lets Gemini watch the YouTube link instead. "
        "ANALYSIS: for videos (or start/end parts) up to 5 minutes it also returns a deep breakdown by default — "
        "every cut with a frame of each shot, shot lengths and pacing, a timeline, tempo and how many cuts land "
        "on the beat, loudness hits (drops), silences, colours per shot with a palette image, and the sound measured "
        "on this server, free: second by second speech / music / silence, loudness and voice pitch; the voice's "
        "register, intonation, pace and stressed moments; where the music is and how its energy moves; sound "
        "effects; the first 3 seconds and where the sound changes. Longer videos get a light "
        "map (where the picture changes, gets loud or goes quiet) to find the parts worth a deep look. Choose the "
        "timeline step from the request: bucket_seconds=1 for second-by-second editing questions, 60 for a "
        "minute-by-minute overview. Use analysis='basic' when only the content matters (reading a carousel, "
        "summarising what is said)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "Page URL (e.g. https://www.instagram.com/reel/..., https://youtu.be/..., a YouTube "
                               "playlist, a direct .mp4 link) or an absolute path to a local video file",
            },
            "max_frames": {
                "type": "integer",
                "description": "How many frames to sample (4-120). Default: 12 for clips, about one a minute for "
                               "long videos, 12 for a start/end part. Use 20-24 for fast-cut Reels.",
            },
            "fps": {"type": "number",
                    "description": "Frame by frame: frames per second over the video or the start/end part (1 = one "
                                   "every second, up to 5 = one every 0.2 s), at most 120 frames — for a whole Reels "
                                   "use 1, for the hook use 5 with start 0, end 3. Overrides max_frames."},
            "start": {"type": "string",
                      "description": "Look closely from this time ('H:MM:SS', 'MM:SS' or seconds). With end."},
            "end": {"type": "string", "description": "End of the close-up part. Without start: from 0."},
            "analysis": {"type": "string", "enum": ["auto", "basic", "map", "deep"],
                         "description": "auto (default): deep up to 5 min, map for longer; basic: frames + "
                                        "transcript only; map: light timeline; deep: full breakdown (part <= 5 min)"},
            "bucket_seconds": {"type": "integer",
                               "description": "Timeline step in seconds (1-600). Default: 1 for clips up to 90 s, "
                                              "5 up to 5 min, 30 up to 20 min, 60 for longer."},
            "transcribe": {
                "type": "boolean",
                "description": "Transcribe the speech (default true). Keep it on for every video you analyse or "
                               "compare — the hook is often only spoken; false only when the user wants the "
                               "pictures alone.",
            },
        },
        "required": ["url"],
    },
}


VIDEO_STUDY = {
    "name": "video_study",
    "description": (
        "Fallback for when video_watch cannot download a video — mainly YouTube, which blocks this server's IP: "
        "Gemini watches the YouTube link itself (sees the picture and hears the speech) and reports back. Use it "
        "only after video_watch failed for that link, or when the user explicitly asks for Gemini. Videos up to "
        "4 hours. mode='map' (default) returns a timestamped outline of the whole video: topic, mode (talking_head / "
        "screen_demo / slides / b_roll), what is on screen, key points, and zoom_worthy for parts where something "
        "concrete is demonstrated. mode='zoom' with segments returns step-by-step notes for those parts: exact "
        "buttons, menus, settings, examples and the speaker's tips, with timestamps, read from the screen. "
        "Typical flow: map first, then zoom into 1-4 parts. YouTube must be public. A playlist link returns the "
        "list of its videos."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "url": {"type": "string",
                    "description": "Video page URL (YouTube, Instagram, ...) or an absolute path to a local video file"},
            "mode": {"type": "string", "enum": ["map", "zoom"],
                     "description": "map = outline of the whole video (default); zoom = close-up of segments"},
            "segments": {
                "type": "array",
                "description": "For mode='zoom': parts to watch closely, up to 6, 30 minutes in total. "
                               "Times as 'H:MM:SS', 'MM:SS' or seconds, e.g. {\"start\": \"1:14:00\", \"end\": \"1:17:30\"}. "
                               "60 seconds are added on both sides automatically, since map times can be a minute off.",
                "items": {"type": "object",
                          "properties": {"start": {"type": "string"}, "end": {"type": "string"}},
                          "required": ["start", "end"]},
            },
            "question": {"type": "string",
                         "description": "Optional focus, e.g. 'how they add auto captions' — steers both map and zoom"},
        },
        "required": ["url"],
    },
}
