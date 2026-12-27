/** Pytania do serwera. Odpowiedzi zostają tylko w pamięci otwartej strony. */

/** Co stało się z jazdą po rozmowie, np. w kalendarzu pracownika. */
export type DriveState = "booked" | "moved" | "cancelled";

export interface DriveTerm {
  car_name: string;
  starts_at: string;
  state: DriveState;
}

export type Level = "hot" | "warm" | "cold" | "unclear";
export type Reason =
  | "price"
  | "no_car"
  | "no_slot"
  | "thinking"
  | "wants_person"
  | "only_asking"
  | "cut_off"
  | "not_said"
  | "other";

/** Ocena na liście: bez zdań o kliencie. */
export interface RatingLabel {
  level: Level;
  reason: Reason | null;
}

export interface Rating extends RatingLabel {
  basis: string | null;
  reason_detail: string | null;
  by_ai: boolean;
}

export interface ConversationRow {
  id: number;
  started_at: string;
  ended_at: string;
  first_words: string;
  drives: DriveTerm[];
  has_contact: boolean;
  is_example: boolean;
  /** `null`, dopóki rozmowa nie jest oceniona. */
  rating: RatingLabel | null;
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
  contacts: ContactRequest[];
  is_example: boolean;
  rating: Rating | null;
}

/** Prośba o kontakt na liście: bez telefonu. */
export interface ContactRow {
  id: number;
  client_name: string;
  matter: string;
  created_at: string;
  conversation_id: number | null;
  is_example: boolean;
}

export interface ContactRequest extends ContactRow {
  phone: string;
  handled_at: string | null;
}

export type MoveProblem =
  | "past"
  | "not_full_hour"
  | "closed"
  | "all_day"
  | "car_busy"
  | "client_busy"
  | "full";

/** Jazda, której nie dało się przenieść. Podany termin nadal obowiązuje. */
export interface RefusedMove {
  car_name: string;
  starts_at: string;
  reason: MoveProblem;
}

export interface CalendarStatus {
  enabled: boolean;
  /** Jazdy, które za długo nie mają wpisu w kalendarzu. */
  waiting: number;
  out_of_date: boolean;
  /** Google odrzuca część zmian, także usuwanie danych klientów. */
  changes_refused: boolean;
  refused_moves: RefusedMove[];
}

export type LinkState = "active" | "used_up" | "expired" | "disabled";

export interface AccessLink {
  id: number;
  label: string;
  created_at: string;
  expires_at: string;
  state: LinkState;
  /** Liczba rozmów, które można jeszcze zacząć. */
  remaining: number;
}

/** Kod przychodzi tylko raz, zaraz po utworzeniu. */
export interface NewLink extends AccessLink {
  code: string;
}

/** `no-session` przy logowaniu oznacza zły PIN. */
export type Problem = "no-session" | "blocked" | "missing" | "not-ready" | "failure";
export type Answer<T> = { data: T } | { problem: Problem };

const ADDRESS = "/api/staff";
const TIMEOUT_MS = 15_000;
// Ten sam tekst wysyła app/staff_api.py. Awaria bazy ma ten sam kod 503, ale inny tekst.
const NO_PIN_SET = "Panel nie ma jeszcze PIN-u";

async function findProblem(response: Response): Promise<Problem> {
  if (response.status === 401) return "no-session";
  if (response.status === 404) return "missing";
  if (response.status === 429) return "blocked";
  const { detail } = (await response.json()) as { detail?: unknown };
  return detail === NO_PIN_SET ? "not-ready" : "failure";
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

const send = <T = void>(method: "POST" | "PUT", path: string, body: object) =>
  ask<T>(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

export const logIn = (pin: string) => send("POST", "/login", { pin });

export const logOut = () => ask<void>("/logout", { method: "POST" });
export const listConversations = () => ask<ConversationRow[]>("/conversations");
export const readConversation = (id: number) => ask<Conversation>(`/conversations/${id}`);
export const readCalendar = () => ask<CalendarStatus>("/calendar");
export const listContacts = () => ask<ContactRow[]>("/contacts");
export const readContact = (id: number) => ask<ContactRequest>(`/contacts/${id}`);
export const setContactHandled = (id: number, handled: boolean) =>
  send("PUT", `/contacts/${id}/handled`, { handled });
export const listLinks = () => ask<AccessLink[]>("/links");
export const createLink = (label: string) => send<NewLink>("POST", "/links", { label });
export const disableLink = (id: number) => ask<void>(`/links/${id}/disabled`, { method: "PUT" });
