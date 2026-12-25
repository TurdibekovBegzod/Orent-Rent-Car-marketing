/* The Orient Rent Car panel (the site's home page, /): Agentic's monitor frame cut down to the Marketing pages (Analytics, Messages, Guide,
   Connections) and Bot users. The frame: the menu, the bar, where the page is (the address after #), the dialogs and
   the toast; each view is its own folder. Signing in is real (Django, /api/auth/*); what the views show comes from the
   demo answers (src/demo) until the backend answers them. */
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Icon } from "../../components/Icon";
import { ApiError, DEMO, getJson, loadMe, postFile, postJson, type Me } from "../../lib/api";
import { saveLang, savedLang, type Lang } from "../../lib/i18n";
import { navigate, signInPath } from "../../lib/navigate";
import { recall, remember } from "../../lib/storage";
import { errorText } from "./bits";
import { MonitorContext, type Monitor, type NavCount, type Server, type ViewProps } from "./context";
import { makeFormat } from "./format";
import { ModalFrame } from "./Modal";
import { ViewBoundary } from "./ViewBoundary";
import { Nav } from "./Nav";
import { DEMO_VIEWS, homeView, parseRoute, routeString, viewName, VIEWS, type Route, type View } from "./route";
import { texts } from "./texts";
import { TopBar } from "./TopBar";
import type { Meta, Permission } from "./types";
import { BotUsersView } from "./botusers/BotUsersView";
import { MarketingAnalyticsView } from "./marketing/MarketingViews";
import { MarketingConnectionsView } from "./marketing/MarketingConnections";
import { GuideView } from "./guide/GuideView";
import { SellerDesk } from "./seller/SellerDesk";

const VIEW_COMPONENTS: Record<View, (props: ViewProps) => ReactNode> = {
  "marketing-analytics": MarketingAnalyticsView, "marketing-messages": SellerDesk, "marketing-guide": GuideView,
  "marketing-connections": MarketingConnectionsView, botusers: BotUsersView,
};

const NO_VISITS = Object.fromEntries(VIEWS.map((v) => [v, 0])) as Record<View, number>;

type Problem = { source: string; text: string; at: number };

