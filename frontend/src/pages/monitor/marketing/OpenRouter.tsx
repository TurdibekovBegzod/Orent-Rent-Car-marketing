/* Marketing → Connections → OpenRouter (backend/marketing/openrouter.py): the AI the Telegram bot's agent answers with.
   Its API key, the model and the agent's instructions are entered here and kept encrypted in the database, not in
   .env. The key never comes back to the page: only whether it is saved, and what OpenRouter says of it. */
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Icon } from "../../../components/Icon";
import { ApiError } from "../../../lib/api";
import { fill } from "../../../lib/i18n";
import { errorText } from "../bits";
import { DialogError } from "../connections/DialogError";
import { isoTime } from "../connections/SystemCard";
import { useMonitor } from "../context";
import { matches } from "./logic";
import { marketingTexts } from "./texts";

/** GET /api/marketing/openrouter, and the answer of …/save, …/check and …/remove. */
export interface OpenRouterPage {
  set: boolean;
  locked: boolean;                          // saved, but it does not open (FIELD_ENCRYPTION_KEY changed)
  model: string;
  instructions: string;
  default_instructions: string;
  key: null | { label: string; limit: number | null; limit_remaining: number | null; usage: number | null;
                usage_monthly: number | null; free: boolean };
  ok: boolean;
  error: string;
  checked_at: string;
}

interface OrModel { id: string; name: string; prompt: string; completion: string }

const usd = (n: number | null | undefined) => (n == null ? "—" : `$${n.toFixed(n > 0 && n < 0.01 ? 4 : 2)}`);
const perMillion = (p: string) => (p && Number(p) >= 0 ? `$${(Number(p) * 1e6).toFixed(2)}` : "—");

export function OpenRouterSection({ active, visit, manage, query, report }: {
  active: boolean; visit: number; manage: boolean;
  query: string;                            // the page's search: the card hides when it does not match
  report: (id: string, hit: boolean) => void;
}) {
  const { lang, server, toast, openModal, f } = useMonitor();
  const m = marketingTexts[lang];
  const [data, setData] = useState<OpenRouterPage | null>(null);
  const [failed, setFailed] = useState("");
  const [busy, setBusy] = useState<"" | "check" | "remove">("");
  const [asking, setAsking] = useState(false);

  const load = useCallback(async (): Promise<void> => {
    try {
      setData(await server.get<OpenRouterPage>("/api/marketing/openrouter", lang));
      setFailed("");
    } catch (err) {
      if (!(err instanceof ApiError && err.status === 401)) setFailed(errorText(err));
    }
  }, [server, lang]);
  const reload = useRef(load);
  reload.current = load;
  useEffect(() => {
    if (active) void reload.current();
  }, [active, visit, lang]);

  const run = async (what: "check" | "remove") => {
    setBusy(what);
    try {
      setData(await server.post<OpenRouterPage>(`/api/marketing/openrouter/${what}`, {}, lang));
      if (what === "remove") {
        setAsking(false);
        toast(m.orRemoved);
      }
    } catch (err) {
      toast(errorText(err));
    } finally {
      setBusy("");
    }
  };

  const edit = () => {
    if (data) openModal(<OpenRouterDialog page={data} onSaved={setData} />, { wide: true });
  };

  const hit = matches(query, [m.orTitle, data?.model, data?.key?.label, "openrouter ai agent llm model kalit key"]);
  useEffect(() => report("openrouter", hit), [hit, report]);
  if (!hit) return null;
  if (!data) {
    return failed ? <div className="hint-box bad" role="alert"><Icon name="alert" className="i sm" /><span>{failed}</span></div> : null;
  }
  const key = data.key;
  const state = !data.set ? "keys" : data.ok ? "real" : "demo";
  return (
        <article id="openrouter" className={`sys conn-card st-${state}`} data-openrouter>
          <header>
            <span className="sys-ico"><Icon name="memory" /></span>
            <div className="sys-name">
              <b>{m.orTitle}</b>
              <small>{data.set ? data.model : m.orNone}</small>
            </div>
          </header>
          <p className="sys-lead">{m.orLead}</p>
          <div className="sys-body">
            <div className="keys">
              <span className={`key ${data.set ? "ok" : "no"}`} data-or-key>
                <Icon name={data.set ? "shield" : "alert"} className="i sm" />
                {m.orKeyChip} · {data.set ? m.tokenSaved : m.tokenMissing}
              </span>
              {data.set && (
                <span className="key ok" data-or-instructions>
                  <Icon name="doc" className="i sm" />{data.instructions ? m.orOwnInstructions : m.orDefaultInstructions}
                </span>
              )}
            </div>
            {data.locked && (
              <div className="hint-box bad" role="alert"><Icon name="alert" className="i sm" /><span>{m.orLocked}</span></div>
            )}
            {data.set && (
              <ul className="ready-list" data-or-state>
                <li className={data.ok ? "ok" : "no"}>
                  <Icon name={data.ok ? "check" : "alert"} className="i sm" />
                  <span>{data.ok ? fill(m.orOk, { label: key?.label || "—" }) : fill(m.orBad, { error: data.error })}
                    {data.checked_at && <small className="ready-error">{fill(m.tgChecked, { ago: f.ago(isoTime(data.checked_at)) })}</small>}
                  </span>
                </li>
                {key && (
                  <li className="ok" data-or-usage>
                    <Icon name="coin" className="i sm" />
                    <span>{fill(m.orUsage, { used: usd(key.usage), month: usd(key.usage_monthly) })}
                      <small className="ready-error">
                        {key.limit == null ? m.orNoLimit : fill(m.orLimit, { limit: usd(key.limit), left: usd(key.limit_remaining) })}
                      </small>
                    </span>
                  </li>
                )}
              </ul>
            )}
            <div className="sys-actions brand-actions">
              <a className="btn small" href="https://openrouter.ai/settings/keys" target="_blank" rel="noreferrer" id="or-open">
                <Icon name="external" className="i sm" />{m.orKeys}
              </a>
              <button type="button" className="btn small" id="or-check" disabled={Boolean(busy) || !data.set}
                      onClick={() => void run("check")}>
                <Icon name="refresh" className="i sm" />{busy === "check" ? m.tgChecking : m.readyCheck}
              </button>
              {manage && (
                <>
                  <button type="button" className="btn small primary" id="or-edit" onClick={edit} disabled={Boolean(busy)}>
                    <Icon name="key" className="i sm" />{data.set ? m.orChange : m.orConnect}
                  </button>
                  {(data.set || data.locked) && (asking ? (
                    <>
                      <button type="button" className="btn small danger" id="or-remove-sure" disabled={Boolean(busy)}
                              onClick={() => void run("remove")}>{m.brandRemoveSure}</button>
                      <button type="button" className="btn small" disabled={Boolean(busy)} onClick={() => setAsking(false)}>{m.brandKeep}</button>
                    </>
                  ) : (
                    <button type="button" className="btn small" id="or-remove" onClick={() => setAsking(true)}>
                      <Icon name="trash" className="i sm" />{m.brandRemove}
                    </button>
                  ))}
                </>
              )}
            </div>
            {asking && <div className="hint-box"><Icon name="alert" className="i sm" /><span>{m.orRemoveAsk}</span></div>}
          </div>
        </article>
  );
}

