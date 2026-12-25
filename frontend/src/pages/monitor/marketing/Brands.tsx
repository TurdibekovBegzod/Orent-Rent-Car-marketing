/* Marketing → Connections → Brands (agentco/apps/pages/services/brands.py): a card per brand — its Instagram account,
   Facebook page and ad account IDs, its competitors and which token each is read with — and, for those who manage
   settings, a brand added, changed or removed here (kept in the database, its own token sealed; one named in the
   server's .env is changed there). IDs come back (Meta shows them to
   anyone who manages the account); a token never does: only whether it is saved and whose it is. A brand has one
   token, pasted in its dialog: an Instagram token (IGAA…: posts, statistics, Direct) or a Facebook system user token
   (EAA…: ads too). "Check" asks Meta, only reading, whether each id and token
   works and is the brand's own, and what its ads, posts and Direct lack: above the cards for every brand (the last
   check is kept and shown again), on a card for that brand alone, in the dialog for the brand as typed, before it is
   saved. What Meta said of a brand is shown in its own card; with no brand nothing is checked. */
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Icon } from "../../../components/Icon";
import { ApiError } from "../../../lib/api";
import { fill } from "../../../lib/i18n";
import { errorText } from "../bits";
import { DialogError } from "../connections/DialogError";
import { isoTime } from "../connections/SystemCard";
import { useMonitor } from "../context";
import { matches } from "./logic";
import { CheckLine, type ReadinessPage, type ReadyAnswer, type ReadyBrand } from "./Readiness";
import { marketingTexts, type MarketingTexts } from "./texts";
import type { Brand, BrandAnswer, BrandCheckAnswer, BrandsPage, TokenType } from "./types";

/** The last check of every brand, cut to one brand: each part's row of it (by its key; an older check has only the
 *  name). A part that failed as a whole says so on every card. Null: that check did not see this brand. */
function sliceOf(report: ReadinessPage | null, brand: Brand): BrandCheckAnswer | null {
  if (!report?.checked_at) return null;
  const pick = (a: ReadyAnswer | undefined): ReadyAnswer | undefined => a && (a.error ? a
    : { ...a, brands: (a.brands || []).filter((b) => (b.key ? b.key === brand.key : b.brand === brand.name)) });
  const out = { brand: brand.key, accounts: pick(report.accounts), ads: pick(report.ads), posts: pick(report.posts),
    direct: pick(report.direct) };
  return [out.accounts, out.ads, out.posts, out.direct].some((a) => a?.error || a?.brands?.length) ? out : null;
}

