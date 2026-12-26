interface StateBoxProps {
  title: string;
  text?: string;
  onRetry?: () => void;
}

/** Wczytywanie, pusta lista, brak rozmowy i awaria. */
export function StateBox({ title, text, onRetry }: StateBoxProps) {
  return (
    <div className="state" role="status">
      <h2>{title}</h2>
      {text && <p>{text}</p>}
      {onRetry && (
        <button type="button" className="button" onClick={onRetry}>
          Spróbuj ponownie
        </button>
      )}
    </div>
  );
}
