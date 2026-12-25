/* Marketing → Connections → Telegram bot (backend/marketing/telegram.py): the firm's Telegram bot. Its token from
   @BotFather is entered here; the server asks Telegram (only reading: getMe, getWebhookInfo) whether it is a bot's
   before keeping it, and keeps it — with the bot's name, @username, id and webhook — encrypted in the database, not in
   .env. The token never comes back to the page: only whether it is saved. "Check" asks Telegram again. "Connect the
   webhook" has Telegram send the bot's messages to this server (setWebhook, with a secret only this server knows): who
   writes then appears on Bot users. When Hermes runs the bot (the server's HERMES_KEY), it takes the messages itself:
   the card says so and offers no webhook — who is answered is still decided on Bot users. */
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Icon } from "../../../components/Icon";
import { ApiError } from "../../../lib/api";
import { fill } from "../../../lib/i18n";
import { errorText } from "../bits";
import { DialogError } from "../connections/DialogError";
import { isoTime } from "../connections/SystemCard";
import { useMonitor } from "../context";
import { matches } from "./logic";
import { marketingTexts } from "./texts";

/** GET /api/marketing/telegram, and the answer of …/save, …/check and …/remove. */
export interface TelegramPage {
  set: boolean;
  locked: boolean;                          // a bot is saved but does not open (FIELD_ENCRYPTION_KEY changed)
  bot: null | {
    id: number;
    username: string;
    name: string;
    groups: boolean;
    reads_groups: boolean;
    webhook: { set: boolean; host: string; ours: boolean; pending: number; last_error: string };
    ok: boolean;                            // Telegram took the token at the last check
    error: string;
    checked_at: string;
  };
  hook_url: string;                         // where Telegram is to send the bot's messages: this server
  hermes: boolean;                          // Hermes runs the bot: it takes the messages itself, no webhook here
}

