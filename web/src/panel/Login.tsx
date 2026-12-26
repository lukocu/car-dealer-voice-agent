import { type FormEvent, useRef, useState } from "react";
import { logIn, type Problem } from "./api.ts";

const ERRORS: Record<Problem, string> = {
  "no-session": "To hasło nie pasuje. Spróbuj jeszcze raz.",
  blocked: "Za dużo błędnych prób. Spróbuj ponownie za 15 minut.",
  "not-ready": "Panel nie jest jeszcze gotowy. Hasło trzeba najpierw ustawić na komputerze salonu.",
  missing: "Nie udało się zalogować. Spróbuj ponownie za chwilę.",
  failure: "Nie udało się zalogować. Spróbuj ponownie za chwilę.",
};

export function Login({ expired, onEnter }: { expired: boolean; onEnter: () => void }) {
  const [error, setError] = useState("");
  const [waiting, setWaiting] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  async function send(event: FormEvent) {
    event.preventDefault();
    const field = input.current;
    if (!field || waiting) return;
    if (!field.value) {
      setError("Wpisz hasło.");
      return field.focus();
    }
    setWaiting(true);
    setError("");
    const answer = await logIn(field.value);
    if ("data" in answer) return onEnter();
    setWaiting(false);
    setError(ERRORS[answer.problem]);
    field.select();
  }

  return (
    <main className="login">
      <form className="login__card" method="post" noValidate onSubmit={send}>
        <h1>Rozmowy z&nbsp;klientami</h1>
        <p className="login__lead">
          {expired ? "Sesja się skończyła. Zaloguj się ponownie." : "Panel dla pracowników salonu."}
        </p>
        <label htmlFor="password">Hasło</label>
        <input
          ref={input}
          id="password"
          name="password"
          type="password"
          autoComplete="current-password"
          autoFocus
          aria-invalid={error !== ""}
          aria-describedby="login-error"
        />
        <p id="login-error" className="login__error" role="alert">
          {error}
        </p>
        <button type="submit" className="button" aria-disabled={waiting}>
          {waiting ? "Loguję" : "Zaloguj się"}
        </button>
      </form>
    </main>
  );
}
