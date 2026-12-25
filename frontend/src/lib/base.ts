/* Where on the site the panel lives. Here it is under /marketing (the site's home page is the company's operations
   centre): its pages, its API and its files all start with that prefix, and nginx passes them to Django without it.
   The prefix is the build's own (vite.config.ts: PANEL_PREFIX), read back from where the page's files are served. */
export const PREFIX = import.meta.env.BASE_URL.replace(/\/static\/panel\/?$/, "");

/** A path of the panel's server ("/api/…", "/login/") as the browser must ask for it. */
export function at(path: string): string {
  return path.startsWith("/") ? PREFIX + path : path;
}
