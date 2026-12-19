"""Schema the LLM sees for business_stats."""

BUSINESS_STATS = {
    "name": "business_stats",
    "description": (
        "The client's own business numbers from its rental CRM (orient-agent), refreshed every hour, read-only, no "
        "customer data: the fleet (cars by class and model, day prices, deposits, km limits), rentals and revenue "
        "(so'm) by model, class, branch and weekday for the last 30 / 90 / 365 days, the average rental length, "
        "rentals by month, and how many cars of each class are already booked on each of the next 14 days. Use it "
        "before a content plan, a post or an ad that sells cars (lead with the models people actually rent), for "
        "'what sells', seasonality, and to pick which class to push when cars stand free."),
    "parameters": {
        "type": "object",
        "properties": {
            "section": {"type": "string", "enum": ["all", "fleet", "rentals", "months", "availability"],
                        "description": "fleet — cars and prices; rentals — one period's rentals; months — by month; "
                                       "availability — booked cars in the next 14 days; all (default)"},
            "days": {"type": "integer", "enum": [30, 90, 365],
                     "description": "The rentals period for section rentals / all (default 90)"},
        },
    },
}
