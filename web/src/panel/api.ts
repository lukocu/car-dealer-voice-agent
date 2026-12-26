/** Pytania do serwera. Odpowiedzi zostają tylko w pamięci otwartej strony. */

export interface DriveTerm {
  car_name: string;
  starts_at: string;
}

export interface ConversationRow {
  id: number;
  started_at: string;
  ended_at: string;
  first_words: string;
  drives: DriveTerm[];
  is_example: boolean;
}

export interface BookedDrive extends DriveTerm {
  client_name: string;
  phone: string;
}

export interface Message {
  role: "client" | "assistant";
  text: string;
  at: string;
  interrupted: boolean;
}

export interface Conversation {
  id: number;
  started_at: string;
  ended_at: string;
  messages: Message[];
  drives: BookedDrive[];
  is_example: boolean;
}

/** `no-session` przy logowaniu oznacza złe hasło. */
export type Problem = "no-session" | "blocked" | "missing" | "not-ready" | "failure";
export type Answer<T> = { data: T } | { problem: Problem };

const ADDRESS = "/api/staff";
const TIMEOUT_MS = 15_000;
// Ten sam tekst wysyła app/staff_api.py. Awaria bazy ma ten sam kod 503, ale inny tekst.
const NO_PASSWORD_SET = "Panel nie ma jeszcze hasła";

async function findProblem(response: Response): Promise<Problem> {
  if (response.status === 401) return "no-session";
  if (response.status === 404) return "missing";
  if (response.status === 429) return "blocked";
  const { detail } = (await response.json()) as { detail?: unknown };
  return detail === NO_PASSWORD_SET ? "not-ready" : "failure";
}

async function ask<T>(path: string, options: RequestInit = {}): Promise<Answer<T>> {
  try {
    const response = await fetch(ADDRESS + path, {
      ...options,
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    if (!response.ok) return { problem: await findProblem(response) };
    return { data: (response.status === 204 ? undefined : await response.json()) as T };
  } catch {
    // Brak internetu, za długie czekanie albo odpowiedź, która nie jest z naszego serwera.
    return { problem: "failure" };
  }
}

export const logIn = (password: string) =>
  ask<void>("/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password }),
  });

export const logOut = () => ask<void>("/logout", { method: "POST" });
export const listConversations = () => ask<ConversationRow[]>("/conversations");
export const readConversation = (id: number) => ask<Conversation>(`/conversations/${id}`);
