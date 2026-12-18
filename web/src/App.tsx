import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { BrowserRouter, Link, Route, Routes, useLocation } from "react-router";
import { browserLang, useWords, WordsProvider } from "./i18n";
import { AddLetter } from "./pages/AddLetter";
import { Home } from "./pages/Home";
import { LetterPage } from "./pages/Letter";
import { Settings } from "./pages/Settings";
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
  const me = useMe().data;
  return (
    <WordsProvider lang={me?.user.language ?? browserLang()}>
      <ToastProvider>
        <Layout />
      </ToastProvider>
    </WordsProvider>
  );
}

function Layout() {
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
        <Link className="brand" to="/"><img src="/icon.svg" alt="" width={22} height={22} />Helo</Link>
        <nav aria-label="Helo"><Link to="/settings">{t.settings}</Link></nav>
      </header>
      <main id="main" ref={main} tabIndex={-1} className={wide ? "wide" : undefined}>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/add" element={<AddLetter />} />
          <Route path="/letters/:id" element={<LetterPage />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<Home />} />
        </Routes>
      </main>
    </>
  );
}
