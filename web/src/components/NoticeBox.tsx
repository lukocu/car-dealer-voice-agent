import type { Action, Notice } from "../conversation/screen.ts";

interface NoticeBoxProps {
  title: string;
  notice: Notice;
  problem: boolean;
  onAction: (kind: Action["kind"]) => void;
}

export function NoticeBox({ title, notice, problem, onAction }: NoticeBoxProps) {
  const { text, action } = notice;
  return (
    <div className="notice">
      <h2 className="notice__title">
        {problem && (
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="12" r="9" />
            <path d="M12 7.5v5.5M12 16.5v.01" />
          </svg>
        )}
        {title}
      </h2>
      <p>{text}</p>
      {action && (
        <button type="button" className="button" data-main onClick={() => onAction(action.kind)}>
          {action.text}
        </button>
      )}
    </div>
  );
}
