"""Schemas the LLM sees for the Instagram and YouTube tools."""

_USERNAME = {
    "type": "string",
    "description": "Instagram username (without @) or profile URL",
}
_LIMIT = {"type": "integer", "description": "How many items to fetch (1-50, default 12). Each item costs Apify credits."}
_NEWER_THAN = {
    "type": "string",
    "description": "Only items newer than this: a date 'YYYY-MM-DD' or a relative period like '30 days', '2 months'",
}
_SKIP_PINNED = {"type": "boolean", "description": "Skip pinned items (default false)"}

YOUTUBE_CHANNEL = {
    "name": "youtube_channel",
    "description": (
        "List a YouTube channel's videos and/or Shorts with views, likes, comments, duration, date and "
        "description (via Apify), plus the channel's subscriber count. Sort by newest or most popular "
        "to find what works for a competitor, then pass the best URLs to video_watch."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "fresh": {"type": "boolean", "description": "Skip the 6-hour cache and pay for new data (only when the user wants the latest numbers)"},
            "channel": {"type": "string", "description": "Channel handle (e.g. '@mkbhd') or channel URL"},
            "kind": {"type": "string", "enum": ["videos", "shorts", "both"],
                     "description": "Regular videos, Shorts, or both (default videos)"},
            "sort": {"type": "string", "enum": ["newest", "popular", "oldest"],
                     "description": "Order of the channel listing (default newest)"},
            "limit": _LIMIT,
            "newer_than": {"type": "string",
                           "description": "Only videos uploaded on/after a date 'YYYY-MM-DD' or within e.g. '30 days' (extra Apify cost)"},
        },
        "required": ["channel"],
    },
}

YOUTUBE_SEARCH = {
    "name": "youtube_search",
    "description": (
        "Search YouTube (via Apify) and return videos or Shorts with views, likes, channel, date and "
        "description. Use it for trend and topic research, e.g. what AI-for-business videos get views."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "fresh": {"type": "boolean", "description": "Skip the 6-hour cache and pay for new data (only when the user wants the latest numbers)"},
            "query": {"type": "string", "description": "Search query, in any language"},
            "shorts": {"type": "boolean", "description": "Return Shorts instead of regular videos"},
            "sort": {"type": "string", "enum": ["relevance", "views", "date", "rating"],
                     "description": "Result order (default relevance)"},
            "date_filter": {"type": "string", "enum": ["hour", "today", "week", "month", "year"],
                            "description": "Only videos uploaded within this period"},
            "limit": {"type": "integer", "description": "How many results (1-50, default 10). Each result costs Apify credits."},
        },
        "required": ["query"],
    },
}

INSTAGRAM_PROFILE = {
    "name": "instagram_profile",
    "description": (
        "Get public Instagram profile data for one or more accounts (via Apify, no login): bio, "
        "followers, following, post count, category, external link and a short list of latest posts. "
        "Use it to size up a competitor or a collab partner before deeper analysis."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "fresh": {"type": "boolean", "description": "Skip the 6-hour cache and pay for new data (only when the user wants the latest numbers)"},
            "usernames": {"type": "array", "items": {"type": "string"},
                          "description": "Instagram usernames (without @), up to 10"},
            "include_about": {"type": "boolean",
                              "description": "Also fetch the 'About this account' section (extra Apify cost)"},
        },
        "required": ["usernames"],
    },
}

INSTAGRAM_POSTS = {
    "name": "instagram_posts",
    "description": (
        "List an Instagram account's recent posts of every type — photos, carousels, videos, Reels — "
        "with caption, likes, comments, plays, hashtags, date (via Apify). Use for content audits: "
        "what topics and formats the account posts and which ones get engagement."
    ),
    "parameters": {
        "type": "object",
        "properties": {"username": _USERNAME, "limit": _LIMIT,
            "fresh": {"type": "boolean", "description": "Skip the 6-hour cache and pay for new data (only when the user wants the latest numbers)"},
                       "newer_than": _NEWER_THAN, "skip_pinned": _SKIP_PINNED,
            "comments": {"type": "integer", "description": "Also return up to this many latest comment texts per post "
                         "(0-15, default 0; no extra cost). Use for audience research: customers' own words, questions, "
                         "doubts and objections."}},
        "required": ["username"],
    },
}

INSTAGRAM_REELS = {
    "name": "instagram_reels",
    "description": (
        "List an Instagram account's recent Reels with plays, likes, comments, duration, music, "
        "coauthors (collabs) and caption (via Apify). Use it to find a competitor's best-performing "
        "Reels, then pass the top URLs to video_watch to study the hook and structure."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "fresh": {"type": "boolean", "description": "Skip the 6-hour cache and pay for new data (only when the user wants the latest numbers)"},
            "username": _USERNAME, "limit": _LIMIT, "newer_than": _NEWER_THAN, "skip_pinned": _SKIP_PINNED,
            "include_shares": {"type": "boolean", "description": "Include share counts (extra Apify cost)"},
        },
        "required": ["username"],
    },
}

