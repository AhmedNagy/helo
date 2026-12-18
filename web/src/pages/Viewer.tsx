// The pages of the letter: beside the text on a wide screen, in a window of their own on a phone.
// "Show in the letter" marks the place a fact came from (R8, rule 6).
import { useEffect, useRef, useState } from "react";
import { pageUrl } from "../api";
import { useWords } from "../i18n";
import type { Letter, Place } from "../types";

export type Point = Place & { at: number };

const wide = () => typeof matchMedia === "function" && matchMedia("(min-width: 1000px)").matches;

export function Viewer({ letter, spot }: { letter: Letter; spot: Point | null }) {
  const { t } = useWords();
  const dialog = useRef<HTMLDialogElement>(null);
  const sheets = useRef<HTMLDivElement>(null);
  const [inWindow, setInWindow] = useState(false);

  useEffect(() => {
    if (!spot) return;
    if (!wide()) setInWindow(true);
  }, [spot]);

  useEffect(() => {
    if (inWindow && dialog.current && !dialog.current.open) dialog.current.showModal();
  }, [inWindow]);

  useEffect(() => {
    if (!spot) return;
    const first = sheets.current?.querySelector(".spot");
    const still = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;
    first?.scrollIntoView?.({ block: "center", behavior: still ? "auto" : "smooth" });
  }, [spot, inWindow]);

  const content = (
    <div className="sheets" ref={sheets}>
      {letter.pages.length ? letter.pages.map((p) => (
        <div className="sheet" key={p.number} data-page={p.number} style={{ aspectRatio: `${p.width} / ${p.height}` }}>
          <img src={pageUrl(letter.id, p.number)} alt={t.view.pageAlt(p.number)} width={p.width} height={p.height} loading="lazy" />
          {spot?.page === p.number ? spot.boxes.map(([x = 0, y = 0, w = 0, h = 0], i) => (
            <div key={`${spot.at}-${i}`} className="spot"
              style={{ left: `${x * 100 - 0.4}%`, top: `${y * 100 - 0.2}%`, width: `${w * 100 + 0.8}%`, height: `${h * 100 + 0.4}%` }} />
          )) : null}
        </div>
      )) : <p className="muted">{letter.reading ? t.view.noPages : t.view.pagesLater}</p>}
    </div>
  );

  return (
    <div className="paper-place">
      <button className="big only-narrow" onClick={() => setInWindow(true)}>{t.view.seeLetter}</button>
      <aside className="side-paper" aria-label={t.view.theLetter}>{inWindow ? null : content}</aside>
      {inWindow ? (
        <dialog ref={dialog} className="viewer" aria-label={t.view.theLetter} onClose={() => setInWindow(false)}>
          <div className="bar-top"><button onClick={() => dialog.current?.close()}>{t.view.backToText}</button></div>
          {content}
        </dialog>
      ) : null}
    </div>
  );
}
