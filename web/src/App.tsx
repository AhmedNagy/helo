import { QueryClient, QueryClientProvider, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { ApiError, SIGNED_OUT } from "./api";
import { BrowserRouter, Link, Route, Routes, useLocation, useNavigationType } from "react-router";
import { browserLang, useWords, WordsProvider, type Lang } from "./i18n";
import { AddLetter } from "./pages/AddLetter";
import { FirstSetup } from "./pages/FirstSetup";
import { Home } from "./pages/Home";
import { LetterPage } from "./pages/Letter";
import { Letters } from "./pages/Letters";
import { AskPage } from "./pages/Ask";
import { SearchPage } from "./pages/Search";
import { Settings } from "./pages/Settings";
import { SignIn } from "./pages/SignIn";
import { useMe, useSetupState } from "./queries";
import { Icon, Loading, ToastProvider } from "./ui";

export function makeClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: true } } });
}

export function App({ client = makeClient() }: { client?: QueryClient }) {
  return (
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <Language />
      </BrowserRouter>
    </QueryClientProvider>
  );
}

function Language() {
  const { data: me, error } = useMe();
  const client = useQueryClient();
  const [chosen, speak] = useState<Lang>(browserLang);  // before signing in
  useEffect(() => {
    // A session can end anywhere: signed out on another device, or unused for 90 days.
    // Asking who is signed in is refused then too. That refusal must not ask again, or it would never end.
    const ended = () => { if (client.getQueryState(["me"])?.fetchStatus !== "fetching") client.invalidateQueries({ queryKey: ["me"] }); };
    window.addEventListener(SIGNED_OUT, ended);
    return () => window.removeEventListener(SIGNED_OUT, ended);
  }, [client]);
  const signedOut = error instanceof ApiError && error.status === 401;
  return (
    <WordsProvider lang={me?.user.language ?? chosen}>
      <ToastProvider>
        <Layout signedOut={signedOut} speak={speak} />
      </ToastProvider>
    </WordsProvider>
  );
}

// The places of the app, in the order people need them. On a phone they stand at the bottom, in reach of the thumb.
// Settings are rarely needed and stay apart. A letter and search belong to the letters.
const PLACES = [
  { to: "/", word: "todo", also: [] },
  { to: "/letters", word: "letters", also: ["/letters/", "/search"] },
  { to: "/add", word: "add", also: [] },
  { to: "/ask", word: "ask", also: [] },
] as const;

/** How far down each visited screen was, so that going back finds the same letter again. */
const places = new Map<string, number>();

/** Nobody is signed in: a new Helo is set up first. If that cannot be found out, signing in is offered. */
function Entrance({ speak }: { speak: (lang: Lang) => void }) {
  const { data, isPending } = useSetupState();
  if (isPending) return <Loading />;
  return data?.needed ? <FirstSetup here={data.here} speak={speak} /> : <SignIn />;
}

function Layout({ signedOut, speak }: { signedOut: boolean; speak: (lang: Lang) => void }) {
  const { t } = useWords();
  const main = useRef<HTMLElement>(null);
  const { pathname, key } = useLocation();
  const back = useNavigationType() === "POP";
  const wide = pathname.startsWith("/letters/");
  const here = useRef(key);
  useEffect(() => {
    window.history.scrollRestoration = "manual";
    const remember = () => places.set(here.current, window.scrollY);
    window.addEventListener("scroll", remember, { passive: true });
    return () => window.removeEventListener("scroll", remember);
  }, []);
  useEffect(() => { here.current = key; }, [key]);
  useEffect(() => {
    // A new screen starts at its top, going back returns to where the person was. Screen readers start at its content.
    window.scrollTo({ top: back ? places.get(key) ?? 0 : 0 });
    main.current?.focus({ preventScroll: true });
  }, [pathname]);  // only when the screen changes, not for a filter in the address
  return (
    <>
      <a className="skip" href="#main">{t.skip}</a>
      <header id="top">
        <Link className="brand" to="/" aria-label="Helo"><img src="/icon.svg" alt="" width={26} height={26} /><span>Helo</span></Link>
        {signedOut ? null : (
          <>
            <nav aria-label="Helo">
              {PLACES.map(({ to, word, also }) => {
                const here = pathname === to || also.some((p) => pathname.startsWith(p));
                return <Link key={to} to={to} className={word} aria-current={here ? "page" : undefined}><Icon name={word} /><span>{t.nav[word]}</span></Link>;
              })}
            </nav>
            <Link className="to-settings" to="/settings" aria-current={pathname === "/settings" ? "page" : undefined}><Icon name="settings" /><span>{t.nav.settings}</span></Link>
          </>
        )}
      </header>
      <main id="main" ref={main} tabIndex={-1} className={wide ? "wide" : undefined}>
        {signedOut ? <Entrance speak={speak} /> : <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/letters" element={<Letters />} />
          <Route path="/letters/:id" element={<LetterPage />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/add" element={<AddLetter />} />
          <Route path="/ask" element={<AskPage />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<Home />} />
        </Routes>}
      </main>
    </>
  );
}
