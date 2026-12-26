// jsdom nie ma układu strony, więc nie zna tych dwóch funkcji. Układ sprawdza `npm run e2e`.
window.matchMedia = () =>
  Object.assign(new EventTarget(), { matches: false }) as unknown as MediaQueryList;
Element.prototype.scrollTo = () => {};
