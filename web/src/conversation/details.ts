import { isCount, isObject } from "./cars.ts";
import type { ContactFields, Details, DriveFields } from "./conversation.ts";

export interface DetailsMessage {
  version: number;
  details: Details | null;
}

type Subject = Omit<ContactFields, "name"> | Omit<DriveFields, "name">;

const isText = (value: unknown): value is string => typeof value === "string" && value.trim() !== "";

/** Pola, którymi jazda różni się od prośby o kontakt. */
function readSubject({ kind, car_id, car, term, matter }: Record<string, unknown>): Subject | null {
  if (kind === "drive" && isCount(car_id) && isText(car) && isText(term)) return { kind, car_id, car, term };
  return kind === "contact" && isText(matter) ? { kind, matter } : null;
}

function readDetails(value: unknown): Details | null {
  if (!isObject(value)) return null;
  const { state, name, phone } = value;
  const subject = readSubject(value);
  if (!subject || !isText(name)) return null;
  // Po zapisie nie ma numeru, nawet gdyby przyszedł.
  if (state === "saved") return { state, ...subject, name };
  if (state !== "to_confirm" || typeof phone !== "string" || !/^\d{9}$/.test(phone)) return null;
  return { state, ...subject, name, phone };
}

/** Zwraca `null`, gdy choć jedno pole się nie zgadza. */
export function parseDetails(payload: string): DetailsMessage | null {
  let message: unknown;
  try {
    message = JSON.parse(payload);
  } catch {
    return null;
  }
  if (!isObject(message) || !isCount(message.version)) return null;
  const { version } = message;
  if (message.details === null) return { version, details: null };
  const details = readDetails(message.details);
  return details && { version, details };
}