export function MonitorPage() {
  const [lang, setLang] = useState<Lang>(() => savedLang() ?? "uz");
  const t = texts[lang];
  const [me, setMe] = useState<Me | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);
  const skew = useRef(0);
  const now = useCallback(() => Date.now() + skew.current, []);
  const f = useMemo(() => makeFormat(lang, t, meta, now), [lang, t, meta, now]);
  const can = useCallback((p: Permission) => Boolean(me?.permissions.includes(p)), [me]);

  /* ---------------------------------------------------------------- feedback: toast, banner, dialogs */
  const [toastState, setToast] = useState<{ text: string; on: boolean; key: number }>({ text: "", on: false, key: 0 });
  const toast = useCallback((text: string) => setToast((old) => ({ text, on: true, key: old.key + 1 })), []);
  useEffect(() => {
    if (!toastState.on) return;
    const timer = window.setTimeout(() => setToast((old) => ({ ...old, on: false })), 2200);
    return () => window.clearTimeout(timer);
  }, [toastState.key, toastState.on]);

  const [problems, setProblems] = useState<Record<string, Problem>>({});
  const problemAt = useRef(0);
  const problem = useCallback((source: string, err: unknown) => {
    setProblems((old) => {
      if (!err) {
        if (!(source in old)) return old;
        const next = { ...old };
        delete next[source];
        return next;
      }
      problemAt.current += 1;
      return { ...old, [source]: { source, text: errorText(err), at: problemAt.current } };
    });
  }, []);

  const [modal, setModal] = useState<{ content: ReactNode; wide: boolean; sheet: boolean; key: number } | null>(null);
  const openModal = useCallback((content: ReactNode, opts?: { wide?: boolean; sheet?: boolean }) =>
    setModal((old) => ({ content, wide: Boolean(opts?.wide), sheet: Boolean(opts?.sheet), key: (old?.key ?? 0) + 1 })), []);
  const closeModal = useCallback(() => setModal(null), []);

  /* ---------------------------------------------------------------- the server */
  const langRef = useRef(lang);
  langRef.current = lang;
  const server = useMemo<Server>(() => {
    const guard = async <T,>(work: Promise<T>): Promise<T> => {
      try {
        const data = await work;
        const at = (data as { now?: unknown } | null)?.now;
        if (typeof at === "string" && !Number.isNaN(Date.parse(at))) skew.current = Date.parse(at) - Date.now();
        return data;
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) navigate.to(`${signInPath()}&expired=1`);
        if (err instanceof ApiError && err.code === "network") {
          throw new ApiError(texts[langRef.current].noServer, 0, "network");
        }
        throw err;
      }
    };
    return {
      get: <T,>(path: string, l?: Lang) => guard(getJson<T>(path, l)),
      post: <T,>(path: string, body: unknown, l?: Lang) => guard(postJson<T>(path, body, l)),
      upload: <T,>(path: string, file: Blob) => guard(postFile<T>(path, file)),
    };
  }, []);

  /* ---------------------------------------------------------------- where the page is */
  const [route, setRoute] = useState<Route>({ view: "marketing-analytics" });
  const [visits, setVisits] = useState(NO_VISITS);
  const [shownViews, setShownViews] = useState<Set<View>>(() => new Set());
  const [ready, setReady] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const [navOpen, setNavOpen] = useState(false);
  const [navHidden, setNavHidden] = useState(() => recall("rentcar-nav-hidden") === "1");
  const burger = () => {
    if (typeof window.matchMedia === "function" && window.matchMedia("(min-width: 961px)").matches) {
      setNavHidden((hidden) => {
        remember("rentcar-nav-hidden", hidden ? null : "1");
        return !hidden;
      });
    } else {
      setNavOpen((open) => !open);
    }
  };
  const [menuOpen, setMenuOpen] = useState(false);

  const applyRoute = useCallback(() => {
    const next = parseRoute(window.location.hash || `#${homeView(can)}`, can);
    if (`#${next.view}` !== window.location.hash) window.history.replaceState(window.history.state, "", routeString(next));
    setRoute((before) => {
      if (before.view !== next.view) scroller.current?.scrollTo?.({ top: 0, behavior: "instant" });
      return next;
    });
    setShownViews((old) => (old.has(next.view) ? old : new Set(old).add(next.view)));
    setVisits((old) => ({ ...old, [next.view]: old[next.view] + 1 }));
    setNavOpen(false);
  }, [can]);

  const [waiting, setWaiting] = useState(0);
  const setNavCount = useCallback((which: NavCount, n: number) => {
    if (which === "waiting") setWaiting(n);
  }, []);

  /* ---------------------------------------------------------------- start: who, the company, the route */
  useEffect(() => {
    void loadMe().then((found) => {
      if (!found || found.must_change_password) navigate.to(signInPath());
      else setMe(found);
    });
  }, []);

  /* The sign-in lasts 30 minutes (the server's SESSION_MINUTES): then this page goes to the sign-in page by itself,
     even when nothing is asked of the server. Counted from what the server said is left, so the clock here does not
     matter; a timer of a hidden tab may run late, so coming back to the tab looks again. */
  useEffect(() => {
    const left = me?.session_left;
    if (typeof left !== "number") return;
    const ends = Date.now() + left * 1000;
    const out = () => navigate.to(`${signInPath()}&expired=1`);
    const look = () => {
      if (Date.now() >= ends) out();
    };
    const timer = window.setTimeout(out, Math.max(0, ends - Date.now()));
    document.addEventListener("visibilitychange", look);
    window.addEventListener("focus", look);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", look);
      window.removeEventListener("focus", look);
    };
  }, [me]);

  useEffect(() => {
    if (!me) return;
    server.get<Meta>("/api/monitor/meta").then((found) => {
      setMeta(found);
      if (!savedLang()) setLang(found.language === "en" ? "en" : "uz");
    }, (err) => {
      if (!(err instanceof ApiError && err.status === 401)) problem("meta", err);
    });
    if (me.permissions.includes("people.manage")) {
      server.get<{ counts: { waiting: number } }>(`/api/people?lang=${langRef.current}`)
        .then((found) => setWaiting(found.counts.waiting), () => undefined);
    }
  }, [me, server, problem]);

  useEffect(() => {
    if (!meta || ready) return;
    setReady(true);
    applyRoute();
  }, [meta, ready, applyRoute]);

  useEffect(() => {
    if (!ready) return;
    const listen = () => applyRoute();
    window.addEventListener("hashchange", listen);
    return () => window.removeEventListener("hashchange", listen);
  }, [ready, applyRoute]);

  /* ---------------------------------------------------------------- language, title, keyboard, tooltip, drawer */
  const switchLang = useCallback(() => {
    const next: Lang = lang === "uz" ? "en" : "uz";
    saveLang(next);
    setLang(next);
  }, [lang]);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = `${meta?.company || "Orient Rent Car"} — ${viewName(t, route.view)}`;
  }, [lang, meta, route.view, t]);

  const keys = useRef({ modal, menuOpen, navOpen });
  keys.current = { modal, menuOpen, navOpen };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      const state = keys.current;
      if (state.modal) setModal(null);
      else if (state.menuOpen) setMenuOpen(false);
      else if (state.navOpen) setNavOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  const tip = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const move = (e: MouseEvent) => {
      const box = tip.current;
      if (!box) return;
      const el = (e.target as Element | null)?.closest?.("[data-tip]") as HTMLElement | null;
      if (!el) {
        box.hidden = true;
        return;
      }
      box.textContent = el.dataset.tip ?? "";
      box.hidden = false;
      box.style.left = `${e.clientX}px`;
      box.style.top = `${e.clientY}px`;
    };
    document.addEventListener("mousemove", move);
    return () => document.removeEventListener("mousemove", move);
  }, []);

  useEffect(() => {                                        // the drawer is only for narrow windows
    if (typeof window.matchMedia !== "function") return;
    const wide = window.matchMedia("(min-width: 961px)");
    const changed = () => {
      if (wide.matches) setNavOpen(false);
    };
    wide.addEventListener("change", changed);
    return () => wide.removeEventListener("change", changed);
  }, []);

  /* ---------------------------------------------------------------- what every view shares */
  const filter = useCallback(() => undefined, []);
  const value = useMemo<Monitor>(() => ({
    lang, t, f, meta, me, can, now, route, visits, filter, server, toast, problem, openModal, closeModal, setNavCount,
  }), [lang, t, f, meta, me, can, now, route, visits, filter, server, toast, problem, openModal, closeModal, setNavCount]);

  const shown = shownProblem(problems, route.view);
  return (
    <MonitorContext.Provider value={value}>
      <div className={["app", navOpen ? "nav-open" : "", navHidden ? "nav-hidden" : ""].filter(Boolean).join(" ")} id="app">
        <Nav waiting={waiting} onLang={switchLang} menuOpen={menuOpen} setMenuOpen={setMenuOpen} />
        <div className="scrim" id="scrim" onClick={() => setNavOpen(false)} />
        <main className="main">
          <TopBar onBurger={burger} demo={DEMO && DEMO_VIEWS.includes(route.view)} />
          <div className="scroll" id="scroll" ref={scroller}>
            <div className="wrap">
              <div id="problem">
                {shown && (
                  <div className="banner bad" role="alert">
                    <Icon name="alert" className="i lg" />
                    <div><b>{t.problemTitle}</b>{shown.text}</div>
                  </div>
                )}
              </div>
              {VIEWS.map((view) => {
                const View = VIEW_COMPONENTS[view];
                const active = ready && route.view === view;
                return (
                  <section key={view} id={`view-${view}`} data-view={view} hidden={!active}>
                    {shownViews.has(view) && (
                      <ViewBoundary visit={visits[view]} title={t.problemTitle}>
                        <View active={active} visit={visits[view]} />
                      </ViewBoundary>
                    )}
                  </section>
                );
              })}
            </div>
          </div>
        </main>
      </div>
      <div className={toastState.on ? "toast on" : "toast"} id="toast" role="status">{toastState.text}</div>
      <div className="tip" id="tip" ref={tip} hidden />
      {modal && createPortal(
        <ModalFrame key={modal.key} wide={modal.wide} sheet={modal.sheet} onClose={closeModal}>{modal.content}</ModalFrame>,
        document.body,
      )}
    </MonitorContext.Provider>
  );
}

/** The banner to show on this view: its own problem, or the company's. */
function shownProblem(problems: Record<string, Problem>, view: View): Problem | null {
  const list = Object.values(problems).filter((p) => p.source === view || p.source === "meta");
  return list.sort((a, b) => b.at - a.at)[0] ?? null;
}
