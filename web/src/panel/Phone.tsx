import { phoneText } from "./format.ts";

/** Zmyślony numer może do kogoś należeć, więc przykład nie dzwoni. */
export function Phone({ number, isExample }: { number: string; isExample: boolean }) {
  const text = phoneText(number);
  return isExample ? text : <a href={`tel:+48${number}`}>{text}</a>;
}