export function BrandsSection({ active, visit, manage, onChanged, query, report: tell }: {
  active: boolean;
  visit: number;
  manage: boolean;
  query: string;                            // the page's search: only the brands it matches are shown
  report: (id: string, hit: boolean) => void;
  /** A brand saved or removed: the systems' cards read again (their keys changed). */
  onChanged: () => void;
}) {
  const { lang, server, openModal, toast, f } = useMonitor();
  const m = marketingTexts[lang];
  const [data, setData] = useState<BrandsPage | null>(null);
  const [report, setReport] = useState<ReadinessPage | null>(null);
  const [checking, setChecking] = useState(false);
  const [failed, setFailed] = useState("");
  const loads = useRef(0);

  const load = useCallback(async (): Promise<void> => {
    const mine = ++loads.current;
    try {
      const [found, last] = await Promise.all([
        server.get<BrandsPage>("/api/marketing/brands", lang),
        server.get<ReadinessPage>("/api/marketing/readiness", lang).catch(() => null),   // the last check: Meta is not asked
      ]);
      if (mine !== loads.current) return;
      setData(found);
      setReport(last);
      setFailed("");
    } catch (err) {
      if (mine === loads.current && !(err instanceof ApiError && err.status === 401)) setFailed(errorText(err));
    }
  }, [server, lang]);

  /** Every brand asked of Meta again (reads only); what it said goes to each brand's card. */
  const checkAll = async () => {
    setChecking(true);
    try {
      setReport(await server.post<ReadinessPage>("/api/marketing/readiness/check", {}, lang));
    } catch (err) {
      toast(errorText(err));
    } finally {
      setChecking(false);
    }
  };

  const lastOf = useMemo(() => new Map((data?.brands || []).map((b) => [b.key, sliceOf(report, b)])), [data, report]);
  const seen = [...lastOf.values()].some(Boolean);         // a check older than every brand here says nothing of them

  const all = data?.brands || [];
  const titled = matches(query, [m.brandAdd, "brend brendlar brand brands filial filiallar"]);
  const shown = titled ? all : all.filter((b) => matches(query, [b.name, b.key, b.instagram, b.ig_user_id, b.page_id,
    b.ad_account_id, b.business_id, ...b.competitors]));
  const hit = titled || shown.length > 0;
  useEffect(() => tell("brands", hit), [hit, tell]);

  const reload = useRef(load);
  reload.current = load;
  useEffect(() => {
    if (active) void reload.current();
  }, [active, visit, lang]);

  const changed = useCallback(() => {
    void reload.current();
    onChanged();
  }, [onChanged]);

  const open = (brand: Brand | null) => {
    if (data) openModal(<BrandDialog brand={brand} onSaved={changed} />);
  };

  if (!hit) return null;
  return (
    <section id="brands" className="brands">
      <div className="section-title">{m.brandsTitle}</div>
      <p className="page-lead">{m.brandsLead}</p>
      {failed && <div className="hint-box bad" role="alert"><Icon name="alert" className="i sm" /><span>{failed}</span></div>}
      {data && data.locked > 0 && (
        <div className="hint-box bad" data-brands-locked><Icon name="alert" className="i sm" /><span>{fill(m.brandsLocked, { n: data.locked })}</span></div>
      )}
      {data && (
        <>
          {data.brands.length ? (
            <>
              <div className="ready-bar" data-brands-check>
                <button type="button" className="btn small primary" id="ready-check" disabled={checking} onClick={() => void checkAll()}>
                  <Icon name="refresh" className="i sm" />{checking ? m.readyChecking : data.brands.length > 1 ? m.checkAll : m.readyCheck}
                </button>
                <span className="note">{seen && report?.checked_at ? fill(m.readyAt, { ago: f.ago(isoTime(report.checked_at)) }) : m.readyNever}</span>
              </div>
              <div className="systems conn-grid">
                {shown.map((b) => (
                  /* a new check of every brand shows in place of the card's own, older one */
                  <BrandCard key={`${b.key}|${report?.checked_at || ""}`} brand={b} last={lastOf.get(b.key) || null}
                             manage={manage} onEdit={() => open(b)} onRemoved={changed} />
                ))}
              </div>
            </>
          ) : (
            <p className="note" data-brands-none>{m.brandsNone}</p>
          )}
          {manage && (
            <div className="brands-add">
              <button type="button" className="btn small primary" id="brand-add" onClick={() => open(null)}>
                <Icon name="adduser" className="i sm" />{m.brandAdd}
              </button>
            </div>
          )}
        </>
      )}
    </section>
  );
}

/** What Meta said of one brand, as its main jobs, one under another: can it launch ads (targeting), can it post
 *  (photos, carousels, Reels, Stories), does its Instagram Direct work, are its IDs and tokens in order. Each says yes
 *  or no in one line; "What is missing" opens, under it, only what stops that job and what fixes it (and the
 *  kinds it cannot launch or post); "All checks" shows every line. Nothing opens by itself: the card keeps its size. */
