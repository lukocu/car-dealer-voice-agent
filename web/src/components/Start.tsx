const EXAMPLES = [
  "Rodzinny SUV na benzynę do 80 tysięcy",
  "Małe auto do miasta z automatem",
  "Nie wiem, co wybrać, proszę o pomoc",
];

interface StartProps {
  /** Dopóki link nie jest sprawdzony, nie ma czego zaczynać. */
  ready: boolean;
  remaining: string | null;
  onStart: () => void;
}

export function Start({ ready, remaining, onStart }: StartProps) {
  return (
    <div className="start">
      <h1>Opowiedz, jakiego auta szukasz</h1>
      <p className="start__hint">Możesz powiedzieć na przykład:</p>
      <ul className="examples">
        {EXAMPLES.map((example) => (
          <li key={example}>„{example}”</li>
        ))}
      </ul>
      <button type="button" className="button" data-main disabled={!ready} onClick={onStart}>
        {ready ? "Zacznij rozmowę" : "Sprawdzam link"}
      </button>
      {/* Miejsce czeka na tekst, żeby przycisk nie podskoczył. */}
      <p className="start__remaining">{remaining ?? "\u00a0"}</p>
    </div>
  );
}
