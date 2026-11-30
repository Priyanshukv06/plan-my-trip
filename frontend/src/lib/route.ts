/** The app has two screens; a full router would be more code than it saves. */
export type Route = { name: "planner" } | { name: "shared"; slug: string };

const SHARED = /^\/t\/([A-Za-z0-9_-]{8,32})\/?$/;

export function parseRoute(pathname: string): Route {
  const match = SHARED.exec(pathname);
  return match ? { name: "shared", slug: match[1]! } : { name: "planner" };
}