INSTAGRAM_INSIGHTS = {
    "name": "instagram_insights",
    "description": (
        "The team's own Instagram account (the one connected in data/.env) through the official Instagram API — "
        "FREE and complete, what Instagram's own Insights screen shows: followers, account totals per period (reach, "
        "views, engaged accounts, likes, comments, shares, saves, story replies, profile visits, link taps) split by "
        "followers / non-followers and Reels / posts / stories / ads (with the share that was bought: paid_reach_pct, "
        "paid_views_pct, organic_reach); every post's reach, views, saves, shares, "
        "engagement and save+share rate, Reels average watch time and skip rate; live stories; comments; from 100 "
        "followers also the audience (country, city, age, gender), online hours and follows/unfollows. Rates, "
        "medians, best and weakest posts come computed. Use it for any audit, report or plan of the own account — "
        "never the Apify instagram_* tools for it. Other accounts (competitors) are not available here."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "days": {"type": "integer", "description": "Account totals for the last N days (1-90, default 30), "
                     "returned in windows of up to 30 days, newest first — 90 shows the trend over 3 months"},
            "posts": {"type": "integer", "description": "How many latest posts with full stats (0-50, default 12)"},
            "comments": {"type": "integer", "description": "Also the latest N comments per post (0-30, default 0): "
                         "customers' own words, questions, objections"},
            "post": {"type": "string", "description": "One own post in full instead (link, shortcode or id): all "
                     "its stats, the whole caption and up to 20 comments"},
        },
    },
}

INSTAGRAM_DISCOVERY = {
    "name": "instagram_discovery",
    "description": (
        "Other Instagram accounts — competitors, partners — through the official API (Business Discovery), FREE: "
        "followers, following, post count, bio, website and the latest posts with caption, date, likes, comments "
        "and Reels views; medians, engagement (likes + comments per follower), median views per follower, posts per "
        "week and the best posts come computed; the team's own account comes alongside by the same public numbers "
        "(`own_account`) for the comparison. Use it FIRST for any competitor or other account. It sees business and creator accounts "
        "only, and only public numbers: no reach, saves, shares, comment texts or stories — for comment texts or "
        "a personal account use instagram_posts / instagram_profile (Apify, paid), for a video's hook use "
        "video_watch. Never for the team's own account (instagram_insights)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "usernames": {"type": "array", "items": {"type": "string"},
                          "description": "Instagram usernames (without @) or profile links, up to 10 at a time. "
                                         "Leave it out to read the competitors the owner listed on the client's "
                                         "panel (`competitor_list`; the rest in `not_read_yet`)"},
            "posts": {"type": "integer", "description": "Latest posts per account (0-50, default 12)"},
        },
        "required": [],
    },
}

META_ADS = {
    "name": "meta_ads",
    "description": (
        "Competitors' ads from the Meta Ad Library (Facebook, Instagram, Messenger, WhatsApp): ad text, CTA and where "
        "it leads, start date and days running, placements, variants, video / image links — sorted by winner_score, "
        "the signals of an ad that pays off (running 30+ days, relaunched or scaled, many placements, chat CTA). "
        "PAID: about $0.006 per ad (default 10 ads ≈ $0.06), cached 6 h. Call it only after checking the client's "
        "competitor note and asking the client for the competitors' names and Facebook/Instagram pages; prefer "
        "`page` (exact) over `query`. Meta does not show targeting, budget, reach or results for commercial ads "
        "outside the EU."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "page": {"type": "string", "description": "A Facebook page URL, a page name from facebook.com/<name>, an "
                     "Ad Library page id (from an earlier result or the competitor note) or an Ad Library URL. The "
                     "precise mode — use it whenever the page is known."},
            "query": {"type": "string", "description": "A competitor's name or a category keyword (in the customers' "
                      "language, e.g. 'noutbuk nasiya'). Several advertisers may match — the result lists them."},
            "exact": {"type": "boolean", "description": "Exact phrase match for query (default false)"},
            "country": {"type": "string", "description": "Country code where the ads run: UZ, KG, KZ, RU... or ALL "
                        "(default ALL)"},
            "media": {"type": "string", "enum": ["all", "video", "image"], "description": "Default all"},
            "status": {"type": "string", "enum": ["active", "all", "inactive"],
                       "description": "Default active (running now); 'all' also returns ads that stopped"},
            "limit": {"type": "integer", "description": "How many ads (1-30, default 10). Each ad costs ~$0.006."},
            "fresh": {"type": "boolean", "description": "Skip the 6-hour cache and pay for new data"},
        },
    },
}
