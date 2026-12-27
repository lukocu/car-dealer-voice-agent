import type { CalendarStatus } from "./api.ts";
import { missingDrivesText, MOVE_PROBLEM_TEXT, shortTermText } from "./format.ts";

/** Problemy z kalendarzem. Gdy ich nie ma, nic nie zajmuje miejsca. */
export function CalendarNotice({ status }: { status: CalendarStatus | null }) {
  if (!status) return null;
  const { waiting, out_of_date, changes_refused, refused_moves } = status;
  return (
    <>
      <div className="list__alerts" role="status">
        {(waiting > 0 || out_of_date) && (
          <p>
            {waiting > 0 && `${missingDrivesText(waiting)} `}
            {out_of_date
              ? "Nie mam połączenia z kalendarzem, więc przeniesienia i odwołania jazd jeszcze nie dotarły."
              : "Program próbuje ponownie."}
          </p>
        )}
        {changes_refused && (
          <p>
            Google nie przyjmuje części zmian w kalendarzu, więc mogą w nim zostać stare terminy i dane klientów.
            Sprawdź, czy program nadal ma prawo zmieniać wydarzenia.
          </p>
        )}
      </div>
      {refused_moves.length > 0 && (
        <section className="refused" aria-labelledby="refused-title">
          <h2 id="refused-title">Tych jazd nie da się przenieść</h2>
          <ul>
            {refused_moves.map((move) => (
              <li key={move.car_name + move.starts_at}>
                <strong>{move.car_name}</strong> Zostaje {shortTermText(move.starts_at)}, bo{" "}
                {MOVE_PROBLEM_TEXT[move.reason]}.
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
