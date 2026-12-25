/* Marketing → Guide (#marketing-guide, marketing.view; changes: seller.manage): the seller's guide as rules by topic
   (docs/seller-guide.md → The page). Each rule is one file of the guide: its title, one line of what it is about, a
   switch (off: kept here, not given to the seller) and a menu (change, delete). A rule clicked unfolds in its own
   place in the list (the owner, 2026-12-12: no dialog squeezed over the page): its title and its text, in a box as
   tall as the text, to read and change; Save or Fold folds it back into its line. "Add a rule" opens a dialog with one
   box: the person writes the rule, the server names its topic from its own words. A Word, PDF, Excel or text file
   chosen in the dialog is only read by the server: its text lands in the box, to be looked over and saved like any
   other. Nothing is saved until Save.
   How the seller is given the guide (whole, the rules that fit, or a list it reads from) is not chosen on the
   page (the owner, 2026-12-08): it is the package's setting, or `.guide.json` through the settings API. No character
   counts are shown (the owner, 2026-12-07). */
import { useCallback, useEffect, useRef, useState } from "react";
import { Icon } from "../../../components/Icon";
import { ApiError } from "../../../lib/api";
import { fill } from "../../../lib/i18n";
import { errorText, LoadingPanel } from "../bits";
import { useMonitor, type ViewProps } from "../context";
import { ConfirmDialog, ModalError } from "../Modal";
import { guideTexts } from "./texts";

export interface GuideSection {
  name: string;
  title: string;
  about: string;                 // one line under the title: what the rule is about
  on: boolean;                   // off: kept on the page, not given to the seller
  chars: number;
  problem: string;
  text_file: boolean;
  changed: number;
  always: boolean;               // goes with every message (in "ondemand": only the marked ones)
}

export type GuideMode = "full" | "rag" | "ondemand";

export interface GuidePage {
  on: boolean;
  sections: GuideSection[];
  chars: number;
  max_chars: number;
  whole: boolean;
  max_text: number;
  max_rules: number;
  types: string[];
  mode: GuideMode;
  given: number;                 // characters that go with every message
}

interface Rule {
  name: string;                  // "" for a rule not saved yet
  title: string;
  text: string;
  type: string;                  // the file's type when it is not plain text ("docx")
}

/** The rule unfolded in its place in the list: what is typed, and what it was when it was opened. */
interface Opened {
  name: string;
  title: string;
  text: string;
  was: { title: string; text: string };
  type: string;
}

/** How many lines the box of an unfolded rule shows: as many as its text takes (a long line counts for the lines it
 *  wraps into), so a long rule stretches down and a short one stays short. */
export function rowsFor(text: string): number {
  const lines = text.split("\n").reduce((n, line) => n + Math.max(1, Math.ceil(line.length / 110)), 0);
  return Math.min(60, Math.max(4, lines + 1));
}

const FILE_MB = 10;                                   // the server reads files up to 10 MB (guide.py MAX_FILE)
const typeOf = (name: string) => (name.includes(".") ? name.split(".").pop()!.toLowerCase() : "");

