/* The left menu: the company on top, then the Marketing pages (Analytics, Messages, Guide, Connections) and Bot users,
   and below who is signed in (their menu: change password, sign out), language and theme. On a narrow window it is a
   drawer (MonitorPage: .nav-open). Agentic's menu, cut down to the Orient Rent Car panel. */
import { useEffect, useRef, type Dispatch, type SetStateAction } from "react";
import { Icon } from "../../components/Icon";
import { postJson } from "../../lib/api";
import { navigate, SIGN_IN } from "../../lib/navigate";
import { useTheme } from "../../lib/theme";
import { PersonAvatar } from "./bits";
import { LOGO } from "./brand";
import { useMonitor } from "./context";
import { DialogForm, InputRow } from "./Modal";
import { MARKETING_VIEWS, opens, VIEW_ICONS, viewName, type View } from "./route";
import type { MonitorTexts } from "./texts";

interface Props {
  waiting: number;                                        // people waiting at the bots (Bot users)
  onLang: () => void;
  menuOpen: boolean;
  setMenuOpen: Dispatch<SetStateAction<boolean>>;
}

export function Nav({ waiting, onLang, menuOpen, setMenuOpen }: Props) {
  const { t, f, lang, meta, can, route } = useMonitor();
  const theme = useTheme();
  const link = (view: View, count?: number) => {
    const on = route.view === view;
    return (
      <a key={view} href={`#${view}`} data-view={view} className={on ? "on" : undefined} aria-current={on ? "page" : undefined}>
        <Icon name={VIEW_ICONS[view]} />
        <span>{viewName(t, view)}</span>
        {count !== undefined && <span className={count ? "count hot" : "count"}>{count ? f.num(count) : ""}</span>}
      </a>
    );
  };
  const marketing = MARKETING_VIEWS.filter((v) => opens(v, can));
  return (
    <aside className="nav" id="nav" aria-label={t.navLabel}>
      <div className="brand">
        <span className={LOGO ? "mark logo" : "mark"}>{LOGO ? <img src={LOGO} alt="" /> : <Icon name="live" />}</span>
        <div>
          <b id="company">{meta?.company || "Orient Rent Car"}</b>
          <small>{lang === "uz" ? "Boshqaruv paneli" : "Control panel"}</small>
        </div>
      </div>
      <div className="nav-body">
        {marketing.length > 0 && (
          <>
            <div className="nav-label">{lang === "uz" ? "Marketing" : "Marketing"}</div>
            <div className="nav-group">{marketing.map((v) => link(v))}</div>
          </>
        )}
        {opens("botusers", can) && (
          <>
            <div className="nav-label">{lang === "uz" ? "Telegram bot" : "Telegram bot"}</div>
            <div className="nav-group">{link("botusers", waiting)}</div>
          </>
        )}
      </div>
      <div className="nav-foot">
        <MeCard open={menuOpen} setOpen={setMenuOpen} />
        <div className="prefs">
          <button className="chip-btn" id="lang" type="button" onClick={onLang}>{t.lang}</button>
          <button className="chip-btn" id="theme" type="button" aria-label={t.themeLabel} title={t.themeLabel} onClick={theme.cycle}>
            <Icon name={theme.dark ? "sun" : "moon"} />
          </button>
        </div>
      </div>
    </aside>
  );
}

/** Who is signed in; their menu opens above it. */
function MeCard({ open, setOpen }: { open: boolean; setOpen: Dispatch<SetStateAction<boolean>> }) {
  const { t, me, openModal } = useMonitor();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {                                        // a click anywhere else closes it (and still does its job)
    if (!open) return;
    const away = (e: MouseEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("click", away, true);
    return () => document.removeEventListener("click", away, true);
  }, [open, setOpen]);
  if (!me) return <div className="me" id="me" />;
  const name = me.name || me.username || "";
  const roleNames = t.roleNames as Record<string, string>;
  const roles = me.roles.map((r) => roleNames[r] || r).join(", ");
  return (
    <div className="me" id="me" ref={box}>
      <button type="button" className="me-btn" id="me-btn" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        <PersonAvatar person={{ name }} size="sm" />
        <span className="who"><b>{name}</b><small>{roles || me.username}</small></span>
        <Icon name="up" className="i sm" />
      </button>
      {open && (
        <div className="menu" role="menu">
          <button type="button" role="menuitem" onClick={() => { setOpen(false); openModal(<PasswordDialog t={t} />); }}>
            <Icon name="shield" className="i sm" />{t.changePassword}
          </button>
          <div className="sep" />
          <button type="button" role="menuitem" className="danger" onClick={() => { setOpen(false); void signOut(); }}>
            <Icon name="close" className="i sm" />{t.signOut}
          </button>
        </div>
      )}
    </div>
  );
}

async function signOut(): Promise<void> {
  try {
    await postJson("/api/auth/logout", {});
  } catch {
    /* signed out already */
  }
  navigate.to(SIGN_IN);
}

function PasswordDialog({ t }: { t: MonitorTexts }) {
  const { lang, server, closeModal, toast } = useMonitor();
  return (
    <>
      <h3>{t.pwTitle}</h3>
      <p className="lead">{t.pwLead}</p>
      <DialogForm go={t.save2} onSubmit={async (form) => {
        const v = (id: string) => (form.querySelector(`#${id}`) as HTMLInputElement).value;
        if (v("pw-new") !== v("pw-repeat")) throw new Error(t.pwMismatch);
        await server.post("/api/auth/password", { current: v("pw-current"), new: v("pw-new") }, lang);
        closeModal();
        toast(t.pwSaved);
      }}>
        <InputRow id="pw-current" label={t.pwCurrent} type="password" autoComplete="current-password" required />
        <InputRow id="pw-new" label={t.pwNew} type="password" autoComplete="new-password" required minLength={10} />
        <InputRow id="pw-repeat" label={t.pwRepeat} type="password" autoComplete="new-password" required minLength={10} />
        <small className="hint">{t.pwHint}</small>
      </DialogForm>
    </>
  );
}
