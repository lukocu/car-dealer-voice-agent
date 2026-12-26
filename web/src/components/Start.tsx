const EXAMPLES = [
  "Rodzinny SUV na benzynę do 80 tysięcy",
  "Małe auto do miasta z automatem",
  "Nie wiem, co wybrać, proszę o pomoc",
];

export function Start({ onStart }: { onStart: () => void }) {
  return (
    <div className="start">
      <h1>Opowiedz, jakiego auta szukasz</h1>
      <p className="start__hint">Możesz powiedzieć na przykład:</p>
      <ul className="examples">
        {EXAMPLES.map((example) => (
          <li key={example}>„{example}”</li>
        ))}
      </ul>
      <button type="button" className="button" data-main onClick={onStart}>
        Zacznij rozmowę
      </button>
    </div>
  );
}
