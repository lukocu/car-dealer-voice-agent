import type { Notice } from "../conversation/screen.ts";

interface NoticeBoxProps {
  title: string;
  notice: Notice;
  problem: boolean;
  onAction: () => void;
}

export function NoticeBox({ title, notice, problem, onAction }: NoticeBoxProps) {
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
      <p>{notice.text}</p>
      <button type="button" className="button" data-main onClick={onAction}>
        {notice.action}
      </button>
    </div>
  );
}
