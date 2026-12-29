import { useEffect, useRef, useState } from "react";
import CreateScreen from "./components/CreateScreen";
import HealthBanner from "./components/HealthBanner";
import ProgressScreen from "./components/ProgressScreen";
import QuizScreen from "./components/QuizScreen";
import SongScreen from "./components/SongScreen";
import { useHealth, useTheme } from "./hooks";
import { api } from "./api";
import { PROGRESS_CHANGED } from "./review";
import { href, parseRoute, type Route } from "./route";

export default function App() {
  const [route, setRoute] = useState<Route>(() => parseRoute(window.location.hash));
  const { theme, toggle } = useTheme();
  const health = useHealth();
  const mainRef = useRef<HTMLElement>(null);
  const [dueCount, setDueCount] = useState(0);

  useEffect(() => {
    const onHash = () => setRoute(parseRoute(window.location.hash));
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  // Reviews due, for the header; checked again on every screen change.
  useEffect(() => {
    const refresh = () => { api.progress().then((p) => setDueCount(p.due.length)).catch(() => setDueCount(0)); };
    refresh();
    window.addEventListener(PROGRESS_CHANGED, refresh);
    return () => window.removeEventListener(PROGRESS_CHANGED, refresh);
  }, [route]);

  // On a screen change, move focus to the new screen's heading for keyboard and screen-reader users.
  useEffect(() => {
    window.scrollTo(0, 0);
    const h1 = mainRef.current?.querySelector("h1");
    if (h1) {
      h1.setAttribute("tabindex", "-1");
      h1.focus({ preventScroll: true });
    }
  }, [route.screen, (route as { id?: string }).id]);

  return (
    <>
      <a className="skip-link" href="#main">Skip to content</a>
      <header className="topbar">
        <a className="brand" href="#/">
          <img className="brand-mark" src="/logo.png" alt="" aria-hidden="true" />
          Reasonance
        </a>
        <nav className="topnav" aria-label="Main">
          <a className="nav" href={href({ screen: "progress" })} aria-current={route.screen === "progress" ? "page" : undefined}>
            My progress
            {dueCount > 0 && <span className="count">{dueCount} due<span className="visually-hidden"> for review</span></span>}
          </a>
          <button className="quiet" onClick={toggle} aria-label={`Switch to ${theme === "light" ? "dark" : "light"} mode`}>
            <span aria-hidden="true">{theme === "light" ? "☾" : "☀"}</span>
            {theme === "light" ? "Dark" : "Light"}
          </button>
        </nav>
      </header>
      <main id="main" ref={mainRef}>
        <HealthBanner {...health} />
        {route.screen === "create" && <CreateScreen />}
        {route.screen === "progress" && <ProgressScreen />}
        {route.screen === "song" && <SongScreen id={route.id} onProblem={health.check} />}
        {route.screen === "quiz" && <QuizScreen id={route.id} />}
      </main>
    </>
  );
}
