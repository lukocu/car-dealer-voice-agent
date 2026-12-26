import { useLayoutEffect, useRef } from "react";
import type { Caption } from "../conversation/conversation.ts";

const END_MARGIN_PX = 8;

/** Twarda spacja trzyma razem kwoty, jednostki i krótkie słowa, np. „52 000 zł” i „z 2015”. */
const keepTogether = (text: string) =>
  text.replace(/(\d) (?=\d|km|zł)/g, "$1\u00a0").replace(/(^| )([aiouwz]) /gi, "$1$2\u00a0");

/** Napisy idą za głosem. Gdy klient je przewinie, czekają do następnej wypowiedzi. */
export function Transcript({ captions }: { captions: readonly Caption[] }) {
  const list = useRef<HTMLUListElement>(null);
  const following = useRef(true);
  const lastId = captions.at(-1)?.id;

  useLayoutEffect(() => {
    following.current = true;
  }, [lastId]);

  useLayoutEffect(() => {
    if (list.current && following.current) list.current.scrollTop = list.current.scrollHeight;
  }, [captions]);

  return (
    <ul
      ref={list}
      className="transcript"
      aria-label="Napisy rozmowy"
      // Długą rozmowę można przewinąć też klawiaturą.
      tabIndex={0}
      onScroll={({ currentTarget: { scrollHeight, scrollTop, clientHeight } }) => {
        following.current = scrollHeight - scrollTop - clientHeight < END_MARGIN_PX;
      }}
    >
      {captions.map(({ id, speaker, text }) => (
        <li key={id} className={`line line--${speaker}`}>
          <span className="line__who">{speaker === "agent" ? "Asystent AI" : "Ty"}</span>
          <p className="line__text">
            {keepTogether(text)
              .split(" ")
              .map((word, position) => (
                // Słowa tylko dochodzą na końcu, więc miejsce jest stałym kluczem.
                <span key={position} className="line__word">
                  {position ? ` ${word}` : word}
                </span>
              ))}
          </p>
        </li>
      ))}
    </ul>
  );
}
