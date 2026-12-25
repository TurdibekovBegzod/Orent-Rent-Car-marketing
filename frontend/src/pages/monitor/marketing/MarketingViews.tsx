/* The Marketing pages (marketing.view; agentco/apps/pages/services/marketing.py, docs/marketing.md → Marketing pages),
   in the menu under the Marketing department as the Sales pages are under Sales, one brand at a time: the analytics
   (#marketing-analytics: the last 30 days' numbers, followers and reach by day, the latest posts' likes, the reels'
   watch time, every post's numbers, the ads and the leads they brought, months, competitors and topics, the audience —
   laid out as the Instagram analytics page) and the Direct messages
   (#marketing-messages: the seller desk, seller/SellerDesk.tsx). Every page here reads what the runtime kept from
   Instagram and the ad account; none calls Meta. Colours by meaning, from the chart series: followers --series-1, reach
   --series-3, interest (likes, watch) and the people who came --series-2, ad spend --series-4. */
import { Fragment, useEffect, useState, type ReactNode } from "react";
import { Icon } from "../../../components/Icon";
import { fill, type Lang } from "../../../lib/i18n";
import { Ago, errorText, LoadingPanel, vars } from "../bits";
import { useMonitor, type ViewProps } from "../context";
import { count, dm, short, useSales } from "./logic";
import { Tile } from "./parts";
import { marketingTexts, type MarketingTexts } from "./texts";
import type { PeriodPage } from "./types";
import type { AdSums, AdsBlock, AnalyticsPage, Audience, BarItem, CampaignRow, ChatNumbers, ComparedTopic, Comparison, Competition, MkSync, MonthRow,
  Point } from "./types";

const BRAND_KEY = "agentco-marketing-brand";

function savedBrand(): string | null {
  try {
    return localStorage.getItem(BRAND_KEY);
  } catch {
    return null;
  }
}

/** The brand shown, remembered by this browser; the server falls back to its first brand when it does not know it. */
function useBrand(): [string | null, (b: string) => void] {
  const [brand, setBrand] = useState<string | null>(savedBrand);
  return [brand, (b) => {
    try {
      localStorage.setItem(BRAND_KEY, b);
    } catch {
      /* remembered for this visit only */
    }
    setBrand(b);
  }];
}

function num(n: number | null | undefined): string {
  return n === null || n === undefined ? "—" : count(n);
}

/** Money in the ad account's currency: so'm in short ("1,25 mln so'm"), any other with its cents ("12.50 USD"). */
function money(n: number | null | undefined, cur: string, lang: Lang): string {
  if (n === null || n === undefined) return "—";
  if (cur === "UZS") return `${short(n, lang)} so'm`;
  const cents = Math.round(n * 100);
  const text = `${count(Math.trunc(cents / 100))}${lang === "uz" ? "," : "."}${String(Math.abs(cents % 100)).padStart(2, "0")}`;
  return cur ? `${text} ${cur}` : text;
}

function pct(n: number | null | undefined): string {
  return n === null || n === undefined ? "—" : `${n}%`;
}

/** A number against the same days before, coloured: "↑ 12%" green when it went the better way, red when the worse
 *  (`lessIsBetter`: money spent, a result's price). Null when there is nothing to set it against. */
function Delta({ now, before, days, s, lessIsBetter }: {
  now: number | null | undefined; before: number | null | undefined; days: number; s: MarketingTexts; lessIsBetter?: boolean;
}): ReactNode {
  if (typeof now !== "number" || !before) return null;
  const v = Math.round(((now - before) / before) * 100);
  const good = lessIsBetter ? v < 0 : v > 0;
  return (
    <>
      <span className={`mk-delta${v === 0 ? "" : good ? " up" : " down"}`} data-delta={v}>
        {v > 0 ? "↑ " : v < 0 ? "↓ " : ""}{Math.abs(v)}%
      </span>{" "}{fill(s.vsTail, { n: days })}
    </>
  );
}

function brandName(s: MarketingTexts, brand: string): string {
  return brand || s.oneAccount;
}

function shortText(text: string, n: number, s: MarketingTexts): string {
  const one = (text || "").split(/\s+/).join(" ").trim();
  if (!one) return s.noCaption;
  return one.length > n ? `${one.slice(0, n)}…` : one;
}

function BrandSelect({ brands, value, onChange }: { brands: string[]; value: string | null; onChange: (v: string) => void }) {
  const { lang } = useMonitor();
  const s = marketingTexts[lang];
  if (brands.length < 2) return null;
  return (
    <select className="st-select" id="mk-brand" value={value ?? ""} onChange={(e) => onChange(e.target.value)} aria-label={s.brand}>
      {brands.map((b) => <option key={b || "-"} value={b}>{brandName(s, b)}</option>)}
    </select>
  );
}

/** When Instagram was read last, whether that went well, and which brands could not be read. */
function SyncLine({ sync }: { sync: MkSync | null }) {
  const { lang } = useMonitor();
  const s = marketingTexts[lang];
  if (sync?.counts?.demo) return <p className="note sl-sync bad" id="mk-sync">{s.syncDemo}</p>;
  if (!sync || (!sync.last_ok_at && !sync.error)) return <p className="note sl-sync bad" id="mk-sync">{s.syncNever}</p>;
  const failed = sync.counts?.failed || [];
  if (sync.ok === false || !sync.last_ok_at) {
    return (
      <p className="note sl-sync bad" id="mk-sync">
        {fill(s.syncFailed, { error: sync.error || "?" })}
        {sync.last_ok_at && <> {s.syncKept} <Ago iso={sync.last_ok_at} /></>}
      </p>
    );
  }
  const [before, after] = s.syncOk.split("{ago}");
  return (
    <p className="note sl-sync" id="mk-sync">
      {before}<Ago iso={sync.last_ok_at} />{after}
      {failed.length > 0 && <> {fill(s.notRead, { brands: failed.join(", ") })}</>}
    </p>
  );
}