export function TelegramSection({ active, visit, manage, query, report }: {
  active: boolean; visit: number; manage: boolean;
  query: string;                            // the page's search: the card hides when it does not match
  report: (id: string, hit: boolean) => void;
}) {
  const { lang, server, toast, openModal, f } = useMonitor();
  const m = marketingTexts[lang];
  const [data, setData] = useState<TelegramPage | null>(null);
  const [failed, setFailed] = useState("");
  const [busy, setBusy] = useState<"" | "check" | "remove" | "connect">("");
  const [asking, setAsking] = useState(false);
  const [linking, setLinking] = useState(false);

  const load = useCallback(async (): Promise<void> => {
    try {
      setData(await server.get<TelegramPage>("/api/marketing/telegram", lang));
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

  const run = async (what: "check" | "remove" | "connect") => {
    setBusy(what);
    try {
      setData(await server.post<TelegramPage>(`/api/marketing/telegram/${what}`, {}, lang));
      if (what === "remove") {
        setAsking(false);
        toast(m.tgRemoved);
      }
      if (what === "connect") {
        setLinking(false);
        toast(m.tgHookDone);
      }
    } catch (err) {
      toast(errorText(err));
    } finally {
      setBusy("");
    }
  };

  const edit = () => {
    if (data) openModal(<TelegramDialog page={data} onSaved={setData} />);
  };

  const hit = matches(query, [m.tgTitle, data?.bot?.name, data?.bot?.username, data?.bot?.id, "telegram bot webhook token"]);
  useEffect(() => report("telegram", hit), [hit, report]);
  if (!hit) return null;
  if (!data) {
    return failed ? <div className="hint-box bad" role="alert"><Icon name="alert" className="i sm" /><span>{failed}</span></div> : null;
  }
  const bot = data.bot;
  const state = !bot ? "keys" : bot.ok ? "real" : "demo";
  const hook = bot?.webhook;
  return (
        <article id="telegram-bot" className={`sys conn-card st-${state}`} data-telegram-bot>
          <header>
            <span className="sys-ico"><Icon name="telegram" /></span>
            <div className="sys-name">
              <b>{m.tgTitle}</b>
              <small title={bot ? `${bot.name} · @${bot.username} · ID ${bot.id}` : undefined}>
                {bot ? `${bot.name} · @${bot.username}` : m.tgNone}
              </small>
            </div>
          </header>
          <p className="sys-lead">{m.tgLead}</p>
          <div className="sys-body">
            <div className="keys">
              <span className={`key ${data.set ? "ok" : "no"}`} data-tg-key>
                <Icon name={data.set ? "shield" : "alert"} className="i sm" />
                {m.tgTokenChip} · {data.set ? m.tokenSaved : m.tokenMissing}
              </span>
            </div>
            {data.locked && (
              <div className="hint-box bad" role="alert"><Icon name="alert" className="i sm" /><span>{m.tgLocked}</span></div>
            )}
            {bot && (
              <ul className="ready-list" data-tg-state>
                <li className={bot.ok ? "ok" : "no"}>
                  <Icon name={bot.ok ? "check" : "alert"} className="i sm" />
                  <span>{bot.ok ? m.tgOk : fill(m.tgBad, { error: bot.error })}
                    {bot.checked_at && <small className="ready-error">{fill(m.tgChecked, { ago: f.ago(isoTime(bot.checked_at)) })}</small>}
                  </span>
                </li>
                {data.hermes && (
                  <li className="ok" data-tg-hermes><Icon name="check" className="i sm" /><span>{m.tgHermes}</span></li>
                )}
                {hook && !data.hermes && (
                  <li className={hook.ours && !hook.last_error ? "ok" : "no"} data-tg-hook>
                    <Icon name={hook.ours && !hook.last_error ? "check" : "alert"} className="i sm" />
                    <span>{hook.ours ? fill(m.tgHookOurs, { n: hook.pending })
                      : hook.set ? fill(m.tgHookOther, { host: hook.host }) : m.tgNoHook}
                      {hook.last_error && <small className="ready-error">{fill(m.tgHookError, { error: hook.last_error })}</small>}
                    </span>
                  </li>
                )}
              </ul>
            )}
            <div className="sys-actions brand-actions">
              {bot && (
                <a className="btn small" href={`https://t.me/${bot.username}`} target="_blank" rel="noreferrer" id="tg-open">
                  <Icon name="external" className="i sm" />{m.tgOpen}
                </a>
              )}
              <button type="button" className="btn small" id="tg-check" disabled={Boolean(busy) || !data.set}
                      onClick={() => void run("check")}>
                <Icon name="refresh" className="i sm" />{busy === "check" ? m.tgChecking : m.readyCheck}
              </button>
              {manage && bot && !hook?.ours && !data.hermes && (
                <button type="button" className="btn small primary" id="tg-connect" disabled={Boolean(busy)}
                        onClick={() => (hook?.set ? setLinking(true) : void run("connect"))}>
                  <Icon name="plug" className="i sm" />{busy === "connect" ? m.tgConnecting : m.tgConnect}
                </button>
              )}
              {manage && (
                <>
                  <button type="button" className={bot && !hook?.ours && !data.hermes ? "btn small" : "btn small primary"} id="tg-edit"
                          onClick={edit} disabled={Boolean(busy)}>
                    <Icon name="key" className="i sm" />{data.set || data.locked ? m.tgReplace : m.tgEdit}
                  </button>
                  {(data.set || data.locked) && (asking ? (
                    <>
                      <button type="button" className="btn small danger" id="tg-remove-sure" disabled={Boolean(busy)}
                              onClick={() => void run("remove")}>{m.brandRemoveSure}</button>
                      <button type="button" className="btn small" disabled={Boolean(busy)} onClick={() => setAsking(false)}>{m.brandKeep}</button>
                    </>
                  ) : (
                    <button type="button" className="btn small" id="tg-remove" onClick={() => setAsking(true)}>
                      <Icon name="trash" className="i sm" />{m.brandRemove}
                    </button>
                  ))}
                </>
              )}
            </div>
            {linking && hook && (
              <div data-tg-replace>
                <div className="hint-box"><Icon name="alert" className="i sm" /><span>{fill(m.tgConnectAsk, { host: hook.host })}</span></div>
                <div className="sys-actions brand-actions">
                  <button type="button" className="btn small danger" id="tg-connect-sure" disabled={Boolean(busy)}
                          onClick={() => void run("connect")}>{busy === "connect" ? m.tgConnecting : m.tgConnect}</button>
                  <button type="button" className="btn small" disabled={Boolean(busy)} onClick={() => setLinking(false)}>{m.brandKeep}</button>
                </div>
              </div>
            )}
            {asking && <div className="hint-box"><Icon name="alert" className="i sm" /><span>{m.tgRemoveAsk}</span></div>}
          </div>
        </article>
  );
}

/** The bot's token typed in: Telegram is asked whether it is a bot's before it is kept. */
function TelegramDialog({ page, onSaved }: { page: TelegramPage; onSaved: (p: TelegramPage) => void }) {
  const { lang, server, toast, closeModal } = useMonitor();
  const m = marketingTexts[lang];
  const [token, setToken] = useState("");
  const [shown, setShown] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const done = await server.post<TelegramPage & { ok: boolean }>("/api/marketing/telegram/save", { token: token.trim() }, lang);
      closeModal();
      toast(fill(m.tgSaved, { name: done.bot ? `@${done.bot.username}` : m.tgCard }));
      onSaved(done);
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  return (
    <>
      <h3>{m.tgDialogTitle}</h3>
      <p className="lead">{m.tgDialogLead}</p>
      <DialogError error={error} />
      <form onSubmit={submit} id="tg-form">
        <div className="field-row">
          <label htmlFor="tg-token">{m.fTgToken}</label>
          <span className="input-wrap">
            <Icon name="shield" />
            <input className="input" id="tg-token" type={shown ? "text" : "password"} value={token} required
                   onChange={(e) => setToken(e.target.value)} autoComplete="new-password" spellCheck={false}
                   autoCapitalize="off" placeholder={page.set ? m.tokPasteSet : "123456789:AAH…"} />
            <button type="button" className={shown ? "reveal on" : "reveal"} aria-label="show" onClick={() => setShown((v) => !v)}>
              <Icon name="eye" className="i sm" />
            </button>
          </span>
          <small className="hint">{m.fTgTokenHint}</small>
        </div>
        <div className="actions">
          <button type="button" className="btn" onClick={closeModal}>{m.brandKeep}</button>
          <button type="submit" className="btn primary" disabled={busy || !token.trim()}>{busy ? m.tgSaving : m.brandSave}</button>
        </div>
      </form>
    </>
  );
}