/** The key (empty: the saved one stays), the model from OpenRouter's list, and the agent's instructions. */
function OpenRouterDialog({ page, onSaved }: { page: OpenRouterPage; onSaved: (p: OpenRouterPage) => void }) {
  const { lang, server, toast, closeModal } = useMonitor();
  const m = marketingTexts[lang];
  const [key, setKey] = useState("");
  const [shown, setShown] = useState(false);
  const [model, setModel] = useState(page.model);
  const [instructions, setInstructions] = useState(page.instructions || page.default_instructions);
  const [models, setModels] = useState<OrModel[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    server.get<{ models: OrModel[] }>("/api/marketing/openrouter/models", lang)
      .then((got) => { if (live) setModels(got.models); })
      .catch((err) => { if (live) setError(errorText(err)); });
    return () => { live = false; };
  }, [server, lang]);
  const picked = useMemo(() => models.find((x) => x.id === model.trim()), [models, model]);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const own = instructions.trim() === page.default_instructions.trim() ? "" : instructions.trim();
    try {
      const done = await server.post<OpenRouterPage>("/api/marketing/openrouter/save",
        { api_key: key.trim(), model: model.trim(), instructions: own }, lang);
      closeModal();
      toast(fill(m.orSaved, { model: done.model }));
      onSaved(done);
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  return (
    <>
      <h3>{m.orDialogTitle}</h3>
      <p className="lead">{m.orDialogLead}</p>
      <DialogError error={error} />
      <form onSubmit={submit} id="or-form">
        <div className="field-row">
          <label htmlFor="or-key">{m.fOrKey}</label>
          <span className="input-wrap">
            <Icon name="shield" />
            <input className="input" id="or-key" type={shown ? "text" : "password"} value={key} required={!page.set}
                   onChange={(e) => setKey(e.target.value)} autoComplete="new-password" spellCheck={false}
                   autoCapitalize="off" placeholder={page.set ? m.orKeyKeep : "sk-or-v1-…"} />
            <button type="button" className={shown ? "reveal on" : "reveal"} aria-label="show" onClick={() => setShown((v) => !v)}>
              <Icon name="eye" className="i sm" />
            </button>
          </span>
          <small className="hint">{m.fOrKeyHint}</small>
        </div>
        <div className="field-row">
          <label htmlFor="or-model">{m.fOrModel}</label>
          <input className="input" id="or-model" list="or-models" value={model} required spellCheck={false}
                 autoCapitalize="off" placeholder="anthropic/claude-sonnet-4.5" onChange={(e) => setModel(e.target.value)} />
          <datalist id="or-models">
            {models.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
          </datalist>
          <small className="hint" id="or-model-hint">
            {picked ? fill(m.fOrModelPrice, { name: picked.name, in: perMillion(picked.prompt), out: perMillion(picked.completion) })
              : models.length ? fill(m.fOrModelHint, { n: models.length }) : m.orModelsLoading}
          </small>
        </div>
        <div className="field-row">
          <label htmlFor="or-instructions">{m.fOrInstructions}</label>
          <textarea className="input or-instructions" id="or-instructions" rows={7} value={instructions} maxLength={8000}
                    onChange={(e) => setInstructions(e.target.value)} />
          <small className="hint">{m.fOrInstructionsHint}</small>
        </div>
        <div className="actions">
          <button type="button" className="btn" onClick={closeModal}>{m.brandKeep}</button>
          <button type="submit" className="btn primary" disabled={busy || !model.trim() || (!page.set && !key.trim())}>
            {busy ? m.orSaving : m.brandSave}
          </button>
        </div>
      </form>
    </>
  );
}
