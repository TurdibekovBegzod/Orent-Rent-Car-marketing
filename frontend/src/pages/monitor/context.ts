/* What every part of the panel shares (MonitorPage provides it): the language and its texts, the company (meta), who
   is signed in, the route, the server, the toast, the problem banner and dialogs. A view reads it with useMonitor(). */
import { createContext, useContext, type ReactNode } from "react";
import type { Me } from "../../lib/api";
import type { Lang } from "../../lib/i18n";
import type { Format } from "./format";
import type { FilterKey, Route, View } from "./route";
import type { MonitorTexts } from "./texts";
import type { Meta, Permission } from "./types";

export interface Server {
  /** GET; a 401 sends the person to sign in; `lang` asks for refusals in the page's language. */
  get<T>(path: string, lang?: Lang): Promise<T>;
  /** POST JSON with the session's CSRF value. */
  post<T>(path: string, body: unknown, lang?: Lang): Promise<T>;
  /** POST a file's bytes as the body (`path` carries its query). */
  upload<T>(path: string, file: Blob): Promise<T>;
}

export interface Monitor {
  lang: Lang;
  t: MonitorTexts;
  f: Format;
  meta: Meta | null;
  me: Me | null;
  can(permission: Permission): boolean;
  /** The server's clock, in ms. */
  now(): number;

  route: Route;
  visits: Record<View, number>;
  /** Shared parts (a bot's chip) may ask for a filtered list: the panel has none, so it does nothing. */
  filter(key: FilterKey, value: string | number, label?: string): void;

  server: Server;
  toast(text: string): void;
  /** The banner under the bar: `source` is a view or "meta"; null takes that source's banner off. */
  problem(source: string, err: unknown): void;
  openModal(content: ReactNode, opts?: { wide?: boolean; sheet?: boolean }): void;
  closeModal(): void;
  /** The counts in the menu that views know (Bot users: people waiting). */
  setNavCount(which: NavCount, n: number): void;
}

export type NavCount = "waiting";

/** What MonitorPage gives each view. */
export interface ViewProps {
  /** The view is the one shown (the others stay, hidden, and keep what they hold). */
  active: boolean;
  /** Changes on every visit that should load the view's data again. */
  visit: number;
}

export const MonitorContext = createContext<Monitor | null>(null);

export function useMonitor(): Monitor {
  const found = useContext(MonitorContext);
  if (!found) throw new Error("useMonitor outside MonitorPage");
  return found;
}
