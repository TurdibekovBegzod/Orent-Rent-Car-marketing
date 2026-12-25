/** The panel — the site's home page — and its sign-in page (Django serves both: backend/panel). */
export const PANEL = "/";
export const SIGN_IN = "/login/";

/* Leaving the page — one object, so tests can watch where a page sends the person (jsdom does not navigate). */
export const navigate = {
  to(url: string): void {
    window.location.assign(url);
  },
  replace(url: string): void {
    window.location.replace(url);
  },
  reload(): void {
    window.location.reload();
  },
};

/** Where to go after signing in: the panel (the home page, with its own ?query or #page from ?next=), never another
 *  page of the site, the sign-in page or another site (no "//host", no backslash, which a browser reads as a slash). */
export function nextPath(search: string = window.location.search): string {
  const wanted = new URLSearchParams(search).get("next") || PANEL;
  return /^\/(?:[?#][^\s\\]*)?$/.test(wanted) ? wanted : PANEL;
}

/** The sign-in page, then back here. */
export function signInPath(): string {
  return `${SIGN_IN}?next=${encodeURIComponent(window.location.pathname + window.location.search)}`;
}