/** The dialog of one rule: a new one (one box, the topic named by the server) or a saved one (its title too). */
function RuleDialog({ rule, page, manage, saved }: {
  rule: Rule;
  page: GuidePage;
  manage: boolean;
  saved: (page: GuidePage) => void;
}) {
  const { lang, server, toast, closeModal } = useMonitor();
  const g = guideTexts[lang];
  const [title, setTitle] = useState(rule.title);
  const [text, setText] = useState(rule.text);
  const [busy, setBusy] = useState("");                    // "save" | "upload:<name>"
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const picker = useRef<HTMLInputElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const added = !rule.name;
  const changed = text.trim() !== rule.text.trim() || title.trim() !== rule.title;

  useEffect(() => {
    box.current?.focus();
  }, []);

  async function upload(file: File) {
    if (file.size > FILE_MB * 2 ** 20) {
      setError(fill(g.tooBig, { mb: FILE_MB }));
      return;
    }
    setBusy(`upload:${file.name}`);
    setError(null);
    try {
      const got = await server.upload<{ title: string; text: string; cut: boolean }>(
        `/api/marketing/guide/extract?lang=${lang}&name=${encodeURIComponent(file.name)}`, file);
      setText(got.text);
      if (!title) setTitle(got.title);
      setNote(got.cut ? `${g.uploaded} ${g.cut}` : g.uploaded);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy("");
    }
  }

  async function save() {
    if (busy || !text.trim()) return;
    setBusy("save");
    setError(null);
    try {
      const done = await server.post<GuidePage & { name: string }>("/api/marketing/guide/save",
        { name: rule.name, title: title.trim(), text }, lang);
      saved(done);
      closeModal();
      toast(g.saved);
    } catch (err) {
      setError(errorText(err));
      setBusy("");
    }
  }

  const uploading = busy.startsWith("upload:") ? busy.slice(7) : "";
  return (
    <div className="rule-dialog">
      <h3>{g.dialogTitle}</h3>
      <ModalError text={error} />
      <form onSubmit={(e) => { e.preventDefault(); void save(); }}>
        {(!added || title) && (
          <label className="field-row" htmlFor="guide-title">
            <span>{g.title}</span>
            <input className="input" id="guide-title" value={title} maxLength={80} readOnly={!manage}
                   onChange={(e) => setTitle(e.target.value)} />
          </label>
        )}
        {note && <p className="guide-note ok">{note}</p>}
        {rule.type && <p className="guide-note">{fill(g.fromFile, { type: rule.type.toUpperCase() })}</p>}
        {!manage && <p className="guide-note">{g.readOnly}</p>}
        <div className="rule-box">
          <textarea className="input guide-text" id="guide-text" ref={box} value={text} readOnly={!manage}
                    aria-label={g.text} placeholder={g.placeholder} maxLength={page.max_text} spellCheck={false}
                    onChange={(e) => setText(e.target.value)} />
          {manage && (
            <button type="button" className="btn small rule-upload" id="guide-upload" disabled={!!uploading}
                    title={g.upload} aria-label={g.upload} onClick={() => picker.current?.click()}>
              <Icon name="upload" className="i sm" />
            </button>
          )}
          <input type="file" id="guide-file" hidden ref={picker} accept={page.types.map((t) => `.${t}`).join(",")}
                 onChange={(e) => {
                   const file = e.target.files?.[0];
                   e.target.value = "";
                   if (file) void upload(file);
                 }} />
        </div>
        {uploading && <p className="guide-note"><span className="typing"><i /><i /><i /></span> {fill(g.uploading, { name: uploading })}</p>}
        {added && manage && (
          <div className="rule-examples">
            <span>{g.examples}</span>
            {g.exampleList.map((x) => (
              <button type="button" key={x} className="rule-example" onClick={() => { setText(x); box.current?.focus(); }}>{x}</button>
            ))}
          </div>
        )}
        <div className="actions">
          <button type="button" className="btn" id="guide-cancel" onClick={closeModal}>{g.cancel}</button>
          {manage && (
            <button type="submit" className="btn primary" id="guide-save" disabled={busy === "save" || !text.trim() || !changed}>
              {busy === "save" ? g.saving : g.save}
            </button>
          )}
        </div>
      </form>
    </div>
  );
}

