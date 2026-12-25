/* Where the panel is: everything after # — "#<view>". The Orient Rent Car panel has only the Marketing pages and Bot users
   (Agentic's monitor, cut down: no conversations, departments or AI staff). */
import type { IconName } from "../../components/Icon";
import type { MonitorTexts } from "./texts";
import type { Permission } from "./types";

export const VIEWS = ["marketing-analytics", "marketing-messages", "marketing-guide", "marketing-connections",
  "botusers"] as const;
export type View = (typeof VIEWS)[number];

/** Who may open a view (nobody else gets it: the address falls back to the first one they may open). */
export const GATES: Record<View, Permission | null> = {
  "marketing-analytics": "marketing.view", "marketing-messages": "seller.view", "marketing-guide": "marketing.view",
  "marketing-connections": "marketing.view",
  botusers: "people.manage",
};

/** The Marketing pages, in the menu's order. */
/** Views whose content would still come from the browser (demo/server.ts), not the server: they carry the "Demo mode"
 *  label. None now: every page is the server's. */
export const DEMO_VIEWS: readonly View[] = [];

export const MARKETING_VIEWS: readonly View[] = ["marketing-analytics", "marketing-messages", "marketing-guide",
  "marketing-connections"];

export function opens(view: View, can: (p: Permission) => boolean): boolean {
  const gate = GATES[view];
  return !gate || can(gate);
}

/** Kept for the parts shared with Agentic (a chip that filters a list): the panel has no filters. */
export interface Filters {
  status: string;
  person: string;
  personName: string;
  front: string;
  dept: string;
  agent: string;
  q: string;
}
export type FilterKey = keyof Filters;
export const NO_FILTERS: Filters = { status: "", person: "", personName: "", front: "", dept: "", agent: "", q: "" };

export interface Route {
  view: View;
}

/** The first view this person may open. */
export function homeView(can: (p: Permission) => boolean): View {
  return VIEWS.find((v) => opens(v, can)) ?? "marketing-analytics";
}

/** The route in an address's hash ("" or "#…"): an unknown view, or one this person may not open, is home. */
export function parseRoute(hash: string, can: (p: Permission) => boolean): Route {
  const name = (hash || "").replace(/^#/, "").split("?")[0];
  const known = (VIEWS as readonly string[]).includes(name) && opens(name as View, can);
  return { view: known ? (name as View) : homeView(can) };
}

export function routeString(route: Route): string {
  return `#${route.view}`;
}

/** A view's name in the menu (and the browser's tab). */
export function viewName(t: MonitorTexts, view: View): string {
  return {
    botusers: t.botUsers, "marketing-analytics": t.marketingAnalytics, "marketing-messages": t.marketingMessages,
    "marketing-guide": t.marketingGuide, "marketing-connections": t.marketingConnections,
  }[view];
}

/** A view's title in the bar. */
export function viewTitle(t: MonitorTexts, view: View): string {
  return {
    botusers: t.titleBotUsers, "marketing-analytics": t.titleMarketingAnalytics,
    "marketing-messages": t.titleMarketingMessages, "marketing-guide": t.titleMarketingGuide,
    "marketing-connections": t.titleMarketingConnections,
  }[view];
}

export const VIEW_ICONS: Record<View, IconName> = {
  botusers: "adduser",
  "marketing-analytics": "insights", "marketing-messages": "chat", "marketing-guide": "doc",
  "marketing-connections": "plug",
};