function Card({ title, series, children, id, extra }: {
  title: string; series?: 1 | 2 | 3 | 4; children: ReactNode; id?: string; extra?: ReactNode;
}) {
  const head = <h3>{series && <span className={`mk-key s${series}`} aria-hidden="true" />}{title}</h3>;
  return (
    <div className="panel mk-card" id={id}>
      {extra ? <div className="mk-card-head">{head}{extra}</div> : head}
      {children}
    </div>
  );
}

/** How a list of posts or reels is ordered: the most (likes, seconds) first, or the newest first. */
type Order = "top" | "new";

function storedOrder(key: string): Order {
  try {
    return localStorage.getItem(key) === "new" ? "new" : "top";
  } catch {
    return "top";
  }
}

/** A list's order, remembered by this browser. */
function useOrder(key: string): [Order, (o: Order) => void] {
  const [order, setOrder] = useState<Order>(() => storedOrder(key));
  return [order, (o) => {
    try {
      localStorage.setItem(key, o);
    } catch {
      /* remembered for this visit only */
    }
    setOrder(o);
  }];
}

function ordered(items: BarItem[], order: Order): BarItem[] {
  const when = (p: BarItem) => Date.parse(p.date) || 0;
  return [...items].sort((a, b) => (order === "top" ? b.value - a.value || when(b) - when(a) : when(b) - when(a)));
}

/* ------------------------------------------------------------------ the days chosen at the top */
type Preset = "1" | "7" | "30" | "90" | "m";
interface Span { preset: Preset | null; since: string; until: string }

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const dayOf = (text: string) => new Date(Number(text.slice(0, 4)), Number(text.slice(5, 7)) - 1, Number(text.slice(8, 10)));
const moved = (text: string, days: number) => { const d = dayOf(text); d.setDate(d.getDate() + days); return iso(d); };
const dayMonth = (text: string) => `${text.slice(8, 10)}.${text.slice(5, 7)}`;

/** A ready span, counted from the server's today: N days end yesterday (a day is whole only once it is over); today
 *  and this month end today. */
function presetSpan(preset: Preset, today: string): Span {
  if (preset === "1") return { preset, since: today, until: today };
  if (preset === "m") return { preset, since: `${today.slice(0, 8)}01`, until: today };
  return { preset, since: moved(today, -Number(preset)), until: moved(today, -1) };
}

function SpanBar({ span, today, onChange }: { span: Span; today: string; onChange: (s: Span) => void }) {
  const { lang } = useMonitor();
  const s = marketingTexts[lang];
  const names: [Preset, string][] = [["1", s.spanToday], ["7", fill(s.spanDays, { n: 7 })], ["30", fill(s.spanDays, { n: 30 })],
    ["90", fill(s.spanDays, { n: 90 })], ["m", s.spanMonth]];
  const own = (since: string, until: string) => {
    if (!since || !until || until > today) return;
    onChange({ preset: null, since: since > until ? until : since, until });
  };
  return (
    <div className="mk-span" id="mk-span">
      <div className="seg" role="group" aria-label={s.spanLabel}>
        {names.map(([key, label]) => (
          <button key={key} type="button" className={span.preset === key ? "on" : undefined} aria-pressed={span.preset === key}
                  data-span={key} onClick={() => onChange(presetSpan(key, today))}>{label}</button>
        ))}
      </div>
      <div className="mk-span-dates">
        <Icon name="calendar" className="i sm" />
        <input type="date" id="mk-span-since" aria-label={s.spanFrom} value={span.since} max={span.until}
               onChange={(e) => own(e.target.value, span.until)} />
        <span aria-hidden="true">–</span>
        <input type="date" id="mk-span-until" aria-label={s.spanTo} value={span.until} min={span.since} max={today}
               onChange={(e) => own(span.since, e.target.value)} />
      </div>
    </div>
  );
}

function OrderSeg({ value, onChange, s, id }: { value: Order; onChange: (o: Order) => void; s: MarketingTexts; id: string }) {
  return (
    <div className="seg mk-order" role="group" aria-label={s.sortBy} id={id}>
      {(["top", "new"] as const).map((o) => (
        <button key={o} type="button" className={value === o ? "on" : undefined} aria-pressed={value === o}
                onClick={() => onChange(o)}>{o === "top" ? s.sortTop : s.sortNew}</button>
      ))}
    </div>
  );
}

const W = 520;
const H = 170;
const LEFT = 52;
const BOTTOM = 20;
const TOP = 10;

