/* One person's conversation with the firm's Telegram bot (GET /api/people/conversation, backend/marketing/telegram.py
   conversation): what they wrote and what the agent answered, oldest first, with each answer's model, tokens, cost and
   time — to see how the agent answers. Kept in the database (BotMessage, its words encrypted) for later analysis. */
import { useEffect, useRef, useState } from "react";
import { fill } from "../../../lib/i18n";
import { errorText, LoadingPanel } from "../bits";
import { useMonitor } from "../context";
import { BuCard } from "./parts";
import type { BuRow } from "./types";

interface ConvMessage {
  id: number;
  direction: "in" | "out";
  at: string;
  kind: string;                             // text, photo, voice… for what they sent; text, notice, failed for answers
  ok: boolean;                              // the answer reached Telegram
  text: string;
  error: string;
  model: string;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  cost: number | null;
  seconds: number | null;
}

interface Conversation {
  telegram_id: number;
  name: string;
  status: string;
  more: boolean;                            // older messages than these 300 are kept too
  messages: ConvMessage[];
}

export function ConversationDialog({ row }: { row: BuRow }) {
  const { t, lang, server, f, closeModal } = useMonitor();
  const [data, setData] = useState<Conversation | null>(null);
  const [error, setError] = useState("");
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let live = true;
    server.get<Conversation>(`/api/people/conversation?telegram_id=${encodeURIComponent(String(row.telegram_id))}`, lang)
      .then((got) => { if (live) setData(got); })
      .catch((err) => { if (live) setError(errorText(err)); });
    return () => { live = false; };
  }, [server, lang, row.telegram_id]);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [data]);

  const answers = data?.messages.filter((x) => x.direction === "out" && x.model) ?? [];
  const spent = answers.reduce((sum, x) => sum + (x.cost ?? 0), 0);
  const meta = (x: ConvMessage) => {
    const bits = [x.model];
    if (x.prompt_tokens != null || x.completion_tokens != null) {
      bits.push(fill(t.buConvTokens, { in: x.prompt_tokens ?? "—", out: x.completion_tokens ?? "—" }));
    }
    if (x.cost != null) bits.push(`$${x.cost.toFixed(5)}`);
    if (x.seconds != null) bits.push(`${x.seconds.toFixed(1)} s`);
    return bits.filter(Boolean).join(" · ");
  };

  return (
    <>
      <h3>{t.buConvTitle}</h3>
      <BuCard row={row} />
      {error && <div className="hint-box bad" role="alert"><span>{error}</span></div>}
      {!data && !error && <LoadingPanel />}
      {data && (
        <>
          <p className="lead" id="bu-conv-sum">
            {data.messages.length
              ? fill(t.buConvSum, { n: data.messages.length, a: answers.length, cost: `$${spent.toFixed(4)}` })
              : t.buConvEmpty}
            {data.more ? ` ${t.buConvMore}` : ""}
          </p>
          <div className="thread bu-conv" id="bu-conv">
            {data.messages.map((x) => {
              const out = x.direction === "out";
              const sent = !out && x.kind !== "text" ? fill(t.buConvKind, { kind: x.kind }) : "";
              return (
                <div className={out ? "msg out" : "msg"} key={x.id} data-dir={x.direction} data-kind={x.kind}>
                  <div className="body">
                    <div className="by">
                      <b>{out ? t.buConvAgent : data.name}</b>
                      <span title={f.full(x.at)}>{f.hhmm(x.at)} · {f.ago(x.at)}</span>
                      {out && x.model && <span className="bu-meta">{meta(x)}</span>}
                    </div>
                    <div className={x.kind === "failed" || !x.ok ? "bubble failed" : "bubble"}>
                      {sent && <i className="bu-meta">{sent}{x.text ? " · " : ""}</i>}
                      <span className="q-text">{x.text}</span>
                      {x.error && <small className="bu-conv-error">{x.error}</small>}
                    </div>
                  </div>
                </div>
              );
            })}
            <div ref={end} />
          </div>
        </>
      )}
      <div className="actions">
        <button type="button" className="btn" onClick={closeModal}>{t.close}</button>
      </div>
    </>
  );
}
