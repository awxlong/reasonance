export type Route =
  | { screen: "create" }
  | { screen: "song"; id: string }
  | { screen: "quiz"; id: string };

export function parseRoute(hash: string): Route {
  const m = hash.match(/^#\/song\/([\w-]+)(\/quiz)?$/);
  if (!m) return { screen: "create" };
  return m[2] ? { screen: "quiz", id: m[1]! } : { screen: "song", id: m[1]! };
}

export function href(route: Route): string {
  if (route.screen === "create") return "#/";
  return route.screen === "song" ? `#/song/${route.id}` : `#/song/${route.id}/quiz`;
}

export function go(route: Route): void {
  window.location.hash = href(route);
}