export function GuideView({ active, visit }: ViewProps) {
  const { lang, server, can, toast, problem, openModal, closeModal } = useMonitor();
  const g = guideTexts[lang];
  const manage = can("seller.manage");
  const [page, setPage] = useState<GuidePage | null>(null);
  const [busy, setBusy] = useState("");                    // "open" | "save" | "status:<name>"
  const [menu, setMenu] = useState("");                    // the rule whose menu is open
  const [opened, setOpened] = useState<Opened | null>(null);   // the rule unfolded in its place
  const [error, setError] = useState("");
  const loads = useRef(0);

  const dirty = !!opened && (opened.title.trim() !== opened.was.title || opened.text.trim() !== opened.was.text.trim());

  const load = useCallback(async () => {
    const mine = ++loads.current;
    try {
      const got = await server.get<GuidePage>("/api/marketing/guide", lang);
      if (mine !== loads.current) return;
      setPage(got);
      problem("marketing-guide", null);
    } catch (err) {
      if (mine !== loads.current) return;
      if (!(err instanceof ApiError && err.status === 401)) problem("marketing-guide", err);
    }
  }, [server, lang, problem]);

  const reload = useRef(load);
  reload.current = load;
  useEffect(() => {
    if (active) void reload.current();
  }, [active, visit, lang]);

  useEffect(() => {                                        // a menu closes with a click anywhere else, or Escape
    if (!menu) return;
    const shut = (e: Event) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !(e.target as HTMLElement).closest?.(".rule-more")) setMenu("");
    };
    document.addEventListener("click", shut);
    document.addEventListener("keydown", shut);
    return () => {
      document.removeEventListener("click", shut);
      document.removeEventListener("keydown", shut);
    };
  }, [menu]);

  /** The dialog of a new rule (a saved one is changed in its own place in the list). */
  function dialog(rule: Rule) {
    if (!page) return;
    openModal(<RuleDialog rule={rule} page={page} manage={manage} saved={setPage} />);
  }

  /** Do `go` now, or after the person agrees to drop the unfolded rule's unsaved changes. */
  function leaving(go: () => void) {
    if (!dirty) return go();
    openModal(<ConfirmDialog title={g.leaveTitle} lead={g.leaveLead} go={g.leave} tone="danger"
                             action={() => { closeModal(); go(); }} />);
  }

  /** A rule unfolds in its place (its text to read and change); the one unfolded folds back. */
  function toggle(name: string) {
    setMenu("");
    if (opened?.name === name) return leaving(() => setOpened(null));
    leaving(() => void unfold(name));
  }

  async function unfold(name: string) {
    setBusy("open");
    setError("");
    try {
      const s = await server.get<{ name: string; title: string; text: string; text_file: boolean }>(
        `/api/marketing/guide/section?name=${encodeURIComponent(name)}`, lang);
      setOpened({ name: s.name, title: s.title, text: s.text, was: { title: s.title, text: s.text },
                  type: s.text_file ? "" : typeOf(s.name) });
    } catch (err) {
      toast(errorText(err));
    } finally {
      setBusy("");
    }
  }

  /** The unfolded rule saved; it folds back into its line. */
  async function save() {
    if (!opened || busy) return;
    setBusy("save");
    setError("");
    try {
      setPage(await server.post<GuidePage>("/api/marketing/guide/save",
        { name: opened.name, title: opened.title.trim(), text: opened.text }, lang));
      setOpened(null);
      toast(g.saved);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy("");
    }
  }

  /** A rule switched off or on: saved at once. */
  async function status(name: string, on: boolean) {
    if (busy) return;
    setBusy(`status:${name}`);
    try {
      setPage(await server.post<GuidePage>("/api/marketing/guide/status", { name, on }, lang));
    } catch (err) {
      toast(errorText(err));
    } finally {
      setBusy("");
    }
  }

  function remove(section: { name: string; title: string }) {
    setMenu("");
    openModal(<ConfirmDialog title={fill(g.removeTitle, { name: section.title })} lead={g.removeLead} go={g.remove}
                             tone="danger" action={async () => {
                               const done = await server.post<GuidePage>("/api/marketing/guide/remove", { name: section.name }, lang);
                               setPage(done);
                               setOpened((o) => (o && o.name === section.name ? null : o));
                               closeModal();
                               toast(g.removed);
                             }} />);
  }

  if (!page) return <div id="marketing-guide-page"><LoadingPanel /></div>;
  const full = page.sections.length >= page.max_rules;

  return (
    <div id="marketing-guide-page">
      <div className="rules-head">
        <div>
          <h2>{g.heading}</h2>
          <p className="page-lead">{fill(g.lead, { max: page.max_rules })}</p>
        </div>
        {manage && (
          <button type="button" className="btn primary rules-add" id="guide-add" disabled={full}
                  onClick={() => dialog({ name: "", title: "", text: "", type: "" })}>
            {g.add}
          </button>
        )}
      </div>
      {!page.on && <p className="guide-note warn">{g.off}</p>}
      <section className="rules">
        <div className="rules-cols">
          <span>{g.rule}</span>
          <span>{g.status}</span>
        </div>
        {!page.sections.length && <p className="lead rules-none" id="guide-pick">{g.none}</p>}
        <ul>
          {page.sections.map((s) => {
            const unfolded = opened?.name === s.name ? opened : null;
            return (
            <li key={s.name} className={["rule", !s.on && "off", unfolded && "open"].filter(Boolean).join(" ")} data-rule={s.name}>
              <button type="button" className="rule-main" data-section={s.name} disabled={busy === "open"}
                      aria-expanded={!!unfolded} onClick={() => toggle(s.name)}>
                <Icon name="right" className="i sm rule-caret" />
                <span className="rule-words">
                  <b>{s.title}</b>
                  <small>
                    {s.problem ? <span className="bad-text">{g.problem}</span> : s.about}
                    {!s.text_file && <> · {typeOf(s.name).toUpperCase()}</>}
                  </small>
                </span>
              </button>
              <label className="switch" title={s.on ? g.isOn : g.isOff}>
                <input type="checkbox" data-status={s.name} checked={s.on} disabled={!manage || busy === `status:${s.name}`}
                       aria-label={`${s.title}: ${s.on ? g.isOn : g.isOff}`}
                       onChange={(e) => void status(s.name, e.target.checked)} />
                <span />
              </label>
              <div className="rule-more">
                <button type="button" className="rule-dots" data-more={s.name} aria-haspopup="menu"
                        aria-expanded={menu === s.name} aria-label={g.more}
                        onClick={() => setMenu(menu === s.name ? "" : s.name)}>
                  <i /><i /><i />
                </button>
                {menu === s.name && (
                  <div className="menu rule-menu" role="menu">
                    <button type="button" role="menuitem" data-edit={s.name}
                            onClick={() => (unfolded ? setMenu("") : toggle(s.name))}>
                      <Icon name="doc" className="i sm" /> {manage ? g.edit : g.read}
                    </button>
                    {manage && (
                      <button type="button" role="menuitem" className="danger" data-remove={s.name}
                              onClick={() => remove({ name: s.name, title: s.title })}>
                        <Icon name="trash" className="i sm" /> {g.remove}
                      </button>
                    )}
                  </div>
                )}
              </div>
              {unfolded && (
                <form className="rule-panel mo-fade" data-panel={s.name} onSubmit={(e) => { e.preventDefault(); void save(); }}>
                  {error && <p className="bad-text" id="guide-error" role="alert">{error}</p>}
                  {unfolded.type && <p className="guide-note">{fill(g.fromFile, { type: unfolded.type.toUpperCase() })}</p>}
                  {!manage && <p className="guide-note">{g.readOnly}</p>}
                  <label className="field-row" htmlFor="guide-title">
                    <span>{g.title}</span>
                    <input className="input" id="guide-title" value={unfolded.title} maxLength={80} readOnly={!manage}
                           onChange={(e) => setOpened({ ...unfolded, title: e.target.value })} />
                  </label>
                  <textarea className="input guide-text" id="guide-text" value={unfolded.text} readOnly={!manage}
                            aria-label={g.text} rows={rowsFor(unfolded.text)} maxLength={page.max_text} spellCheck={false}
                            onChange={(e) => setOpened({ ...unfolded, text: e.target.value })} />
                  <div className="rule-panel-actions">
                    {manage && (
                      <button type="submit" className="btn primary" id="guide-save"
                              disabled={busy === "save" || !dirty || !unfolded.title.trim() || !unfolded.text.trim()}>
                        {busy === "save" ? g.saving : g.save}
                      </button>
                    )}
                    <button type="button" className="btn" id="guide-fold" onClick={() => toggle(s.name)}>{g.fold}</button>
                  </div>
                </form>
              )}
            </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}
