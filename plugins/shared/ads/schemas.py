"""What the LLM sees of the ads tools (the team's own Meta ad account)."""

SALES_FUNNEL = {
    "name": "sales_funnel",
    "description": (
        "What the client's ads brought in MONEY, from the client's panel (free, read-only, numbers only): the #target "
        "funnel between two days — how many requests the ads wrote (by tag: '#target #instagram' wrote in Direct from "
        "an ad, '#target #lead' a lead form), how many stand at each stage (new, contacted, offer, booked, won, "
        "lost), how many rentals were sold and how many were called off — and the money: revenue, ROMI, net profit "
        "(revenue minus ad spend), the cost of one sale, the average rental, against the days before. ads_report "
        "gives what Meta knows (spend, reach, conversations, leads); this gives what happened after: sales. No split "
        "by campaign or ad, no customer's name or phone."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "days": {"type": "integer", "description": "The last N days up to today, 1-366 (default 30)"},
            "since": {"type": "string", "description": "Or an exact first day YYYY-MM-DD (with until)"},
            "until": {"type": "string", "description": "Last day YYYY-MM-DD (default today)"},
        },
        "required": [],
    },
}

IDLE_CARS = {
    "name": "idle_cars",
    "description": (
        "The client's cars that stand idle, from the client's panel (free, read-only): each model of the working "
        "fleet with how many of its cars are not out on a rental, for how many days since the last one ended (or "
        "never rented), how many of the model are rented now, its class, daily price and rentals in the last 30 "
        "days — the longest-standing first. Use it to say which car to advertise now. No plate, owner or customer."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "min_days": {"type": "integer", "description": "Idle this many days or more, 1-365 (default 7)"},
        },
        "required": [],
    },
}

ADS_REPORT = {
    "name": "ads_report",
    "description": (
        "The client's OWN Meta ad account (Facebook / Instagram ads) through the Marketing API — free: the account "
        "(currency, status, spend cap, balance), period totals and one row per campaign, ad set or ad with its "
        "settings (status, goal, budget, dates, audience, learning phase, the ad's text and post) and results "
        "computed in code — spend, reach, frequency, link CTR, CPM, CPC, the result of its optimization goal "
        "(Direct conversations, profile visits, post engagements, leads...) and its cost — against the previous "
        "period of the same length, plus factual flags (fatigue frequency bands, CTR down, CPM up, money spent with "
        "no results, learning phase, review problems). Optional breakdown by age and gender, placement, region or "
        "country. A row's status ENDED means its switch is still on in Meta but its days are over — it is not "
        "running and spends nothing: never call it active. Also lists the boosts prepared with ads_boost_prepare. Competitors' ads are not here (that is "
        "meta_ads, the analitik's tool)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "level": {"type": "string", "enum": ["campaign", "adset", "ad"],
                      "description": "Rows per campaign (default), ad set (audience, budget, learning) or ad "
                                     "(creative: text and post)"},
            "days": {"type": "integer", "description": "The last N full days, 1-90 (default 7); compared with the "
                                                       "N days before"},
            "since": {"type": "string", "description": "Or an exact start date YYYY-MM-DD (with until)"},
            "until": {"type": "string", "description": "End date YYYY-MM-DD (default today)"},
            "include_today": {"type": "boolean", "description": "Count today's partial day (default false)"},
            "compare": {"type": "boolean", "description": "Compare with the previous period (default true)"},
            "breakdown": {"type": "string", "enum": ["age_gender", "placement", "region", "country", "hour"],
                          "description": "`hour`: the 24 hours of the day (the ad account's time zone) with the "
                                         "people the ads brought in each — `hours` names the busiest hours, the "
                                         "span from the first to the last of them and the hours that spend with "
                                         "nobody coming: when to run an ad and until what hour (use days 30-90). "
                                         "The others split the period's totals by segment (top 15 by spend); each "
                                         "segment also gets its leads and Direct conversations with their cost, "
                                         "and `cheapest` names the segments where one cost least (the audience "
                                         "for the next ad: age_gender with days 90)"},
            "campaign_ids": {"type": "array", "items": {"type": "string"},
                             "description": "Only these campaigns (ids from an earlier result)"},
            "include_paused": {"type": "boolean", "description": "Also list paused objects with no spend in the "
                                                                 "period (default: only spending or running ones)"},
            "limit": {"type": "integer", "description": "Rows to return, 1-50 (default 20, by spend)"},
        },
    },
}

ADS_PAUSE = {
    "name": "ads_pause",
    "description": (
        "Pause one campaign, ad set or ad in the client's own ad account (stops its spending at once). Only when the "
        "task says the client asked to stop it — otherwise recommend the pause in your report. Pausing does not "
        "reset Meta's learning (editing does); resuming is done in Ads Manager."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "id": {"type": "string", "description": "The campaign, ad set or ad id from ads_report"},
            "reason": {"type": "string", "description": "Why, in one line (kept in the ads log)"},
        },
        "required": ["id"],
    },
}

