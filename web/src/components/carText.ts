import type { Car } from "../conversation/conversation.ts";

const number = new Intl.NumberFormat("pl-PL", { useGrouping: "always" });

export const formatNumber = (value: number) => number.format(value);

export const carName = ({ brand, model }: Car) => `${brand} ${model}`;