export function BrandCheck({ answer }: { answer: BrandCheckAnswer; foldable?: boolean }) {
  const { lang } = useMonitor();
  const m = marketingTexts[lang];
  const first = (a: ReadyAnswer | undefined) => a?.brands?.[0];
  const failed = [answer.accounts, answer.ads, answer.posts, answer.direct].filter((a) => a?.error);
  const direct = first(answer.direct);
  // a Direct messages campaign runs in Instagram itself (the messages land in its inbox): the AI seller's Direct being
  // connected or not changes nothing for the ad, so the ads' kinds are Meta's alone
  // the competitors are a job of their own (can it see them: Meta's business discovery, as the agents read them), never
  // a fault of the IDs and tokens
  const acc = first(answer.accounts);
  const rival = acc?.checks.find((c) => c.id === "competitors");
  const accounts = acc && { ...acc, checks: acc.checks.filter((c) => c.id !== "competitors"),
    missing: (acc.missing || []).filter((x) => x !== "competitors") };
  if (accounts) accounts.ready = accounts.missing.length === 0 && acc?.ready !== undefined && (acc.ready || (acc.missing || []).every((x) => x === "competitors"));
  const rivals: ReadyBrand | undefined = acc && (rival
    ? { brand: acc.brand, ready: rival.ok === true, missing: rival.ok === false ? ["competitors"] : [], checks: [rival] }
    : { brand: acc.brand, ready: false, missing: [], checks: [] });
  const tasks = ([["ads", first(answer.ads), m.adsChecks, m.goalNames], ["posts", first(answer.posts), m.postChecks, m.formatNames],
    ["competitors", rivals, m.accountChecks, undefined], ["direct", direct, m.directChecks, undefined],
    ["accounts", accounts, m.accountChecks, undefined]] as const).filter(([, b]) => b);
  return (
    <div className="brand-check" data-brand-check>
      {failed.map((a, i) => (
        <div key={i} className="hint-box bad"><Icon name="alert" className="i sm" /><span>{fill(m.readyFailed, { why: a?.error || "" })}</span></div>
      ))}
      {answer.ads?.mode === "mock" && (                        /* each system named for itself: ads, or Instagram */
        <div className="hint-box" data-demo="ads"><Icon name="alert" className="i sm" /><span>{m.readyDemoAds}</span></div>
      )}
      {[answer.accounts, answer.posts, answer.direct].some((a) => a?.mode === "mock") && (
        <div className="hint-box" data-demo="instagram"><Icon name="alert" className="i sm" /><span>{m.readyDemoPosts}</span></div>
      )}
      <ul className="brand-tasks">
        {tasks.map(([id, b, texts, names]) => <Task key={id} id={id} b={b as ReadyBrand} texts={texts} names={names} m={m} />)}
      </ul>
    </div>
  );
}

/** One main job of the brand: yes or no in one line, and under it, on request, what is missing. */
function Task({ id, b, texts, names, m }: {
  id: "ads" | "posts" | "competitors" | "direct" | "accounts"; b: ReadyBrand; texts: Record<string, [string, string]>;
  names: Record<string, string> | undefined; m: MarketingTexts;
}) {
  const [open, setOpen] = useState(false);
  const [all, setAll] = useState(false);
  const needs = { ads: m.adsNeeds, posts: m.postNeeds, competitors: m.accountNeeds, direct: m.directNeeds, accounts: m.accountNeeds }[id];
  // a kind that cannot run: only what stops it alone, said as what to do (what stops every kind is under "Missing"
  // already, and a check's own label would read as if it held)
  const shared = new Set(b.missing || []);
  const kindWhy = (why: string[]) => {
    const own = why.filter((w) => !shared.has(w));
    return own.length ? own.map((w) => needs?.[w] || (texts[w] || [w])[0]).join(" · ") : m.taskKindsAbove;
  };
  const lacking = b.checks.filter((c) => c.ok === false);
  const unknown = b.checks.filter((c) => c.ok === null);
  const kinds = Object.entries(b.goals || {});
  const can = kinds.filter(([, g]) => g.ok === true).map(([k]) => (names || {})[k] || k);
  const cannot = kinds.filter(([, g]) => g.ok === false);
  const rival = id === "competitors" ? b.checks[0] : undefined;      // the competitors: who it sees, who it does not
  const seen = Array.isArray(rival?.found) ? (rival?.found as string[]) : [];
  const state = id === "competitors"
    ? !rival ? "none" : rival.ok === true ? "ok" : rival.ok === false ? (seen.length ? "part" : "bad") : "unk"
    : b.ready ? (cannot.length ? "part" : "ok") : (b.missing || []).length ? "bad" : "unk";
  const head = m.tasks[id][state === "part" && !m.tasks[id].part ? "ok" : state] || m.tasks[id].ok;
  const via = typeof rival?.via === "string" && rival.via ? fill(m.taskVia, { via: rival.via }) : "";
  const sub = id === "competitors"
    ? seen.length ? fill(m.taskSees, { who: seen.map((u) => `@${u}`).join(", ") }) + via : state === "none" ? m.taskNoneHint : ""
    : b.ready && kinds.length ? fill(m.taskCan, { kinds: can.join(", ") || "—" }) : "";
  // a job that is ready has nothing missing: only its full list, on request (a line that is not known and stops
  // nothing, a public link for files made here say, is no reason to say "missing")
  const open_ = state !== "ok" && state !== "none" && lacking.length + unknown.length + cannot.length > 0;
  return (
    <li className={`task ${state}`} data-task={id}>
      <div className="task-head">
        <Icon name={state === "ok" ? "check" : "alert"} className="i" />
        <div className="task-say"><b>{head}</b>{sub && <small>{sub}</small>}</div>
        {state !== "none" && (
          <button type="button" className="btn small" data-task-toggle aria-expanded={open} onClick={() => setOpen((o) => !o)}>
            {open ? m.taskHide : open_ ? m.taskWhat : m.taskAll}<Icon name={open ? "up" : "down"} className="i sm" />
          </button>
        )}
      </div>
      {open && (
        <div className="task-body" data-task-body>
          {open_ && lacking.length > 0 && <p className="task-lead">{m.taskMissing}</p>}
          {open_ && lacking.length > 0 && <ul className="ready-list">{lacking.map((c) => <CheckLine key={c.id} c={c} texts={texts} m={m} problem needs={needs} />)}</ul>}
          {open_ && cannot.length > 0 && <p className="task-lead">{m.taskKindsNot}</p>}
          {open_ && cannot.length > 0 && (
            <ul className="ready-list">
              {cannot.map(([k, g]) => (
                <li key={k} className="no" data-kind={k}>
                  <Icon name="alert" className="i sm" />
                  <span>{(names || {})[k] || k}<small>{kindWhy(g.why)}</small></span>
                </li>
              ))}
            </ul>
          )}
          {open_ && unknown.length > 0 && <p className="task-lead">{m.taskUnknown}</p>}
          {open_ && unknown.length > 0 && <ul className="ready-list">{unknown.map((c) => <CheckLine key={c.id} c={c} texts={texts} m={m} />)}</ul>}
          {open_ && (
            <button type="button" className="btn small" data-task-all aria-expanded={all} onClick={() => setAll((a) => !a)}>
              {all ? m.taskAllHide : m.taskAll}
            </button>
          )}
          {(all || !open_) && <ul className="ready-list">{b.checks.map((c) => <CheckLine key={c.id} c={c} texts={texts} m={m} />)}</ul>}
        </div>
      )}
    </li>
  );
}