/** A line over the days, filled under it; its lowest, middle and highest values on the left, three days below. */
function LineChart({ points, series, id }: { points: Point[]; series: 1 | 2 | 3 | 4; id: string }) {
  if (points.length < 2) return <p className="note">—</p>;
  const values = points.map((p) => p.value);
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const span = hi - lo || 1;
  const x = (i: number) => LEFT + (i / (points.length - 1)) * (W - LEFT - 6);
  const y = (v: number) => TOP + (1 - (v - lo) / span) * (H - TOP - BOTTOM);
  const line = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(" ");
  const area = `${line} L${x(points.length - 1).toFixed(1)},${H - BOTTOM} L${x(0).toFixed(1)},${H - BOTTOM} Z`;
  const whole = values.every(Number.isInteger);
  const ticks = [hi, lo + span / 2, lo].filter((v) => !whole || span > 2 || Number.isInteger(v));
  const small = (v: number) => (!whole && hi < 10 ? v.toFixed(2).replace(".", ",") : count(Math.round(v)));
  const days = [0, Math.floor((points.length - 1) / 2), points.length - 1];
  return (
    <svg className={`chart mk-line s${series}`} id={id} viewBox={`0 0 ${W} ${H}`} role="img" aria-hidden="true">
      {ticks.map((v, i) => (
        <g key={i}>
          <line className="grid" x1={LEFT} x2={W - 6} y1={y(v)} y2={y(v)} />
          <text className="axis" x={LEFT - 6} y={y(v) + 3} textAnchor="end">{small(v)}</text>
        </g>
      ))}
      <path className="area" d={area} />
      <path className="stroke" d={line} />
      {points.map((p, i) => (
        <circle key={p.day} className="hit" cx={x(i)} cy={y(p.value)} r={6} data-tip={`${dm(p.day)} · ${small(p.value)}`} />
      ))}
      {days.map((i) => <text key={i} className="axis" x={x(i)} y={H - 4} textAnchor="middle">{points[i].day.slice(5)}</text>)}
    </svg>
  );
}

/** One bar per item, its length against the largest; the label a link to the post when it has one. */
function BarList({ items, unit, series, id, colors }: {
  items: { key: string; label: string; value: number; link?: string | null; strong?: boolean; tag?: string }[];
  unit: string; series: 1 | 2 | 3; id: string; colors?: (key: string) => string | undefined;
}) {
  const top = Math.max(1, ...items.map((i) => i.value));
  return (
    <ul className="mk-bars" id={id}>
      {items.map((it) => {
        const row = (
          <>
            <span className="mk-bar-label">
              {it.link && <Icon name="external" className="i mk-open" />}{it.tag && <span className="mk-tag">{it.tag}</span>}{it.label}
            </span>
            <span className={`mk-bar s${series}${colors?.(it.key) ? ` ${colors(it.key)}` : ""}`}>
              <span style={vars({ w: Math.max(1, Math.round((it.value / top) * 100)) })} />
            </span>
            <b>{count(it.value)}{unit}</b>
          </>
        );
        /* a post or reel opens on Instagram: the whole row is its link */
        return (
          <li key={it.key} className={[it.strong ? "strong" : "", it.link ? "linked" : ""].filter(Boolean).join(" ") || undefined}>
            {it.link ? <a className="mk-bar-row" href={it.link} target="_blank" rel="noreferrer">{row}</a> : row}
          </li>
        );
      })}
    </ul>
  );
}

function postItems(items: BarItem[], n: number, s: MarketingTexts) {
  return items.map((p, i) => ({ key: `${p.date}-${i}`, label: `${p.date.slice(5, 10)} ${shortText(p.caption, n, s)}`, value: p.value,
                                link: p.link, tag: p.feed === false ? s.notInFeed : undefined }));
}

/** A campaign's warning as the page says it: "code" or "code:value" (marketing/analytics.py, _warnings). */
function warnText(w: string, s: MarketingTexts): string {
  const at = w.indexOf(":");
  const code = at < 0 ? w : w.slice(0, at);
  const said = s.warns[code];
  return said ? fill(said, { v: at < 0 ? "" : w.slice(at + 1) }) : w;
}

type ReelKey = "date" | "views" | "reach" | "likes" | "comments" | "saved" | "shares" | "value";

