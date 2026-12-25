/* What the browser still answers itself: the company's names, colours and clock (GET /api/monitor/meta), read once at
   the start. No page's content is made up: the analytics, the Direct messages, the bot's users and the guide are
   Django's (backend/marketing/analytics.py, backend/instagram/desk.py, backend/marketing/telegram.py,
   backend/marketing/guide.py). */
import type { Meta } from "../pages/monitor/types";

export const COMPANY = "Orient Rent Car";

export const META: Meta = {
  company: COMPANY, language: "uz", timezone: "Asia/Tashkent", provider: "anthropic", budget: 0,
  agents: {},
  departments: [{ id: "marketing", name: "Marketing", color: "#2f8fd8" }, { id: "legal", name: "Huquq", color: "#7c5ce0" }],
  fronts: { main: { label: "Orient Rent Car bot", type: "telegram" } },
  people: {},
  systems: {},
  now: new Date().toISOString(),
};