function tokenLabel(t: Brand["token"], m: MarketingTexts): string {
  return `${t.type === "instagram" ? m.tokInstagram : m.tokSystem} · ${t.set ? m.tokenSaved : m.tokenMissing}`;
}

function BrandCard({ brand, last, manage, onEdit, onRemoved }: {
  brand: Brand;
  /** What the last check of every brand said of this one (null: not checked since it was added). */
  last: BrandCheckAnswer | null;
  manage: boolean;
  onEdit: () => void;
  onRemoved: () => void;
}) {
  const { lang, server, toast } = useMonitor();
  const m = marketingTexts[lang];
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [checking, setChecking] = useState(false);
  const [checked, setChecked] = useState<BrandCheckAnswer | null>(null);
  // which IDs are filled in (never the numbers themselves): ✓ given, ✗ not filled; Business is optional
  const ids: [string, string, boolean][] = [[m.chipIg, brand.ig_user_id, true], [m.chipPage, brand.page_id, true],
    [m.chipAds, brand.ad_account_id, true], [m.chipBusiness, brand.business_id || "", false]];
  const ok = Boolean(brand.ig_user_id || brand.ad_account_id) && brand.token.set;

  const remove = async () => {
    setBusy(true);
    setError("");
    try {
      const done = await server.post<BrandAnswer>("/api/marketing/brands/remove", { key: brand.key }, lang);
      toast(fill(m.brandRemoved, { name: done.name }) + (done.restarted ? m.restarted : m.restartNeeded));
      onRemoved();
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  };

  const check = async () => {
    setChecking(true);
    setError("");
    try {
      setChecked(await server.post<BrandCheckAnswer>("/api/marketing/brands/check", { brand: brand.key }, lang));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setChecking(false);
    }
  };

  return (
    <article className={`sys st-${ok ? "real" : "keys"}`} data-brand-key={brand.key}>
      <header>
        <span className="sys-ico"><Icon name="camera" /></span>
        <div className="sys-name"><b>{brand.name}</b><small>{brand.instagram ? `@${brand.instagram}` : brand.key}</small></div>
      </header>
      <div className="sys-body">
        <div className="keys">
          {ids.map(([label, value, needed]) => (
            <span key={label} className={`key ${value ? "ok" : needed ? "no" : "unset"}`} data-id-of={label}>
              <Icon name={value ? "check" : "close"} className="i sm" />{value ? label : `${label} · ${m.brandsNoneIds}`}
            </span>
          ))}
        </div>
        <div className="keys">
          <span className={`key ${brand.token.set ? "ok" : "no"}`} data-token={brand.token.type}>
            <Icon name={brand.token.set ? "shield" : "alert"} className="i sm" />{tokenLabel(brand.token, m)}
          </span>
        </div>
        {brand.seller_ai === false && <div className="note" data-seller-off>{m.sellerOff}</div>}
        {brand.competitors.length > 0 && (
          <div className="note" data-rivals>
            {fill(m.rivalsCount, { n: brand.competitors.length })}: {brand.competitors.map((u) => `@${u}`).join(", ")}
          </div>
        )}
        {/* the buttons under the brand's lines, above its check: opening the check's details never moves them */}
        <div className="sys-actions brand-actions">
          <button type="button" className="btn small" data-brand-check-run disabled={checking} onClick={() => void check()}>
            <Icon name="refresh" className="i sm" />{checking ? m.brandChecking : m.brandCheck}
          </button>
        {manage && (
          <>
            <button type="button" className="btn small primary" data-brand-edit onClick={onEdit} disabled={busy}>
              <Icon name="key" className="i sm" />{m.brandEdit}
            </button>
            {asking ? (
              <>
                <button type="button" className="btn small danger" disabled={busy} onClick={() => void remove()}>{m.brandRemoveSure}</button>
                <button type="button" className="btn small" disabled={busy} onClick={() => setAsking(false)}>{m.brandKeep}</button>
              </>
            ) : (
              <button type="button" className="btn small" data-brand-remove onClick={() => setAsking(true)}>
                <Icon name="trash" className="i sm" />{m.brandRemove}
              </button>
            )}
          </>
        )}
        </div>
        {error && <div className="hint-box bad" role="alert"><Icon name="alert" className="i sm" /><span>{error}</span></div>}
        {asking && <div className="hint-box"><Icon name="alert" className="i sm" /><span>{fill(m.brandRemoveAsk, { name: brand.name })}</span></div>}
        {(checked || last) && <BrandCheck answer={(checked || last) as BrandCheckAnswer} foldable />}
      </div>
    </article>
  );
}

/** The brand's one token, pasted here: an Instagram token (IGAA…: posts, statistics, Direct; not ads) or a Facebook
 *  system user token (EAA…: everything, ads too). A saved one is never shown: left empty, it stays. */
function TokenInput({ type, onType, value, onValue, saved }: {
  type: TokenType;
  onType: (t: TokenType) => void;
  value: string;
  onValue: (v: string) => void;
  /** This type's token is saved already. */
  saved: boolean;
}) {
  const { lang } = useMonitor();
  const m = marketingTexts[lang];
  const [shown, setShown] = useState(false);
  return (
    <div className="field-row">
      <label htmlFor="brand-token-type">{m.fToken}</label>
      <select className="input" id="brand-token-type" value={type} onChange={(e) => onType(e.target.value as TokenType)}>
        <option value="instagram">{m.tokInstagramLong}</option>
        <option value="system">{m.tokSystemLong}</option>
      </select>
      <span className="input-wrap">
        <Icon name="shield" />
        <input className="input" id="brand-token" type={shown ? "text" : "password"} value={value} autoComplete="new-password"
               spellCheck={false} autoCapitalize="off" aria-label={m.fToken}
               placeholder={saved ? m.tokPasteSet : type === "instagram" ? "IGAA…" : "EAA…"}
               onChange={(e) => onValue(e.target.value)} />
        <button type="button" className={shown ? "reveal on" : "reveal"} aria-label="show" onClick={() => setShown((v) => !v)}>
          <Icon name="eye" className="i sm" />
        </button>
      </span>
      <small className="hint">{type === "instagram" ? m.tokWhereInstagram : m.tokWhereSystem}</small>
    </div>
  );
}

export function BrandDialog({ brand, onSaved }: { brand: Brand | null; onSaved: () => void }) {
  const { lang, server, toast, closeModal } = useMonitor();
  const m = marketingTexts[lang];
  const [form, setForm] = useState({
    name: brand?.name || "", instagram: brand?.instagram || "", ig_user_id: brand?.ig_user_id || "",
    page_id: brand?.page_id || "", ad_account_id: brand?.ad_account_id || "", business_id: brand?.business_id || "",
    competitors: (brand?.competitors || []).join(", "),
  });
  const [sellerAi, setSellerAi] = useState(brand ? brand.seller_ai !== false : true);
  const [tokenType, setTokenType] = useState<TokenType>(brand?.token.type || "system");
  const [tokenValue, setTokenValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [checked, setChecked] = useState<BrandCheckAnswer | null>(null);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; };
  }, []);

  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm((old) => ({ ...old, [k]: e.target.value }));
  const renamed = Boolean(brand) && form.name.trim() !== brand?.name;

  const typed = () => ({ was: brand?.key || "", ...form, seller_ai: sellerAi,
                          token: { type: tokenType, ...(tokenValue.trim() ? { value: tokenValue.trim() } : {}) } });

  /** The brand as typed, checked with Meta before it is saved: nothing is written. */
  async function tryIt() {
    setBusy(true);
    setError(null);
    try {
      const answer = await server.post<BrandCheckAnswer>("/api/marketing/brands/try", typed(), lang);
      if (alive.current) setChecked(answer);
    } catch (err) {
      if (alive.current) setError(errorText(err));
    } finally {
      if (alive.current) setBusy(false);
    }
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const done = await server.post<BrandAnswer>("/api/marketing/brands/save", typed(), lang);
      if (alive.current) closeModal();
      toast(fill(m.brandSaved, { name: done.name }) + (done.restarted ? m.restarted : m.restartNeeded));
      onSaved();
    } catch (err) {
      if (alive.current) setError(errorText(err));
    } finally {
      if (alive.current) setBusy(false);
    }
  }

  const field = (k: keyof typeof form, label: string, where: string, example = "") => (
    <label className="field-row" htmlFor={`brand-${k}`}>
      <span>{label}</span>
      <input className="input" id={`brand-${k}`} value={form[k]} onChange={set(k)} spellCheck={false} autoComplete="off"
             autoCapitalize="off" placeholder={example} inputMode={k.endsWith("_id") ? "numeric" : undefined} />
      {where && <small className="hint">{where}</small>}
    </label>
  );

  return (
    <>
      <h3>{brand ? fill(m.brandEditTitle, { name: brand.name }) : m.brandAddTitle}</h3>
      <p className="lead">{m.brandFormLead}</p>
      <DialogError error={error} />
      <form onSubmit={submit} id="brand-form">
        {field("name", m.fName, renamed ? m.fNameChange : m.fNameHint, "Aurora")}
        {field("instagram", m.fInstagram, "", "brand_official")}
        {field("ig_user_id", m.fIgUserId, m.fIgUserIdWhere, "17841400000000000")}
        {field("page_id", m.fPageId, m.fPageIdWhere, "100000000000000")}
        {field("ad_account_id", m.fAdAccount, m.fAdAccountWhere, "act_1000000000000")}
        {field("business_id", m.fBusinessId, m.fBusinessIdWhere)}
        {field("competitors", m.fCompetitors, m.fCompetitorsHint, "rival_one, rival.two")}
        <label className="field-row" htmlFor="brand-seller-ai">
          <span>{m.fSellerAi}</span>
          <span>
            <input type="checkbox" id="brand-seller-ai" checked={sellerAi} onChange={(e) => setSellerAi(e.target.checked)} />{" "}
            {sellerAi ? m.fSellerAiOn : m.fSellerAiOff}
          </span>
          <small className="hint">{m.fSellerAiHint}</small>
        </label>
        <TokenInput type={tokenType} onType={setTokenType} value={tokenValue} onValue={setTokenValue}
                    saved={Boolean(brand?.token.set && brand.token.type === tokenType)} />
        {tokenType === "instagram" && form.ad_account_id.trim() && (
          <div className="hint-box" data-token-no-ads><Icon name="alert" className="i sm" /><span>{m.tokInstagramNoAds}</span></div>
        )}
        {checked && <BrandCheck answer={checked} />}
        <div className="actions">
          <button type="button" className="btn" onClick={closeModal}>{m.brandKeep}</button>
          <button type="button" className="btn" id="brand-try" disabled={busy || !form.name.trim()} onClick={() => void tryIt()}>
            <Icon name="refresh" className="i sm" />{busy && !checked ? m.brandChecking : m.brandCheck}
          </button>
          <button type="submit" className="btn primary" disabled={busy || !form.name.trim()}>{busy ? m.brandSaving : m.brandSave}</button>
        </div>
      </form>
    </>
  );
}
