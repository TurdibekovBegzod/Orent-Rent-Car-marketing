/* The bar over the views: the menu button and the view's title (Agentic's bar without the live stream, the search and
   the range: the panel's pages read their own periods). A demo label says the numbers are examples: only on the views
   the demo still answers (route.ts DEMO_VIEWS). */
import { Icon } from "../../components/Icon";
import { useMonitor } from "./context";
import { viewTitle } from "./route";

export function TopBar({ onBurger, demo }: { onBurger: () => void; demo: boolean }) {
  const { t, lang, route } = useMonitor();
  return (
    <header className="bar">
      <button className="burger" id="burger" type="button" aria-label={t.menuLabel} onClick={onBurger}>
        <Icon name="menu" />
      </button>
      <h1 id="title">{viewTitle(t, route.view)}</h1>
      {demo && (
        <span className="conn wait" id="conn" title={lang === "uz" ? "Sahifalardagi raqamlar namuna" : "The numbers on these pages are examples"}>
          <span className="dot" />
          <span id="conn-text">{lang === "uz" ? "Demo rejim" : "Demo mode"}</span>
        </span>
      )}
    </header>
  );
}
