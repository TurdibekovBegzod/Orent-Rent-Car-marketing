/* Marketing → Connections (#marketing-connections, marketing.view): the firm's Meta app (MetaApp.tsx: App ID, App
   Secret, verify token, the Direct webhook), its Telegram bot (TelegramBot.tsx: the token, sealed) and the brands (Brands.tsx: each brand's Instagram, page, ad account and
   Business IDs, competitors and token, added and changed here by those who manage settings), each with
   what Meta said of it — what it lacks to launch ads, to post and to answer in Direct — in its own card. No brand:
   nothing is checked. Nothing else: every system the agents work with
   (Instagram, the ads, amoCRM, the sales system, voice, video…) is set once on Data → Connections, the same for every
   department (the owner, 2026-11-07), and a key is one for the whole company whichever card saved it. A token never
   comes back to the page: only whether it is saved. All of it is kept in the database, sealed; none of it in .env.
   The Meta app, the Telegram bot and OpenRouter are cards (Bitrix24 is not used here: the owner, 2026-12-25; its code stays unconnected) side by side (up to three in a row); the brands are their
   own section below them. The search at the top hides every card, and every brand, it does not match. */
import { useCallback, useState } from "react";
import { Icon } from "../../../components/Icon";
import { fill } from "../../../lib/i18n";
import type { System } from "../connections/types";
import { useMonitor, type ViewProps } from "../context";
import { BrandsSection } from "./Brands";
import { MetaAppSection } from "./MetaApp";
import { OpenRouterSection } from "./OpenRouter";
import { TelegramSection } from "./TelegramBot";
import { marketingTexts } from "./texts";

/** GET /api/marketing/connections: still answered for other readers; this page does not ask it any more. */
export interface BotState {
  set: boolean;
  state: "ok" | "warn" | "bad" | "off";
  code: string;
  bot?: string;
  pending?: number;
  detail?: string;
}

export interface MarketingConnectionsPage {
  bot?: BotState;
  systems: System[];
}

export function MarketingConnectionsView({ active, visit }: ViewProps) {
  const { lang, can } = useMonitor();
  const m = marketingTexts[lang];
  const manage = can("settings.manage");
  const changed = useCallback(() => undefined, []);         // a brand saved: the Brands block reads itself again
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Record<string, boolean>>({});   // which card (or the brands) the search matches
  const report = useCallback((id: string, hit: boolean) => {
    setHits((old) => (old[id] === hit ? old : { ...old, [id]: hit }));
  }, []);
  const cards = ["meta-app", "telegram", "openrouter"].filter((id) => hits[id] !== false).length;
  const nothing = q.trim() !== "" && Object.keys(hits).length > 0 && !Object.values(hits).some(Boolean);
  const props = { active, visit, manage, query: q, report };
  return (
    <div id="marketing-connections-page">
      <p className="page-lead">{m.connLead}</p>
      <div className="toolbar conn-toolbar">
        <label className="field">
          <span className="sr">{m.connSearch}</span>
          <Icon name="search" />
          <input id="conn-q" type="search" autoComplete="off" spellCheck={false} placeholder={m.connSearch} value={q}
                 onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") setQ(""); }} />
        </label>
      </div>
      <section className="brands conn-section" id="connections" hidden={cards === 0}>
        <div className="systems conn-grid">
          <MetaAppSection {...props} />
          <TelegramSection {...props} />
          <OpenRouterSection {...props} />
        </div>
      </section>
      {nothing && <p className="note" id="conn-nothing">{fill(m.connNothing, { q: q.trim() })}</p>}
      <BrandsSection {...props} onChanged={changed} />
    </div>
  );
}
