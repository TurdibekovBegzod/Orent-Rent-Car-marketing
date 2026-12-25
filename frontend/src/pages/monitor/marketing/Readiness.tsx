/* Marketing → Connections: what Meta said of a brand (GET /api/marketing/readiness, POST …/readiness/check and
   …/brands/check): the answers' shapes and one check's line. Brands.tsx shows them in each brand's own card. */
import { Icon } from "../../../components/Icon";
import { fill } from "../../../lib/i18n";
import type { MarketingTexts } from "./texts";

export interface ReadyCheck {
  id: string;
  ok: boolean | null;
  [detail: string]: unknown;
}

export interface ReadyBrand {
  brand: string;
  key?: string;                            // the brand's key: its card
  instagram?: string;
  ready: boolean;
  missing?: string[];
  checks: ReadyCheck[];
  goals?: Record<string, { ok: boolean | null; why: string[] }>;
}

export interface ReadyAnswer {
  mode?: string;
  brands?: ReadyBrand[];
  error?: string;
  code?: string;
}

/** GET /api/marketing/readiness, POST /api/marketing/readiness/check */
export interface ReadinessPage {
  checked_at: string | null;
  accounts?: ReadyAnswer;
  direct?: ReadyAnswer;
  ads?: ReadyAnswer;
  posts?: ReadyAnswer;
}

/** A check's details as the texts' {placeholders}: lists joined, nothing else but strings and numbers. */
function vars(c: ReadyCheck, m: MarketingTexts): Record<string, string | number> {
  const out: Record<string, string | number> = {};
  for (const [k, v] of Object.entries(c)) {
    if (Array.isArray(v)) out[k] = v.join(", ");
    else if (typeof v === "string" || typeof v === "number") out[k] = v;
  }
  if (out.expires === "never") out.expires = m.neverExpires;
  return out;
}

/** A text filled with what the check told; a detail it did not tell leaves no trace ("· {who}", "({currency})", "@{x}"). */
function say(text: string, v: Record<string, string | number>): string {
  return fill(text, v).replace(/\s*(?:·\s*)?[@(]?\{\w+\}\)?/g, "").trim();
}

/** One check: ✓ its label; ✗ its label, what fixes it and Meta's words; ? why it is not known. */
export function CheckLine({ c, texts, m, problem = false, needs }: {
  c: ReadyCheck; texts: Record<string, [string, string]>; m: MarketingTexts;
  /** What to do, as a command ("Link …", "… ulang"), under a missing line. */
  needs?: Record<string, string>;
  /** In a job's "what is missing": the problem and its fix first, what is needed under it (never the need alone, which
   *  reads as if it held). */
  problem?: boolean;
}) {
  const [label, fix] = texts[c.id] || [c.id, ""];
  const v = vars(c, m);
  const state = c.ok === true ? "ok" : c.ok === false ? "no" : "unk";
  if (problem && c.ok === false && fix) {
    return (
      <li className="no" data-check={c.id}>
        <Icon name="alert" className="i sm" />
        <span>
          {say(fix, v)}
          <small className="task-need">{needs?.[c.id] ? say(needs[c.id], v) : fill(m.taskNeeds, { what: say(label, v) })}</small>
          {typeof c.error === "string" && c.error !== "not set" && <small className="ready-error">{c.error}</small>}
        </span>
      </li>
    );
  }
  return (
    <li className={state} data-check={c.id}>
      <Icon name={c.ok === true ? "check" : "alert"} className="i sm" />
      <span>
        {say(label, v)}
        {c.ok === false && fix && <small>{say(fix, v)}</small>}
        {c.ok === false && typeof c.error === "string" && c.error !== "not set" && <small className="ready-error">{c.error}</small>}
        {c.ok === null && <small>{c.limited ? m.readyLimited : typeof c.needs === "string" ? fill(m.readyNeeds, { needs: c.needs })
          : `${m.readyUnknown}${typeof c.error === "string" ? `: ${c.error}` : ""}`}</small>}
      </span>
    </li>
  );
}