/** Every reel the account has, each with its own numbers; a header sorts by it, a reel opens on Instagram. */
function ReelsTable({ rows }: { rows: BarItem[] }) {
  const { lang } = useMonitor();
  const s = marketingTexts[lang];
  const [by, setBy] = useState<ReelKey>("date");
  if (!rows.some((r) => r.views !== undefined)) return null;          // only a reel read with its numbers
  const sorted = by === "date" ? rows : [...rows].sort((a, b) => (Number(b[by] ?? -1) - Number(a[by] ?? -1)));
  const cols: [ReelKey, string][] = [["views", s.colViews], ["reach", s.colReach], ["likes", s.colLikes],
    ["comments", s.colComments], ["saved", s.colSaved], ["shares", s.colShares], ["value", s.colWatch]];
  const head = (key: ReelKey, label: string, right = true) => (
    <th className={right ? "r" : undefined} aria-sort={by === key ? "descending" : undefined}>
      <button type="button" className={`mk-sort${by === key ? " on" : ""}`} onClick={() => setBy(key)}
              title={`${s.sortBy}: ${label}`}>{label}</button>
    </th>
  );
  return (
    <Card title={s.reelsAll} series={2} id="mk-reels-all">
      <div className="mk-table-scroll">
        <table className="table sl-table">
          <thead><tr>{head("date", s.colReel, false)}{cols.map(([k, l]) => <Fragment key={k}>{head(k, l)}</Fragment>)}</tr></thead>
          <tbody>
            {sorted.map((r, i) => {
              const label = `${r.date.slice(0, 10)} · ${shortText(r.caption, 60, s)}`;
              return (
                <tr key={`${r.date}-${i}`}>
                  <td className="mk-reel">
                    {r.link ? (
                      <a href={r.link} target="_blank" rel="noreferrer">
                        <Icon name="external" className="i mk-open" />{r.feed === false && <span className="mk-tag">{s.notInFeed}</span>}{label}
                      </a>
                    ) : label}
                  </td>
                  <td className="r">{num(r.views)}</td><td className="r">{num(r.reach)}</td><td className="r">{num(r.likes)}</td>
                  <td className="r">{num(r.comments)}</td><td className="r">{num(r.saved)}</td><td className="r">{num(r.shares)}</td>
                  <td className="r">{r.measured ? `${r.value} s` : "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="note">{fill(s.reelsAllNote, { n: rows.length })}</p>
    </Card>
  );
}

function Months({ rows }: { rows: MonthRow[] }) {
  const { lang } = useMonitor();
  const s = marketingTexts[lang];
  if (!rows.length) return null;
  return (
    <Card title={s.months} id="mk-months">
      <div className="scroll-x">
        <table className="table sl-table">
          <thead><tr><th>{s.month}</th><th className="r">{s.days}</th><th className="r">{s.followers}</th><th className="r">{s.reach}</th></tr></thead>
          <tbody>
            {rows.map((m) => (
              <tr key={m.month}>
                <td>{s.monthNames[Number(m.month.slice(5, 7)) - 1]} {m.month.slice(0, 4)}</td>
                <td className="r">{m.days}</td><td className="r">{num(m.followers)}</td><td className="r">{count(m.reach)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

type Period = "30" | "7";

/** Topics only one side spoke about, the strongest first: what was made, what we could make, and the posts themselves. */
function TopicList({ rows, none }: { rows: ComparedTopic[]; none: string }) {
  const { lang } = useMonitor();
  const s = marketingTexts[lang];
  if (!rows.length) return <p className="note">{none}</p>;
  return (
    <ul className="mk-gaps">
      {rows.map((t) => (
        <li key={t.topic}>
          <strong>{t.topic}</strong>
          <span className="mk-gap-head">{fill(s.postCount, { n: t.count })}{t.accounts?.length ? ` · ${t.accounts.map((a) => `@${a}`).join(", ")}` : ""}</span>
          {t.what && <span>{t.what}</span>}
          {t.idea && <span className="mk-gap-idea"><b>{s.idea}:</b> {t.idea}</span>}
          <span className="mk-gap-posts">
            {t.posts.map((p) => (
              <a key={p.link} href={p.link} target="_blank" rel="noreferrer" title={p.caption}>
                @{p.username} · {p.date.slice(8, 10)}.{p.date.slice(5, 7)}{p.views !== null ? ` · ${fill(s.gapViews, { n: num(p.views) })}` : ""}{p.watched ? "" : ` · ${s.byCaption}`}
              </a>
            ))}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** The competitors: their followers beside ours, and "we and them" — what the agent team found by watching both
 *  sides' videos (made by itself once a week, or with the button), for the last 30 or 7 days. */
function CompetitionCards({ c, m, busy, onCompare }: {
  c: Competition; m: Comparison | undefined; busy: boolean; onCompare: () => void;
}) {
  const { lang } = useMonitor();
  const s = marketingTexts[lang];
  const [period, setPeriod] = useState<Period>("30");
  const shown = m?.periods?.[period];
  const working = busy || Boolean(m?.working);
  const none = !c.listed ? s.gapsNone : working ? s.comparing : s.notCompared;
  return (
    <>
      <div className="toolbar sl-toolbar mk-toolbar">
        <h2 className="section-title">{s.competitionTitle}</h2>
        {c.listed && (
          <>
            <div className="seg mk-order" role="group" aria-label={s.period} id="mk-compare-period">
              {(["30", "7"] as const).map((d) => (
                <button key={d} type="button" className={period === d ? "on" : undefined} aria-pressed={period === d}
                        onClick={() => setPeriod(d)}>{fill(s.lastDays, { n: d })}</button>
              ))}
            </div>
            <button type="button" className="btn small mk-refresh" id="mk-compare" disabled={working} aria-busy={working}
                    title={s.compareHint} onClick={onCompare}>
              <Icon name="refresh" className={`i sm${working ? " mk-spin" : ""}`} />{working ? s.comparingShort : s.compareNow}
            </button>
          </>
        )}
      </div>
      {m?.made_at && (
        <p className="note" id="mk-compare-made">
          {fill(s.comparedAt, { at: `${m.made_at.slice(8, 10)}.${m.made_at.slice(5, 7)} ${m.made_at.slice(11, 16)}`,
                                n: (m.watched ?? 0) + (m.remembered ?? 0), old: m.remembered ?? 0 })}
          {m.unwatched ? ` ${fill(s.comparedRest, { n: m.unwatched })}` : ""}
        </p>
      )}
      {m?.error && !working && <p className="note">{fill(s.compareFailed, { error: m.error })}</p>}
      {/* no competitors listed and nothing compared: one card says so once, not four cards with the same words */}
      {!c.listed && !shown && !c.accounts.length ? (
        <Card title={s.rivalsEmptyTitle} id="mk-rivals-empty">
          <p className="note">{s.rivalsNone}</p>
          <p className="note">{s.gapsNone}</p>
        </Card>
      ) : (
      <>
      <div className="grid2">
        <Card title={s.gaps} id="mk-gaps">{shown ? <TopicList rows={shown.they_only} none={s.noGaps} /> : <p className="note">{none}</p>}</Card>
        <Card title={s.ourOwn} id="mk-ours">{shown ? <TopicList rows={shown.we_only} none={s.noOurOwn} /> : <p className="note">{none}</p>}</Card>
      </div>
      <div className="grid2">
        <Card title={s.topics} id="mk-topics">
          {!shown ? <p className="note">{none}</p> : (
            <div className="scroll-x">
              <table className="table sl-table">
                <thead>
                  <tr><th>{s.topic}</th><th className="r"><span className="mk-key s1" aria-hidden="true" />{s.usCol}</th>
                    <th className="r"><span className="mk-key muted" aria-hidden="true" />{s.themCol}</th></tr>
                </thead>
                <tbody>
                  {shown.topics.map((t) => (
                    <tr key={t.topic}><td>{t.topic}</td><td className="r mk-us">{t.ours}</td><td className="r">{t.theirs}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
        <Card title={s.rivals} series={1} id="mk-rivals">
          {c.accounts.length ? (
            <>
              <BarList id="mk-rival-bars" series={1} unit=""
                       items={c.accounts.map((a) => ({ key: a.username, label: a.ours ? `${s.us} — @${a.username}` : `@${a.username}`,
                                                       value: a.followers || 0, strong: a.ours }))}
                       colors={(key) => (c.accounts.find((a) => a.username === key)?.ours ? undefined : "muted")} />
              <p className="note">{s.rivalsNote}</p>
            </>
          ) : <p className="note">{c.listed && c.failed.length ? fill(s.rivalsFailed, { error: c.failed[0].error }) : s.rivalsNone}</p>}
        </Card>
      </div>
      </>
      )}
    </>
  );
}

/** The audience as people (each share of today's followers, an estimate): cities, age, then gender — men in the
 *  followers' colour, women in the interest colour, "not said" grey, as the Instagram page has them. */
function AudienceCards({ audience, followers }: { audience: Audience | null | undefined; followers: number | null }) {
  const { lang } = useMonitor();
  const s = marketingTexts[lang];
  if (!audience || !followers || (!audience.age && !audience.gender && !audience.city)) return null;
  const people = (rows?: [string, number][], labels?: Record<string, string>) =>
    (rows || []).map(([name, pct]) => ({ key: name, label: labels?.[name] || name, value: Math.round((pct * followers) / 100) }));
  const card = (title: string, id: string, rows?: [string, number][], labels?: Record<string, string>,
                colors?: (key: string) => string | undefined) => (rows?.length ? (
    <Card title={title} series={1} id={id}>
      <BarList id={`${id}-bars`} series={1} unit="" items={people(rows, labels)} colors={colors} />
      <p className="note">{s.audNote}</p>
    </Card>
  ) : null);
  return (
    <div className="mk-grid3" id="mk-audience">
      {card(s.audCities, "mk-aud-city", audience.city)}
      {card(s.audAge, "mk-aud-age", audience.age)}
      {card(s.audGender, "mk-aud-gender", audience.gender, s.genders, (k) => (k === "F" ? "s2" : k === "M" ? undefined : "muted"))}
    </div>
  );
}

/** When the ad account was read last, and whether that went well. */
function AdsSyncLine({ sync }: { sync: MkSync | null }) {
  const { lang } = useMonitor();
  const s = marketingTexts[lang];
  if (sync?.counts?.demo) return <p className="note sl-sync bad" id="mk-ads-sync">{s.adsDemo}</p>;
  if (!sync || (!sync.last_ok_at && !sync.error)) return <p className="note sl-sync bad" id="mk-ads-sync">{s.adsNever}</p>;
  if (sync.ok === false || !sync.last_ok_at) {
    return <p className="note sl-sync bad" id="mk-ads-sync">{fill(s.adsFailed, { error: sync.error || "?" })}</p>;
  }
  const [before, after] = s.adsOk.split("{ago}");
  return <p className="note sl-sync" id="mk-ads-sync">{before}<Ago iso={sync.last_ok_at} />{after}</p>;
}

function Campaigns({ rows, cur, totals }: { rows: CampaignRow[]; cur: string; totals: AdSums }) {
  const { lang } = useMonitor();
  const s = marketingTexts[lang];
  return (
    <Card title={s.campaigns} id="mk-campaigns">
      {!rows.length ? <p className="note">{s.noCampaigns}</p> : (
        <div className="scroll-x">
          <table className="table sl-table">
            <thead>
              <tr>
                <th>{s.colCampaign}</th><th className="r">{s.colSpend}</th><th className="r">{s.colResult}</th>
                <th className="r">{s.colCost}</th><th className="r">{s.kLeads}</th><th className="r">{s.kConversations}</th>
                <th className="r">{s.colCtr}</th><th className="r">{s.colFreq}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((c) => (
                <tr key={c.id} data-status={c.status}>
                  <td>
                    <span className="mk-camp">{c.name || c.id}</span>{" "}
                    <span className={`chip${c.status === "ACTIVE" ? " ok" : ""}`}>{s.statuses[c.status] || c.status}</span>
                    {c.warnings.length > 0 && <span className="mk-warn">{c.warnings.map((w) => warnText(w, s)).join("; ")}</span>}
                  </td>
                  <td className="r">{money(c.spend, cur, lang)}</td>
                  <td className="r">{count(c.results)} {s.results[c.result_type] || c.result_type}</td>
                  <td className="r">{money(c.cost_per_result, cur, lang)}</td>
                  <td className="r">{count(c.leads)}</td><td className="r">{count(c.conversations)}</td>
                  <td className="r">{pct(c.ctr_pct)}</td><td className="r">{c.frequency ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {totals.video_views > 0 && <p className="note">{fill(s.videoViews, { n: count(totals.video_views) })}</p>}
    </Card>
  );
}

/** The brand's ad account: the last 30 days (against the 30 before when they are kept), each day, each campaign. */
function AdsSection({ ads, days = 30 }: { ads: AdsBlock | undefined; days?: number }) {
  const { lang } = useMonitor();
  const s = marketingTexts[lang];
  if (!ads) return null;
  const t = ads.totals;
  const cur = ads.currency || "";
  const prev = ads.previous;
  const vs = (now: number, before: number | undefined, lessIsBetter = false) =>
    typeof now === "number" && before ? <Delta now={now} before={before} days={days} s={s} lessIsBetter={lessIsBetter} /> : null;
  const both = (text: string | null, delta: ReactNode) => (text && delta ? <>{text} · {delta}</> : text || delta || undefined);
  return (
    <section className="mk-section" id="mk-ads">
      <h2 className="section-title">{s.adsTitle}</h2>
      <AdsSyncLine sync={ads.sync} />
      {!t || ads.brand === null ? (ads.sync?.last_ok_at ? <p className="note">{s.adsNone}</p> : null) : (
        <>
          {ads.own === false && <p className="note">{s.adsShared}</p>}
          <div className="kpis mk-kpis" id="mk-ads-kpis">
            <Tile id="mk-a-spend" label={s.kSpend} value={money(t.spend, cur, lang)}
                  sub={vs(t.spend, prev?.spend, true) ?? fill(s.activeSub, { n: t.active ?? 0 })} />
            <Tile id="mk-a-people" label={s.kPeople} value={num(t.people)} sub={vs(t.people, prev?.people) ?? s.peopleSub} />
            <Tile id="mk-a-person" label={s.kPerPerson} value={money(t.cost_per_person, cur, lang)} sub={s.perPersonSub} />
            <Tile id="mk-a-leads" label={s.kLeads} value={num(t.leads)}
                  sub={both(t.cost_per_lead !== null ? fill(s.perLead, { v: money(t.cost_per_lead, cur, lang) }) : null,
                            vs(t.leads, prev?.leads))} />
            <Tile id="mk-a-conv" label={s.kConversations} value={num(t.conversations)}
                  sub={both(t.cost_per_conversation !== null ? fill(s.perConversation, { v: money(t.cost_per_conversation, cur, lang) }) : null,
                            vs(t.conversations, prev?.conversations))} />
            <Tile id="mk-a-clicks" label={s.kClicks} value={num(t.clicks)}
                  sub={both(t.ctr_pct !== null ? fill(s.ctrSub, { v: t.ctr_pct }) : null, vs(t.clicks, prev?.clicks))} />
          </div>
          <div className="grid2">
            <Card title={s.spendDays} series={4}>
              <LineChart id="mk-spend-chart" series={4} points={(ads.days || []).map((d) => ({ day: d.day, value: d.spend }))} />
            </Card>
            <Card title={s.peopleDays} series={2}>
              <LineChart id="mk-people-chart" series={2}
                         points={(ads.days || []).map((d) => ({ day: d.day, value: d.leads + d.conversations }))} />
            </Card>
          </div>
          <Campaigns rows={ads.campaigns || []} cur={cur} totals={t} />
        </>
      )}
    </section>
  );
}

/** The panel's own conversations of the last days, a row for each channel: how many there were, how many of them
    became a lead and how many still wait for an answer. */
function ChatsSection({ chats }: { chats: AnalyticsPage["chats"] }) {
  const { lang } = useMonitor();
  const s = marketingTexts[lang];
  if (!chats) return null;
  const share = (n: number, of: number) => fill(s.chatsShare, { pct: of > 0 ? Math.round((n / of) * 100) : 0 });
  const row = (id: string, title: string, n: ChatNumbers) => (
    <>
      <h3 className="section-title">{title}</h3>
      <div className="kpis mk-kpis mk-chats-row" id={id}>
        <Tile id={`${id}-chats`} label={s.kChats} value={num(n.chats)} sub={fill(s.chatsEver, { n: num(n.all_chats) })} />
        <Tile id={`${id}-leads`} label={s.kChatLeads} value={num(n.leads)} sub={share(n.leads, n.chats)} />
        <Tile id={`${id}-unanswered`} label={s.kChatUnanswered} value={num(n.unanswered)}
              sub={n.unanswered ? share(n.unanswered, n.chats) : s.chatsNoneWaiting} />
      </div>
    </>
  );
  const t = chats.total;
  return (
    <section className="mk-section" id="mk-chats">
      <h2 className="section-title">{s.chatsTitle}</h2>
      <p className="note">{fill(s.chatsNote, { days: chats.days })}</p>
      {row("mk-c-ig", s.chatsIg, chats.ig)}
      {row("mk-c-tg", s.chatsTg, chats.tga)}
      <p className="note" id="mk-c-total">{fill(s.chatsTotal, { chats: num(t.chats), leads: num(t.leads), unanswered: num(t.unanswered) })}</p>
    </section>
  );
}

/** The fields a brand still lacks, named as the Brands dialog names them. */
function lacking(fields: string[], s: MarketingTexts): string {
  const label: Record<string, string> = { ig_user_id: s.fIgUserId, ig_token: s.fToken, ad_account_id: s.fAdAccount,
    ads_token: s.tokSystem };
  return fields.map((f) => label[f] || f).join(", ");
}

/** A part the brand has not been given yet: its heading stays, and what it lacks is said instead of its numbers. */
function Lacks({ id, title, text }: { id: string; title?: string; text: string }) {
  return (
    <section className="mk-section" id={id} data-lacks>
      {title && <h2 className="section-title">{title}</h2>}
      <div className="hint-box"><span>{text}</span></div>
    </section>
  );
}

/** The ads part: its numbers, or what the brand lacks for them. */
function AdsPart({ data, ads, days }: { data: AnalyticsPage; ads?: AdsBlock | null; days?: number }) {
  const { lang } = useMonitor();
  const s = marketingTexts[lang];
  const lacks = data.missing?.ads || [];
  if (lacks.length) return <Lacks id="mk-ads" title={s.adsTitle} text={fill(s.adsLacks, { fields: lacking(lacks, s) })} />;
  return <AdsSection ads={(ads === undefined ? data.ads : ads) ?? undefined} days={days} />;
}

/* ------------------------------------------------------------------ #marketing-analytics */
export function MarketingAnalyticsView({ active, visit }: ViewProps) {
  const { lang, server, toast } = useMonitor();
  const s = marketingTexts[lang];
  const [brand, setBrand] = useBrand();
  const q = new URLSearchParams(brand !== null ? { brand } : {}).toString();
  const [again, setAgain] = useState(0);                 // a brand being read: the page asks again until it is there
  const [polls, setPolls] = useState(0);                 // asked since the read began: five minutes at most
  const [comparing, setComparing] = useState(false);     // the "compare now" button's call on its way
  const [asking, setAsking] = useState(false);           // the refresh button's call on its way
  const [postOrder, setPostOrder] = useOrder("mk-order-posts");
  const [reelOrder, setReelOrder] = useOrder("mk-order-reels");
  const { data } = useSales<AnalyticsPage>("marketing-analytics", "/api/marketing/analytics", q, active, visit + again);
  // the days chosen at the top: the last 30 until another span is picked; read from Meta for the brand shown
  const [picked, setPicked] = useState<Span | null>(null);
  const today = data?.today || "";
  const span = picked ?? (today ? presetSpan("30", today) : null);
  const spanQ = new URLSearchParams({ ...(brand !== null ? { brand } : {}), since: span?.since || "", until: span?.until || "" }).toString();
  const canRead = Boolean(active && span && data && data.brand !== null && data.missing
    && (!data.missing.instagram.length || !data.missing.ads.length));
  const got = useSales<PeriodPage>("marketing-analytics-period", "/api/marketing/analytics/period", spanQ, canRead, visit, { quiet: true });
  const p = span && got.data && got.data.since === span.since && got.data.until === span.until ? got.data : null;
  const usual = Boolean(span && span.preset === "30");       // the hourly read is of these same days: shown until Meta answers
  const waiting = Boolean(active && data?.reading && polls < 60);
  useEffect(() => {
    if (!waiting) return;
    const timer = window.setTimeout(() => {
      setPolls((n) => n + 1);
      setAgain((n) => n + 1);
    }, 5000);
    return () => window.clearTimeout(timer);
  }, [waiting, again]);
  useEffect(() => setPolls(0), [brand, visit]);
  const refresh = async () => {
    setAsking(true);
    try {
      const r = await server.post<AnalyticsPage>("/api/marketing/analytics/refresh", data?.brand ? { brand: data.brand } : {}, lang);
      if (!r.refreshed && !r.reading) toast(s.refreshRecent);
      setPolls(0);
      setAgain((n) => n + 1);
    } catch (err) {
      toast(errorText(err));
    } finally {
      setAsking(false);
    }
  };
  const compare = async () => {
    setComparing(true);
    try {
      await server.post<AnalyticsPage>("/api/marketing/analytics/compare", data?.brand ? { brand: data.brand } : {}, lang);
      toast(s.compareAsked);
      setAgain((n) => n + 1);
    } catch (err) {
      toast(errorText(err));
    } finally {
      setComparing(false);
    }
  };
  // a comparison takes the agents some minutes: the page looks for it now and then while it is open
  const beingCompared = Boolean(active && data?.comparison?.working);
  useEffect(() => {
    if (!beingCompared) return;
    const timer = window.setTimeout(() => setAgain((n) => n + 1), 20000);
    return () => window.clearTimeout(timer);
  }, [beingCompared, again]);
  const readable = Boolean(data && data.brand !== null && data.missing
    && (!data.missing.instagram.length || !data.missing.ads.length));
  const reading = asking || Boolean(data?.reading);
  const t = data?.tiles;
  return (
    <div id="marketing-analytics-page" className="sl-page mk-page">
      <p className="page-lead">{s.analyticsLead}</p>
      {data && (
        <div className="toolbar sl-toolbar mk-toolbar">
          <BrandSelect brands={data.brands} value={data.brand} onChange={setBrand} />
          {readable && (
            <button type="button" className="btn small mk-refresh" id="mk-refresh" disabled={reading} aria-busy={reading}
                    title={s.refreshHint} onClick={() => void refresh()}>
              <Icon name="refresh" className={`i sm${reading ? " mk-spin" : ""}`} />{reading ? s.refreshing : s.refresh}
            </button>
          )}
        </div>
      )}
      {!data ? <LoadingPanel /> : (
        <>
          {span && readable && (
            <>
              <SpanBar span={span} today={today} onChange={setPicked} />
              <p className="note mk-span-note" id="mk-span-note" aria-live="polite">
                {p ? fill(s.spanShown, { from: dayMonth(p.since), to: `${dayMonth(p.until)}.${p.until.slice(0, 4)}`, n: p.days,
                                         pfrom: dayMonth(p.previous.since), pto: dayMonth(p.previous.until) })
                  : got.failed ? fill(s.spanFailed, { error: got.error }) : s.spanReading}
                {p && p.errors.length ? ` ${fill(s.spanSome, { error: p.errors[0] })}` : ""}
              </p>
            </>
          )}
          <SyncLine sync={data.sync} />
          {!t && data.brand !== null && data.missing ? (
            <>
              <div className="kpis mk-kpis" id="mk-kpis">
                {[s.kFollowers, s.kNewFollowers, fill(s.kReach, { n: 30 }), fill(s.kViews, { n: 30 }), s.kLikes, s.kReels].map((label, i) => (
                  <Tile key={i} id={`mk-k-${i}`} label={label} value="—" sub="" />
                ))}
              </div>
              {data.missing.instagram.length
                ? <Lacks id="mk-instagram" text={fill(s.igLacks, { fields: lacking(data.missing.instagram, s) })} />
                : data.reading && <p className="note" id="mk-reading">{fill(s.brandReading, { brand: brandName(s, data.brand) })}</p>}
              <ChatsSection chats={data.chats} />
              <AdsPart data={data} ads={p ? p.ads : usual ? undefined : null} days={p?.days} />
            </>
          ) : !t ? <><p className="note">{s.noBrand}</p><ChatsSection chats={data.chats} /></> : (
            <>
              <div className="kpis mk-kpis" id="mk-kpis">
                <Tile id="mk-k-followers" label={s.kFollowers} value={num(t.followers)} sub={t.account} />
                {(() => {
                  // the days chosen: Meta's answer for them, the hourly read of the same 30 days until it comes
                  const now = p?.tiles ?? (usual && !p ? t : null);
                  const was = p?.before;
                  const n = p?.days ?? 30;
                  const vs = (a: number | null | undefined, b: number | null | undefined) =>
                    typeof a === "number" && b ? <Delta now={a} before={b} days={n} s={s} /> : null;
                  const approx = p?.tiles?.reach_approx ? ` (${s.spanReachApprox})` : "";
                  return (
                    <>
                      {/* Meta keeps the followers gained 30 days only: the usual 30 days show the hourly read's */}
                      <Tile id="mk-k-new" label={s.kNewFollowers}
                            value={num(now?.new_followers ?? (usual ? t.new_followers : null))}
                            sub={usual ? s.last30 : p?.tiles && p.tiles.new_followers === null ? s.spanNoFollowers : s.spanOf} />
                      <Tile id="mk-k-reach" label={fill(s.kReach, { n })} value={num(now?.reach)}
                            sub={<>{vs(now?.reach, was?.reach) ?? s.reachSub}{approx}</>} />
                      <Tile id="mk-k-views" label={fill(s.kViews, { n })} value={num(now?.views)}
                            sub={vs(now?.views, was?.views) ?? s.viewsSub} />
                      <Tile id="mk-k-likes" label={s.kLikes} value={num(now?.avg_likes)}
                            sub={vs(now?.avg_likes, was?.avg_likes)
                              ?? fill(typeof now?.engagement_pct === "number" ? s.likesSubEr : s.likesSub,
                                      { n: now?.posts ?? 0, er: now?.engagement_pct ?? 0 })} />
                    </>
                  );
                })()}
                <Tile id="mk-k-reels" label={s.kReels} value={t.reels_watch ? `${t.reels_watch} s` : "—"}
                      sub={t.video_views ? fill(s.videoViewsSub, { n: count(t.video_views), v: t.videos ?? 0 }) : s.reelsSub} />
              </div>
              <ChatsSection chats={data.chats} />
              <div className="grid2">
                <Card title={s.followersGrowth} series={1}>
                  <LineChart id="mk-followers-chart" points={data.followers_days || []} series={1} />
                  {(data.followers_days || []).some((p) => !p.measured) && <p className="note">{s.followersNote}</p>}
                </Card>
                <Card title={s.dailyReach} series={3}>
                  <LineChart id="mk-reach-chart" points={p ? p.reach_days : usual ? data.reach_days || [] : []} series={3} />
                </Card>
              </div>
              <div className="grid2">
                <Card title={s.latestLikes} series={2} id="mk-likes-card"
                      extra={<OrderSeg id="mk-likes-order" value={postOrder} onChange={setPostOrder} s={s} />}>
                  <BarList id="mk-likes" series={2} unit={s.likesUnit} items={postItems(ordered(data.posts || [], postOrder), 24, s)} />
                  {(data.posts || []).some((p) => p.feed === false) && <p className="note">{s.notInFeedNote}</p>}
                </Card>
                <Card title={s.reelsWatch} series={2} id="mk-reels-card"
                      extra={<OrderSeg id="mk-reels-order" value={reelOrder} onChange={setReelOrder} s={s} />}>
                  <div className="mk-bars-scroll">
                    <BarList id="mk-reels" series={2} unit={s.secUnit}
                             items={postItems(ordered((data.reels || []).filter((r) => r.measured !== false), reelOrder), 22, s)} />
                  </div>
                  <p className="note">{t.reels_watch ? fill(s.reelsNote, { n: t.reels, s: t.reels_watch }) : s.reelsNone}</p>
                </Card>
              </div>
              <ReelsTable rows={data.reels || []} />
              <AdsPart data={data} ads={p ? p.ads : usual ? undefined : null} days={p?.days} />
              {data.competition && (
                <CompetitionCards c={data.competition} m={data.comparison} busy={comparing} onCompare={() => void compare()} />
              )}
              <AudienceCards audience={data.audience} followers={t.followers} />
              <Months rows={data.months || []} />
            </>
          )}
        </>
      )}
    </div>
  );
}
