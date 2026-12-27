import { isObject } from "./cars.ts";
import { TRIAL_ADDRESS } from "./trial.ts";

/** Czy z tego adresu można teraz zacząć rozmowę. */
export type AccessState =
  | "checking"
  | "active"
  | "missing"
  | "invalid"
  | "expired"
  | "used_up"
  | "busy"
  | "offline";

export interface AccessView {
  state: AccessState;
  /** `null` w rozmowie próbnej i wtedy, gdy liczby jeszcze nie znamy. */
  remaining: number | null;
  trial: boolean;
}

/** Wejście niezależne od serwera: ekran nie wie, czy to prawdziwy link, czy test. */
export interface Access {
  getView(): AccessView;
  subscribe(listener: () => void): () => void;
  check(): Promise<void>;
}

export interface Session {
  url: string;
  token: string;
}

/** Serwer nie pozwolił zacząć. Powód jest już w widoku wejścia. */
export class AccessRefused extends Error {}

const CODE_START = "#kod=";
const ANSWER_LIMIT_MS = 10_000;
const REFUSALS: readonly string[] = ["invalid", "expired", "used_up", "busy"] satisfies AccessState[];
// Serwer nie przyjął samego kształtu kodu, na przykład bardzo długiego.
const BAD_CODE = [413, 422];

export class AccessStore {
  #view: AccessView = { state: "checking", remaining: null, trial: false };
  readonly #listeners = new Set<() => void>();

  readonly getView = (): AccessView => this.#view;

  readonly subscribe = (listener: () => void): (() => void) => {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  };

  protected update(change: Partial<AccessView>): void {
    this.#view = { ...this.#view, ...change };
    for (const listener of this.#listeners) listener();
  }
}

type Entry = { trial: true } | { trial: false; code: string };

/** Kod zostaje w adresie, żeby działało odświeżenie strony. Serwer i jego log go nie widzą. */
function readEntry(): Entry {
  const { hash } = window.location;
  if (hash === TRIAL_ADDRESS.slice(1)) return { trial: true };
  return { trial: false, code: hash.startsWith(CODE_START) ? hash.slice(CODE_START.length) : "" };
}

const post = (address: string, code: string, signal?: AbortSignal) =>
  fetch(address, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code }),
    signal,
  });

const isRefusal = (value: unknown): value is AccessState => REFUSALS.includes(value as string);

async function askAboutCode(code: string, signal: AbortSignal): Promise<Partial<AccessView>> {
  const response = await post("/api/link", code, signal);
  if (BAD_CODE.includes(response.status)) return { state: "invalid" };
  const answer: unknown = response.ok ? await response.json() : null;
  if (!isObject(answer) || typeof answer.remaining !== "number") return { state: "offline" };
  const { state, remaining } = answer;
  return state === "active" || isRefusal(state) ? { state, remaining } : { state: "offline" };
}

/** Wejście z adresu strony: `/#kod=…` dla klienta, `/#proba` dla pracownika. */
export class LinkAccess extends AccessStore implements Access {
  readonly #openLogin: () => void;
  #checks = 0;

  constructor(openLogin = () => window.location.replace("/panel/")) {
    super();
    this.#openLogin = openLogin;
    // Inny link wklejony w tej samej karcie nie wczytuje strony od nowa.
    window.addEventListener("hashchange", () => void this.check());
    void this.check();
  }

  readonly check = async (): Promise<void> => {
    const number = ++this.#checks;
    const entry = readEntry();
    const { trial } = entry;
    if (!entry.trial && !entry.code) return this.update({ state: "missing", remaining: null, trial });
    this.update({ state: "checking", remaining: null, trial });
    let answer: Partial<AccessView>;
    try {
      const signal = AbortSignal.timeout(ANSWER_LIMIT_MS);
      if (entry.trial) {
        const { ok, status } = await fetch("/api/staff/session", { signal });
        if (status === 401 && number === this.#checks) return this.#openLogin();
        answer = { state: ok ? "active" : "offline" };
      } else {
        answer = await askAboutCode(entry.code, signal);
      }
    } catch {
      answer = { state: "offline" };
    }
    // Odpowiedź o poprzednim linku albo starszym pytaniu już nic nie znaczy.
    if (number === this.#checks) this.update(answer);
  };

  /** Zajmuje miejsce na rozmowę. Odmowa trafia do widoku. */
  readonly requestSession = async (): Promise<Session> => {
    const entry = readEntry();
    const signal = AbortSignal.timeout(ANSWER_LIMIT_MS);
    const response = await (entry.trial
      ? fetch("/api/staff/session", { method: "POST", signal })
      : post("/api/session", entry.code, signal));
    if (entry.trial && response.status === 401) {
      this.#openLogin();
      throw new AccessRefused();
    }
    const answer: unknown = response.ok || response.status === 409 ? await response.json() : null;
    if (response.status === 409 && isObject(answer) && isRefusal(answer.detail)) {
      // Starsze sprawdzenie nie może teraz wrócić z odpowiedzią „można zacząć”.
      this.#checks++;
      this.update({ state: answer.detail, remaining: null, trial: false });
      throw new AccessRefused();
    }
    if (!response.ok) throw new Error(`Serwer odpowiedział kodem ${response.status}`);
    if (!isObject(answer)) throw new Error("Zła odpowiedź serwera");
    const { server_url: url, participant_token: token } = answer;
    if (typeof url !== "string" || typeof token !== "string") throw new Error("Zła odpowiedź serwera");
    return { url, token };
  };
}
