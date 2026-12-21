import { QueryClient, QueryClientProvider, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { ApiError, SIGNED_OUT } from "./api";
import { BrowserRouter, Link, Route, Routes, useLocation } from "react-router";
import { browserLang, useWords, WordsProvider } from "./i18n";
import { AddLetter } from "./pages/AddLetter";
import { Home } from "./pages/Home";
import { LetterPage } from "./pages/Letter";
import { AskPage } from "./pages/Ask";
import { SearchPage } from "./pages/Search";
import { Settings } from "./pages/Settings";
import { SignIn } from "./pages/SignIn";
import { useMe } from "./queries";
import { ToastProvider } from "./ui";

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
  useEffect(() => {
    // A session can end anywhere: signed out on another device, or unused for 90 days.
    const ended = () => client.invalidateQueries({ queryKey: ["me"] });
    window.addEventListener(SIGNED_OUT, ended);
    return () => window.removeEventListener(SIGNED_OUT, ended);
  }, [client]);
  const signedOut = error instanceof ApiError && error.status === 401;
  return (
    <WordsProvider lang={me?.user.language ?? browserLang()}>
      <ToastProvider>
        <Layout signedOut={signedOut} />
      </ToastProvider>
    </WordsProvider>
  );
}

// The three places of the app. A letter, adding one and search belong to the letters.
const SECTIONS: [string, "letters" | "questions" | "settings", string[]][] = [
  ["/", "letters", ["/letters/", "/add", "/search"]],
  ["/ask", "questions", []],
  ["/settings", "settings", []],
];

function Layout({ signedOut }: { signedOut: boolean }) {
  const { t } = useWords();
  const main = useRef<HTMLElement>(null);
  const { pathname } = useLocation();
  const wide = pathname.startsWith("/letters/");
  useEffect(() => {
    // A new screen: start at its top, and let screen readers start there too.
    window.scrollTo({ top: 0 });
    main.current?.focus({ preventScroll: true });
  }, [pathname]);
  return (
    <>
      <a className="skip" href="#main">{t.skip}</a>
      <header id="top">
        <Link className="brand" to="/" aria-label="Helo"><img src="/icon.svg" alt="" width={26} height={26} /><span>Helo</span></Link>
        {signedOut ? null : (
          <nav aria-label="Helo">
            {SECTIONS.map(([to, word, also]) => {
              const here = pathname === to || also.some((p) => pathname.startsWith(p));
              return <Link key={to} to={to} aria-current={here ? "page" : undefined}>{t.nav[word]}</Link>;
            })}
          </nav>
        )}
      </header>
      <main id="main" ref={main} tabIndex={-1} className={wide ? "wide" : undefined}>
        {signedOut ? <SignIn /> : <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/add" element={<AddLetter />} />
          <Route path="/letters/:id" element={<LetterPage />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/ask" element={<AskPage />} />
          <Route path="*" element={<Home />} />
        </Routes>}
      </main>
    </>
  );
}