ADS_BOOST_PREPARE = {
    "name": "ads_boost_prepare",
    "description": (
        "Plan a Meta ad (Instagram, optionally Facebook too) for the client's ad account and have Meta validate it, with "
        "a lifetime budget = daily_budget × days (a hard cap: the ad can never spend more). NO campaign is made and "
        "nothing is spent: it returns a boost_id and a preview; the campaign is made only by ads_activate, after "
        "the user says yes, says whether it is to be made switched on or paused, and taps the Telegram confirmation "
        "button. What the ad shows — exactly one of: post (the client's "
        "OWN Instagram post or Reels) or media (a video or picture file the client sent — the path from the chat or a "
        "MEDIA line; uploaded to the ad account, NOT posted to the profile; needs text). Goals: messages — people "
        "write to Instagram Direct, where the shop's seller bot answers and saves the lead (the best for sales); "
        "profile_visits — visits to the profile; engagement — likes, comments, saves, shares; link_clicks — clicks "
        "to link (e.g. a Telegram bot https://t.me/... or a site); reach — shown to as many people as "
        "possible in the place (e.g. around the business); impressions — the same people several times (a short sale, a reminder, a small radius); ad_recall — people likely to remember the ad (needs a bigger budget, Meta may refuse a small one); video_views_2s — the cheapest video views (2 s, a video only); video_views — cheap ThruPlay views of a video (a warm audience "
        "to show a Direct ad to later); lead_form — Meta's instant form with name + phone (+ form_question), the "
        "leads go to the shop's leads table; while the Meta token lacks the lead permissions or the Facebook page has "
        "not accepted Meta's Lead Ads terms it falls back to messages and says why (fallback, with the link to "
        "accept) — tell the user. Audience: without ages/gender Meta's Advantage+ audience "
        "finds people itself (recommended); with them it is an exact audience. Places: countries, cities (+ "
        "radius_km 17-80) or latitude/longitude of a point (the shop) with radius_km 1-80."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "replaces": {"type": "string", "description": "The boost_id of the plan this one changes (another budget, "
                                                          "days, place, audience...): the old plan is dropped by itself"},
            "post": {"type": "string", "description": "The client's own post's link (instagram.com/p/... or "
                                                      "/reel/...), shortcode or media id — or leave out and give media"},
            "media": {"type": "string", "description": "Absolute path of a video (mp4, mov) or picture (jpg, png) the "
                                                       "client sent or the team made — instead of post"},
            "text": {"type": "string", "description": "With media: the ad's text shown with it (primary text), in "
                                                      "the client's language"},
            "headline": {"type": "string", "description": "With media: a short headline (up to 40 characters), "
                                                          "optional"},
            "goal": {"type": "string", "enum": ["messages", "profile_visits", "engagement", "link_clicks", "reach",
                                                "impressions", "ad_recall", "video_views", "video_views_2s",
                                                "lead_form"]},
            "link": {"type": "string", "description": "link_clicks only: the full https:// address"},
            "form_question": {"type": "string", "description": "lead_form only: one optional open question after name "
                                                               "and phone, at most 80 characters, no list of choices "
                                                               "(the customer types the answer), e.g. "
                                                               "\"Sizga qaysi mahsulot kerak?\""},
            "daily_budget": {"type": "number", "description": "Per day, in the ad account's currency (ads_report → "
                                                              "account.currency, usually USD)"},
            "days": {"type": "integer", "description": "How many days it runs, 1-30"},
            "countries": {"type": "array", "items": {"type": "string"},
                          "description": "Country codes, default [\"UZ\"]; ignored when regions, cities or a point are given"},
            "retarget": {"type": "object", "description": "Retargeting — show the ad ONLY to people who already know "
                         "the client's Instagram (a warm audience; Meta's Advantage+ is switched off for it). who: engaged "
                         "(liked, commented, saved, wrote — default), all (any interaction), visited (opened the profile), "
                         "messaged (wrote in Direct), saved (saved a post); days: 30/60/90/180/365 (default 90). The "
                         "audience is made once and reused. Best with messages or lead_form, a city or region (not a "
                         "small radius).",
                         "properties": {"who": {"type": "string", "enum": ["engaged", "all", "visited", "messaged", "saved"]},
                                        "days": {"type": "integer", "enum": [30, 60, 90, 180, 365]}}},
            "audience_ids": {"type": "array", "items": {"type": "string"},
                             "description": "Existing custom or lookalike audiences of the ad account (ads_audiences "
                                            "lists them) — the ad goes only to them"},
            "regions": {"type": "array", "items": {"type": "string"},
                        "description": "Whole regions (viloyat) in English as Meta knows them (Tashkent Region, "
                                       "Samarqand Region, Fergana Region...), searched in the first country; may go "
                                       "with cities; ignored when a point is given"},
            "cities": {"type": "array", "items": {"type": "string"},
                       "description": "City names in English as Meta knows them (Tashkent, Samarkand, Bukhara...), "
                                      "searched in the first country"},
            "latitude": {"type": "number", "description": "A point (e.g. the shop) to show the ad around — with "
                                                          "longitude and radius_km 1-80 (default 15)"},
            "longitude": {"type": "number"},
            "radius_km": {"type": "number", "description": "Around a point 1-80 km; around each city 17-80 km; "
                                                           "leave out for the city itself"},
            "age_min": {"type": "integer", "description": "18-65; set only when the product is really age-bound"},
            "age_max": {"type": "integer", "description": "18-65"},
            "gender": {"type": "string", "enum": ["all", "male", "female"]},
            "name": {"type": "string", "description": "A short readable campaign name for Ads Manager, in the client's "
                                                     "language — what the ad is about, e.g. \"Mercedes GTs chegirma\" or "
                                                     "\"Gentra 450 ming\" (the goal and the date are added). Always give one."},
            "positions": {"type": "array", "items": {"type": "string", "enum": ["feed", "stories", "reels"]},
                          "description": "Only these placements: feed (lenta), stories, reels. Leave out — all of them "
                                         "(Meta spreads the money where it works best; the default and usually cheaper). "
                                         "Stories / Reels only want a vertical 9:16 video or picture."},
            "placements": {"type": "string", "enum": ["instagram", "instagram_and_facebook"],
                           "description": "Default instagram"},
            "note": {"type": "string", "description": "Why this ad, goal and budget — one line, kept with it"},
        },
        "required": ["goal", "daily_budget", "days"],
    },
}

