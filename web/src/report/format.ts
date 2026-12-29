/** Liczba po polsku. Zapis jest taki sam jak w pliku na GitHub. */
export const number = (value: number, places = 0): string =>
  value.toFixed(places).replace(".", ",").replace("-", "−");

/** Najwyżej jedno miejsce po przecinku, bez zbędnego zera. */
export const percent = (share: number): string => `${number(share * 100, 1).replace(/,0$/, "")}%`;

export const usd = (value: number): string => `${number(value, 2)} USD`;

export const day = (value: string): string =>
  new Date(`${value}T12:00:00`).toLocaleDateString("pl-PL", { day: "numeric", month: "long", year: "numeric" });
