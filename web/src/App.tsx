import { useRef, useState, useSyncExternalStore } from "react";
import { Controls } from "./components/Controls.tsx";
import { DetailsSummary } from "./components/DetailsSummary.tsx";
import { NoticeBox } from "./components/NoticeBox.tsx";
import { Results } from "./components/Results.tsx";
import { Start } from "./components/Start.tsx";
import { Transcript } from "./components/Transcript.tsx";
import { useKeptFocus } from "./components/useKeptFocus.ts";
import { PORTRAIT_PHONE, useMediaQuery } from "./components/useMediaQuery.ts";
import { VoiceMark } from "./components/VoiceMark.tsx";
import type { Conversation } from "./conversation/conversation.ts";
import { findCurrentCar } from "./conversation/currentCar.ts";
import { AUDIO_BLOCKED, describeDetails, describeScreen } from "./conversation/screen.ts";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/screen.css";
import "./styles/card.css";

export function App({ conversation }: { conversation: Conversation }) {
  const view = useSyncExternalStore(conversation.subscribe, conversation.getView);
  const { state, muted, captions, visibleCars, audioBlocked, details } = view;
  const [captionsOn, setCaptionsOn] = useState(true);
  const portraitPhone = useMediaQuery(PORTRAIT_PHONE);
  const app = useRef<HTMLElement>(null);
  const keptFocus = useKeptFocus(app);
  const screen = describeScreen(view);
  const summary = details && describeDetails(details);
  const started = state !== "start";
  const hasCars = visibleCars.length > 0;

  const panel = (
    <section key="panel" className="panel" aria-label="Rozmowa">
      {started ? (
        <>
          <h1 className="sr-only">Rozmowa o autach</h1>
          {summary && <DetailsSummary summary={summary} saved={details.state === "saved"} />}
          {(captions.length > 0 || !screen.notice) && <Transcript captions={captions} />}
          {screen.notice ? (
            <NoticeBox
              title={screen.label}
              notice={screen.notice}
              problem={state !== "ended"}
              onAction={conversation.start}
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
        <Start onStart={conversation.start} />
      )}
    </section>
  );
  const results = (
    <Results
      key="results"
      cars={visibleCars}
      currentId={screen.notice ? null : findCurrentCar(view)}
      bookableIds={started && !screen.notice ? view.knownIds : []}
      waiting={state === "connecting"}
      onBook={conversation.bookDrive}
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
