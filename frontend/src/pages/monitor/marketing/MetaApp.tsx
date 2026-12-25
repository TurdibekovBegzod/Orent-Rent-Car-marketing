/* Marketing → Connections → Meta app (marketing/meta_app.py): the firm's one Meta app, through whose webhook
   (/api/instagram/webhook/) Instagram Direct messages reach the panel. Its App ID, App Secret (Meta signs every message
   with it) and verify token are entered here and kept encrypted in the database — none of them in .env. The callback
   URL and the verify token are shown to copy into Meta's dashboard; "Connect the webhook to Meta" writes them there
   itself and subscribes every brand's account to the app's messages. "Check" asks Meta, only reading, whether the App
   ID and the secret belong together, and whether the webhook answers. The App Secret never comes back to the page. */
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Icon } from "../../../components/Icon";
import { ApiError } from "../../../lib/api";
import { fill } from "../../../lib/i18n";
import { errorText } from "../bits";
import { DialogError } from "../connections/DialogError";
import { CopyButton, isoTime } from "../connections/SystemCard";
import { useMonitor } from "../context";
import { matches } from "./logic";
import { CheckLine, type ReadyCheck } from "./Readiness";
import { marketingTexts } from "./texts";

/** GET /api/marketing/app, and POST …/app/save's answer. */
export interface MetaAppPage {
  app_id: string;
  secret_set: boolean;                     // the secret itself never comes back
  verify_token: string;
  callback_url: string;
  fields: string[];
  received: { last_at: string | null; events: number; messages: number; contacts: number };
}

/** POST /api/marketing/app/connect */
interface ConnectAnswer {
  callback_url: string;
  app: { ok: boolean; error?: string };
  brands: { key: string; brand: string; ok: boolean; error?: string }[];
}