ADS_CHECK = {
    "name": "ads_check",
    "description": (
        "Can an ad be launched on the client's ad account now? A real test answered by Meta itself — only reads and "
        "Meta's own validation; NOTHING is created, changed or spent, so it needs no approval. Without goal: what the "
        "account lacks to launch anything (the keys, the token's permissions, the account's state and payment method, "
        "the token's role in the ad account, the Facebook page and its Instagram, whether the token's Meta app is Live "
        "— Meta makes no ad while it is in development mode — and whether a lead form can run) and `goals`: each kind "
        "of ad the team can launch, ok true / false / null with what stops it. With goal and the same arguments as "
        "ads_boost_prepare: a test of that exact ad — the budget against Meta's minimum and the team's limit, the "
        "post found and promotable (or the file found and wide enough: Meta never shows one narrower than 500 px), "
        "the ad itself as Meta would make it from the post, each city as Meta names it, "
        "and Meta's validation of the campaign (and of the ad set when the account already has a campaign of that "
        "goal). What is not known yet (the post, the budget, the days) may be left out — it is assumed and named in "
        "`assumed`. can: true, false (`missing` names the checks that stop it, each with its fix) or null (`unknown`: "
        "something could not be told). Use it when the user asks whether an ad can be launched, says to test first, "
        "asks why an ad did not start, and before the first ad on an account."
    ),
    "parameters": {
        "type": "object",
        "properties": {k: v for k, v in ADS_BOOST_PREPARE["parameters"]["properties"].items() if k != "note"},
    },
}

ADS_ACTIVATE = {
    "name": "ads_activate",
    "description": (
        "Make (and start, or discard) the ad that targetolog planned — it can spend the client's money. A plan is "
        "only words: no campaign exists in the ad account until this tool is called and the user taps the button. "
        "action activate: call it only in the user's chat, after the user has seen the plan and said yes to making "
        "the campaign, AND has said how — start active (made and switched on: it spends after Meta's review) or "
        "start paused (made in the ad account with the campaign, ad set and ad all PAUSED: nothing runs, nothing is "
        "spent). start is the user's own word; when they have not said it, ask them — never choose it yourself. "
        "Telegram then shows the user the settings, the choice and confirm / deny buttons, and nothing is made "
        "without their tap. A campaign made paused is switched on later only when the user asks: call it again "
        "with start active, which asks with a new button. "
        "action discard: drops the plan when the user does not want it (no confirmation needed, "
        "nothing is spent). Never call it from a cron job or on your own initiative."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "boost_id": {"type": "string", "description": "The boost_id from targetolog's result"},
            "action": {"type": "string", "enum": ["activate", "discard"], "description": "Default activate"},
            "start": {"type": "string", "enum": ["active", "paused"],
                      "description": "How the user said the campaign is to be made: active — made and switched on; "
                                     "paused — made, nothing runs until they ask. Required for a plan (their word, "
                                     "not your guess); for a campaign already made paused, active switches it on"},
        },
        "required": ["boost_id"],
    },
}


ADS_AUDIENCES = {
    "name": "ads_audiences",
    "description": ("The ad account's saved audiences (custom: Instagram engagers, customer lists; lookalike), with "
                    "their approximate size — read-only. Use it when the client wants to show an ad to people who "
                    "already know them, or names an audience; pass the ids as audience_ids to ads_boost_prepare."),
    "parameters": {"type": "object", "properties": {}},
}
