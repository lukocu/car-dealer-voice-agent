import type { ReactNode } from "react";

interface ControlsProps {
  muted: boolean;
  captionsOn: boolean;
  onMicrophone: () => void;
  onCaptions: () => void;
  onEnd: () => void;
}

const Icon = ({ children }: { children: ReactNode }) => (
  <svg viewBox="0 0 24 24" aria-hidden="true">
    {children}
  </svg>
);

const Slash = () => <path className="slash" d="M4 4l16 16" />;

export function Controls({ muted, captionsOn, onMicrophone, onCaptions, onEnd }: ControlsProps) {
  return (
    <div className="controls">
      <button type="button" data-main aria-pressed={!muted} onClick={onMicrophone}>
        <Icon>
          <rect x="9" y="3" width="6" height="11" rx="3" />
          <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
          <Slash />
        </Icon>
        Mikrofon
      </button>
      <button type="button" aria-pressed={captionsOn} onClick={onCaptions}>
        <Icon>
          <rect x="3" y="5" width="18" height="14" rx="3" />
          <path d="M7 12h4M14 12h3M7 15.5h7" />
          <Slash />
        </Icon>
        Napisy
      </button>
      <button type="button" onClick={onEnd}>
        <Icon>
          <path d="M6 6l12 12M18 6L6 18" />
        </Icon>
        Zakończ
      </button>
    </div>
  );
}