export function MetaAppSection({ active, visit, manage, query, report }: {
  active: boolean; visit: number; manage: boolean;
  query: string;                            // the page's search: the card hides when it does not match
  report: (id: string, hit: boolean) => void;
}) {
  const { lang, server, toast, openModal, f } = useMonitor();
  const m = marketingTexts[lang];
  const [data, setData] = useState<MetaAppPage | null>(null);
  const [failed, setFailed] = useState("");
  const [busy, setBusy] = useState<"" | "check" | "connect">("");
  const [checked, setChecked] = useState<ReadyCheck[] | null>(null);
  const [connected, setConnected] = useState<ConnectAnswer | null>(null);
  const [shown, setShown] = useState(false);

  const load = useCallback(async (): Promise<void> => {
    try {
      setData(await server.get<MetaAppPage>("/api/marketing/app", lang));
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

  const run = async (what: "check" | "connect") => {
    setBusy(what);
    try {
      if (what === "check") {
        setChecked((await server.post<{ checks: ReadyCheck[] }>("/api/marketing/app/check", {}, lang)).checks);
      } else {
        setConnected(await server.post<ConnectAnswer>("/api/marketing/app/connect", {}, lang));
        void reload.current();
      }
    } catch (err) {
      toast(errorText(err));
    } finally {
      setBusy("");
    }
  };

  const edit = () => {
    if (data) openModal(<MetaAppDialog page={data} onSaved={(p) => { setData(p); setChecked(null); setConnected(null); }} />);
  };

  const hit = matches(query, [m.appTitle, data?.app_id, data?.callback_url, "meta app ilova instagram facebook direct webhook"]);
  useEffect(() => report("meta-app", hit), [hit, report]);
  if (!hit) return null;
  if (!data) {
    return failed ? <div className="hint-box bad" role="alert"><Icon name="alert" className="i sm" /><span>{failed}</span></div> : null;
  }
  const ready = Boolean(data.app_id && data.secret_set && data.verify_token);
  const chips: [string, boolean][] = [[m.appIdChip, Boolean(data.app_id)], [m.appSecretChip, data.secret_set],
    [m.appVerifyChip, Boolean(data.verify_token)]];
  const got = data.received;
  return (
        <article id="meta-app" className={`sys conn-card st-${ready ? "real" : "keys"}`} data-meta-app>
          <header>
            <span className="sys-ico"><Icon name="api" /></span>
            <div className="sys-name"><b>{m.appTitle}</b><small>{data.app_id ? `App ID ${data.app_id}` : m.appNoId}</small></div>
          </header>
          <p className="sys-lead">{m.appLead}</p>
          <div className="sys-body">
            <div className="keys">
              {chips.map(([label, set]) => (
                <span key={label} className={`key ${set ? "ok" : "no"}`} data-app-key={label}>
                  <Icon name={set ? "shield" : "alert"} className="i sm" />
                  {label} · {set ? m.tokenSaved : m.tokenMissing}
                </span>
              ))}
            </div>
            <div className="app-webhook">
              <small>{m.appCallback}</small>
              <div className="app-line" data-callback-url>
                <code>{data.callback_url || "—"}</code>
                {data.callback_url && <CopyButton text={data.callback_url} />}
              </div>
              {data.verify_token && (
                <>
                  <small>{m.appVerify}</small>
                  <div className="app-line" data-verify-token>
                    <code>{shown ? data.verify_token : "•".repeat(16)}</code>
                    <button type="button" className="btn small" aria-pressed={shown} onClick={() => setShown((v) => !v)}>
                      <Icon name="eye" className="i sm" />
                    </button>
                    <CopyButton text={data.verify_token} />
                  </div>
                </>
              )}
              <small>{m.appFields}: {data.fields.map((x) => <code key={x}>{x}</code>)}</small>
            </div>
            <div className="note" data-webhook-received>
              {got.last_at ? fill(m.appReceived, { ago: f.ago(isoTime(got.last_at)), messages: got.messages, contacts: got.contacts })
                : m.appNothing}
            </div>
            <div className="sys-actions brand-actions">
              <button type="button" className="btn small" id="app-check" disabled={Boolean(busy) || !data.secret_set}
                      onClick={() => void run("check")}>
                <Icon name="refresh" className="i sm" />{busy === "check" ? m.readyChecking : m.readyCheck}
              </button>
              {manage && (
                <>
                  <button type="button" className="btn small primary" id="app-edit" onClick={edit} disabled={Boolean(busy)}>
                    <Icon name="key" className="i sm" />{m.appEdit}
                  </button>
                  <button type="button" className="btn small" id="app-connect" disabled={Boolean(busy) || !ready}
                          title={m.appConnectHint} onClick={() => void run("connect")}>
                    <Icon name="plug" className="i sm" />{busy === "connect" ? m.appConnecting : m.appConnect}
                  </button>
                </>
              )}
            </div>
            {manage && <small className="hint">{m.appConnectHint}</small>}
            {checked && (
              <ul className="ready-list" data-app-checks>
                {checked.map((c) => <CheckLine key={c.id} c={c} texts={m.directChecks} m={m} />)}
              </ul>
            )}
            {connected && (
              <ul className="ready-list" data-app-connected>
                <li className={connected.app.ok ? "ok" : "no"}>
                  <Icon name={connected.app.ok ? "check" : "alert"} className="i sm" />
                  <span>{fill(m.appConnectedApp, { url: connected.callback_url })}
                    {connected.app.error && <small className="ready-error">{connected.app.error}</small>}</span>
                </li>
                {connected.brands.map((b) => (
                  <li key={b.key} className={b.ok ? "ok" : "no"}>
                    <Icon name={b.ok ? "check" : "alert"} className="i sm" />
                    <span>{fill(m.appConnectedBrand, { brand: b.brand })}
                      {b.error && <small className="ready-error">{b.error}</small>}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </article>
  );
}

/** The app's keys typed in: a field left empty keeps what is saved; no verify token anywhere, one is made. */
function MetaAppDialog({ page, onSaved }: { page: MetaAppPage; onSaved: (p: MetaAppPage) => void }) {
  const { lang, server, toast, closeModal } = useMonitor();
  const m = marketingTexts[lang];
  const [appId, setAppId] = useState(page.app_id);
  const [secret, setSecret] = useState("");
  const [verify, setVerify] = useState("");
  const [shown, setShown] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const done = await server.post<MetaAppPage & { ok: boolean }>("/api/marketing/app/save",
        { app_id: appId.trim(), app_secret: secret.trim(), verify_token: verify.trim() }, lang);
      closeModal();
      toast(m.appSaved);
      onSaved(done);
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  return (
    <>
      <h3>{m.appDialogTitle}</h3>
      <p className="lead">{m.appDialogLead}</p>
      <DialogError error={error} />
      <form onSubmit={submit} id="app-form">
        <label className="field-row" htmlFor="app-id">
          <span>{m.fAppId}</span>
          <input className="input" id="app-id" value={appId} onChange={(e) => setAppId(e.target.value)} inputMode="numeric"
                 spellCheck={false} autoComplete="off" placeholder={page.app_id || "1234567890123456"} />
        </label>
        <div className="field-row">
          <label htmlFor="app-secret">{m.fAppSecret}</label>
          <span className="input-wrap">
            <Icon name="shield" />
            <input className="input" id="app-secret" type={shown ? "text" : "password"} value={secret}
                   onChange={(e) => setSecret(e.target.value)} autoComplete="new-password" spellCheck={false}
                   autoCapitalize="off" placeholder={page.secret_set ? m.tokPasteSet : ""} />
            <button type="button" className={shown ? "reveal on" : "reveal"} aria-label="show" onClick={() => setShown((v) => !v)}>
              <Icon name="eye" className="i sm" />
            </button>
          </span>
          <small className="hint">{m.fAppSecretHint}</small>
        </div>
        <label className="field-row" htmlFor="app-verify">
          <span>{m.fVerify}</span>
          <input className="input" id="app-verify" value={verify} onChange={(e) => setVerify(e.target.value)}
                 spellCheck={false} autoComplete="off" autoCapitalize="off"
                 placeholder={page.verify_token ? m.tokPasteSet : m.fVerifyAuto} />
          <small className="hint">{m.fVerifyHint}</small>
        </label>
        <div className="actions">
          <button type="button" className="btn" onClick={closeModal}>{m.brandKeep}</button>
          <button type="submit" className="btn primary" disabled={busy}>{busy ? m.brandSaving : m.brandSave}</button>
        </div>
      </form>
    </>
  );
}
