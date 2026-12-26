import { isCount, isObject } from "./cars.ts";
import type { Drive } from "./conversation.ts";

export interface DriveMessage {
  version: number;
  drive: Drive | null;
}

const isText = (value: unknown): value is string => typeof value === "string" && value.trim() !== "";

function readDrive(value: unknown): Drive | null {
  if (!isObject(value)) return null;
  const { state, car_id, car, term, name, phone } = value;
  if (!isCount(car_id) || !isText(car) || !isText(term) || !isText(name)) return null;
  const details = { car_id, car, term, name };
  // Zapisana jazda nie ma numeru, nawet gdyby przyszedł.
  if (state === "saved") return { state, ...details };
  if (state !== "to_confirm" || typeof phone !== "string" || !/^\d{9}$/.test(phone)) return null;
  return { state, ...details, phone };
}

/** Zwraca `null`, gdy choć jedno pole się nie zgadza. */
export function parseDrive(payload: string): DriveMessage | null {
  let message: unknown;
  try {
    message = JSON.parse(payload);
  } catch {
    return null;
  }
  if (!isObject(message) || !isCount(message.version)) return null;
  const { version } = message;
  if (message.drive === null) return { version, drive: null };
  const drive = readDrive(message.drive);
  return drive && { version, drive };
}
