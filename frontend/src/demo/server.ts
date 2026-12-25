/* What the panel asks and the server does not answer yet, answered in the browser: the company's names and clock
   (demo/data.ts), and a list taken away as Excel, refused. Nothing reaches any server, Meta or Telegram. */
import { ApiError } from "../lib/api";
import { META } from "./data";

const say = (uz: string, en: string, lang: string) => (lang === "en" ? en : uz);

/** Paths answered for real by Django: signing in, Marketing → Connections (the brands and their checks with Meta, the
 *  Telegram bot: backend/marketing/telegram.py), Marketing → Analytics (read from Meta, backend/marketing/analytics.py),
 *  Marketing → Messages (the Instagram Direct the webhook keeps, backend/instagram/desk.py), Marketing → Guide (the
 *  seller's rules: backend/marketing/guide.py) and Bot users (backend/marketing/telegram.py people_page). */
export function isReal(path: string): boolean {
  return path.startsWith("/api/auth/") || path.startsWith("/api/marketing/") || path.startsWith("/api/seller/")
    || path === "/api/people" || path.startsWith("/api/people?") || path.startsWith("/api/people/");
}

/** The browser's answer to one request the server does not answer yet: its JSON, or an ApiError like the server's. */
export async function demoAnswer(method: string, path: string, body: unknown): Promise<unknown> {
  void body;
  const url = new URL(path, window.location.origin);
  const p = url.pathname;
  const lang = url.searchParams.get("lang") || "uz";
  if (method === "GET" && p === "/api/monitor/meta") return { ...META, now: new Date().toISOString() };
  if (p === "/api/lists/xlsx") {
    throw new ApiError(say("Excel'ga yuklab olish hali bu serverda yo'q", "Taking a list as Excel is not on this server yet", lang),
      400, "not_here");
  }
  throw new ApiError(say("Bu sahifa hali bu serverda yo'q", "Not on this server yet", lang), 404, "not_here");
}
