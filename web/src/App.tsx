import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Controls } from "./components/Controls.tsx";
import { DetailsSummary } from "./components/DetailsSummary.tsx";
import { NoticeBox } from "./components/NoticeBox.tsx";
import { Results } from "./components/Results.tsx";
import { Start } from "./components/Start.tsx";
import { Transcript } from "./components/Transcript.tsx";
import { useKeptFocus } from "./components/useKeptFocus.ts";
import { PORTRAIT_PHONE, useMediaQuery } from "./components/useMediaQuery.ts";
import { VoiceMark } from "./components/VoiceMark.tsx";
import type { Access } from "./conversation/access.ts";
import { type Conversation, FINISHED } from "./conversation/conversation.ts";
import { findCurrentCar } from "./conversation/currentCar.ts";
import {
  type Action,
  AUDIO_BLOCKED,
  describeDetails,
  describeRemaining,
  describeScreen,
} from "./conversation/screen.ts";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/screen.css";
import "./styles/card.css";

interface AppProps {
  conversation: Conversation;
  access: Access;
}

export function App({ conversation, access }: AppProps) {
  const view = useSyncExternalStore(conversation.subscribe, conversation.getView);
  const entry = useSyncExternalStore(access.subscribe, access.getView);
  const { state, muted, captions, visibleCars, visibleOthers, audioBlocked, details } = view;
  const [captionsOn, setCaptionsOn] = useState(true);
  const portraitPhone = useMediaQuery(PORTRAIT_PHONE);
  const app = useRef<HTMLElement>(null);
  const keptFocus = useKeptFocus(app);
  const screen = describeScreen(view, entry);
  const summary = details && describeDetails(details);
  const started = state !== "start";
  const hasCars = visibleCars.length > 0;
  const finished = FINISHED.includes(state);
  const act = (kind: Action["kind"]) => void (kind === "start" ? conversation.start() : access.check());

  // Skończona rozmowa mogła być ostatnią z tego linku.
  useEffect(() => {
    if (finished) void access.check();
  }, [finished, access]);

  const panel = (
    <section key="panel" className="panel" aria-label="Rozmowa">
      {started || screen.notice ? (
        <>
          <h1 className="sr-only">Rozmowa o autach</h1>
          {summary && <DetailsSummary summary={summary} saved={details.state === "saved"} />}
          {(captions.length > 0 || !screen.notice) && <Transcript captions={captions} />}
          {screen.notice ? (
            <NoticeBox
              title={screen.label}
              notice={screen.notice}
              problem={state !== "ended"}
              onAction={act}
            />
          ) : (
            <>
              {hasCars && (
                <div className="voice" aria-hidden="true">
                  <VoiceMark />
                  {screen.label}
                </div>
              )}
              {audioBlocked && (
                <div className="sound">
                  <p>{AUDIO_BLOCKED}</p>
                  <button type="button" className="button" onClick={conversation.enableAudio}>
                    Włącz dźwięk
                  </button>
                </div>
              )}
              <Controls
                muted={muted}
                captionsOn={captionsOn}
                onMicrophone={conversation.toggleMute}
                onCaptions={() => setCaptionsOn(!captionsOn)}
                onEnd={conversation.end}
              />
            </>
          )}
        </>
      ) : (
        <Start
          ready={entry.state === "active"}
          remaining={describeRemaining(entry)}
          onStart={conversation.start}
        />
      )}
    </section>
  );
  const results = (
    <Results
      key="results"
      cars={visibleCars}
      others={visibleOthers}
      currentId={screen.notice ? null : findCurrentCar(view)}
      bookableIds={started && !screen.notice ? view.knownIds : []}
      waiting={state === "connecting"}
      onBook={conversation.bookDrive}
      onAsk={conversation.askAbout}
      screen={screen}
      started={started}
    />
  );

  return (
    <main
      ref={app}
      className="app"
      data-state={state}
      data-cars={hasCars}
      data-notice={Boolean(screen.notice)}
      data-details={details?.state}
      data-captions={captionsOn ? "on" : "off"}
      {...keptFocus}
    >
      <p className="sr-only" role="status" aria-live="polite" aria-atomic="false">
        <span>{screen.announcement}</span>
        {/* Osobno, żeby zmiana stanu rozmowy nie czytała tych danych od nowa. */}
        {summary && <span key={summary.announcement}> {summary.announcement}</span>}
      </p>
      <p className="ai-note">
        <strong>Rozmawiasz z asystentem AI</strong>
        Może się mylić. Szczegóły potwierdzi salon.
      </p>
      {/* Klawisz Tab idzie tak, jak wygląda ekran: na telefonie auta są nad rozmową. */}
      {portraitPhone ? [results, panel] : [panel, results]}
    </main>
  );
}
