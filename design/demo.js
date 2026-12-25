// Odgrywa rozmowę z demo-data.js i pokazuje stany ekranu. Bez mikrofonu, dźwięku i internetu.
(() => {
  const { conversation, cars } = window.DEMO_DATA;
  const LABELS = {
    start: "Gotowy do rozmowy",
    connecting: "Łączę",
    listening: "Słucham",
    thinking: "Sprawdzam auta",
    speaking: "Mówię",
    denied: "Brak zgody na mikrofon",
    error: "Połączenie przerwane",
    ended: "Rozmowa zakończona",
  };
  const DEFAULT_HINT = "Tu pojawią się auta, o których opowie asystent.";
  const HINTS = {
    connecting: "Zezwól na mikrofon, jeśli przeglądarka o to zapyta.",
    speaking: "Możesz przerwać w każdej chwili.",
    muted: "Włącz go, żeby asystent Cię słyszał.",
  };
  // Sytuacje, w których rozmowa stoi: komunikat zastępuje znak głosu i przyciski.
  const NOTICES = {
    denied: {
      text: "Bez mikrofonu asystent Cię nie usłyszy. Zezwól na niego w ustawieniach strony, obok jej adresu.",
      action: "Spróbuj ponownie",
      run: () => play(),
    },
    error: {
      text: "Sprawdź internet i połącz się ponownie.",
      action: "Połącz ponownie",
      run: () => reconnect(),
    },
    ended: {
      text: "Dziękujemy za rozmowę.",
      action: "Zacznij nową rozmowę",
      run: () => play(),
    },
  };
  const WORD_MS = 280;

  // Każda wypowiedź to jeden krok; po kliencie asystent chwilę sprawdza auta.
  const steps = [{ state: "start" }, { state: "connecting" }];
  for (const line of conversation) {
    steps.push({ state: line.speaker === "client" ? "listening" : "speaking", line });
    if (line.speaker === "client") steps.push({ state: "thinking" });
  }
  steps.push({ state: "listening" });

  const body = document.body;
  const find = (name) => document.querySelector(`[data-part="${name}"]`);
  const action = (name) => document.querySelector(`[data-action="${name}"]`);
  const transcript = find("transcript");
  const cards = find("cards");
  const app = document.querySelector(".app");
  // Tych części nie ma w odrzuconym układzie B.
  const notice = find("notice");
  const picker = find("picker");
  const announcer = find("announcer");
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const defaultNote = find("mock-note").textContent;
  let index = 0;
  let playing = false;
  let timers = [];

  const later = (callback, ms) => timers.push(window.setTimeout(callback, ms));
  const stopTimers = () => {
    timers.forEach(window.clearTimeout);
    timers = [];
  };

  // Napisy idą za wypowiadanym słowem, chyba że klient sam je przewinął.
  let following = true;
  const follow = (node) => {
    if (!following || !node) return;
    const view = transcript.getBoundingClientRect();
    const box = node.getBoundingClientRect();
    if (box.bottom > view.bottom) transcript.scrollTop += Math.ceil(box.bottom - view.bottom);
  };
  const stopFollowing = () => (following = false);
  transcript.addEventListener("wheel", stopFollowing, { passive: true });
  transcript.addEventListener("touchmove", stopFollowing, { passive: true });

  const showWords = () => {
    transcript.querySelectorAll("[data-waiting]").forEach((word) => word.removeAttribute("data-waiting"));
    follow(transcript.querySelector(".line:last-child .line__text"));
  };

  // Twarda spacja trzyma razem kwoty, jednostki i krótkie słowa, np. „52 000 zł" i „z 2015".
  const keepTogether = (text) =>
    text.replace(/(\d) (?=\d|km|zł)/g, "$1\u00a0").replace(/(^| )([aiouwz]) /gi, "$1$2\u00a0");

  const addLine = ({ speaker, text }) => {
    const line = document.createElement("li");
    line.className = `line line--${speaker}`;
    const who = document.createElement("span");
    who.className = "line__who";
    who.textContent = speaker === "client" ? "Ty" : "Asystent AI";
    const content = document.createElement("p");
    content.className = "line__text";
    keepTogether(text).split(" ").forEach((value, position) => {
      const word = document.createElement("span");
      word.className = "line__word";
      word.textContent = value;
      if (!reducedMotion.matches) word.dataset.waiting = "";
      later(() => {
        word.removeAttribute("data-waiting");
        follow(word);
      }, position * WORD_MS);
      content.append(position ? " " : "", word);
    });
    line.append(who, content);
    transcript.append(line);
    following = true;
    follow(content.firstElementChild);
  };

  // Przewijamy tylko listę kart, nigdy całą stronę.
  const reveal = (card) => {
    // offsetTop pomija ruch wjeżdżającej karty, więc lista nie staje za nisko.
    const style = window.getComputedStyle(cards);
    cards.scrollTo({
      left: card.offsetLeft - cards.offsetLeft - parseFloat(style.paddingLeft),
      top: card.offsetTop - cards.offsetTop - parseFloat(style.paddingTop),
      behavior: reducedMotion.matches ? "auto" : "smooth",
    });
  };

  const createCard = (car) =>
    window.createCarCard(car, () => {
      find("mock-note").textContent = "Umawianie jazdy: później";
      find("mock-note").dataset.message = "";
    });

  const updateResults = () => {
    body.dataset.cars = String(cards.childElementCount > 0);
  };

  const clearCurrent = () => {
    cards.querySelectorAll("[aria-current]").forEach((card) => card.removeAttribute("aria-current"));
  };

  const showCar = (id) => {
    clearCurrent();
    if (!id) return;
    // Powrót do auta z ekranu przenosi ramkę, zamiast dokładać drugą kartę.
    let card = cards.querySelector(`[data-car-id="${id}"]`);
    if (!card) {
      card = createCard(cars.find((car) => car.id === id));
      cards.append(card);
    }
    card.setAttribute("aria-current", "true");
    updateResults();
    reveal(card);
  };

  // Gdy przycisk z zaznaczeniem znika, zaznaczenie przechodzi na główny przycisk nowego stanu.
  const keepFocus = (update) => {
    const inside = app.contains(document.activeElement);
    update();
    if (!inside || document.activeElement?.getClientRects().length) return;
    const target = [action("notice"), document.querySelector(".start__go"), action("microphone")];
    target.find((button) => button?.getClientRects().length)?.focus({ preventScroll: true });
  };

  const setState = (state) => {
    const muted = body.dataset.muted === "true" && state === "listening";
    const label = muted ? "Mikrofon wyłączony" : LABELS[state];
    const message = NOTICES[state];
    keepFocus(() => {
      body.dataset.state = state;
      find("start").hidden = state !== "start";
      find("talk").hidden = state === "start";
      document.querySelectorAll('[data-part="state"]').forEach((node) => (node.textContent = label));
      if (!notice) return;
      body.dataset.notice = String(Boolean(message));
      notice.hidden = !message;
      find("hint").textContent = keepTogether(HINTS[muted ? "muted" : state] ?? DEFAULT_HINT);
      if (message) {
        find("notice-title").textContent = label;
        find("notice-text").textContent = message.text;
        action("notice").textContent = message.action;
      }
      picker.value = muted ? "muted" : state;
      // Czytnik ekranu ogłasza tylko prawdziwą zmianę stanu.
      const announcement = message ? `${label}. ${message.text}` : label;
      if (announcer.textContent !== announcement) announcer.textContent = announcement;
    });
    action("next").disabled = Boolean(message) || index === steps.length - 1;
  };

  const go = (next) => {
    stopTimers();
    showWords();
    index = next;
    const step = steps[index];
    if (index === 0) {
      transcript.replaceChildren();
      cards.replaceChildren();
      body.dataset.results = "false";
      body.dataset.captions = "on";
      body.dataset.muted = "false";
      action("microphone").setAttribute("aria-pressed", "true");
      action("captions").setAttribute("aria-pressed", "true");
      find("mock-note").textContent = defaultNote;
      delete find("mock-note").dataset.message;
      updateResults();
    }
    if (step.state === "thinking") body.dataset.results = "true";
    setState(step.state);
    if (step.line) addLine(step.line);
    showCar(step.line?.car_id);
    if (!playing) return;
    if (index === steps.length - 1) {
      playing = false;
      return;
    }
    const words = step.line ? step.line.text.split(" ").length : 0;
    later(() => go(index + 1), Math.max(1800, words * WORD_MS + 900));
  };

  const play = () => {
    // Bez pokazywania startu po drodze, żeby zaznaczenie nie przeskakiwało.
    playing = false;
    go(0);
    playing = true;
    go(1);
  };

  const pause = (state) => {
    playing = false;
    stopTimers();
    showWords();
    clearCurrent();
    setState(state);
  };

  // Auta i napisy zostają na ekranie, a asystent znowu słucha.
  const reconnect = () => {
    pause("connecting");
    later(() => go(steps.length - 1), 1800);
  };

  // Odtwarza rozmowę do wskazanego kroku od razu, bez czekania.
  const jump = (last) => {
    playing = false;
    for (let step = 0; step <= last; step += 1) go(step);
    showWords();
  };

  const firstStep = (state) => steps.findIndex((step) => step.state === state);
  const secondCar = steps.findIndex((step) => step.line?.car_id === cars[1].id);

  const showCardVariant = (variant) => {
    jump(steps.length - 1);
    cards.firstElementChild.replaceWith(variant);
    reveal(variant);
  };

  // Stany do obejrzenia: wybór z listy w pasku makiety albo adres, np. layout-a.html#error.
  const scenes = {
    start: () => jump(0),
    connecting: () => jump(firstStep("connecting")),
    listening: () => jump(firstStep("listening")),
    muted: () => {
      jump(firstStep("listening"));
      action("microphone").click();
    },
    thinking: () => jump(firstStep("thinking")),
    speaking: () => jump(secondCar),
    denied: () => {
      jump(firstStep("connecting"));
      pause("denied");
    },
    error: () => {
      jump(secondCar);
      pause("error");
    },
    ended: () => {
      jump(steps.length - 1);
      pause("ended");
    },
    "card-focus": () => {
      const card = createCard(cars[0]);
      card.querySelector(".button").classList.add("is-focused");
      showCardVariant(card);
    },
    "card-loading": () => showCardVariant(window.createLoadingCard()),
    "card-no-photo": () => showCardVariant(createCard({ ...cars[0], photo: null })),
  };

  const showScene = (name) => {
    if (!Object.hasOwn(scenes, name)) return;
    scenes[name]();
    picker.value = name;
  };

  const toggle = (name, key, on, off) => {
    const button = action(name);
    button.addEventListener("click", () => {
      const enabled = button.getAttribute("aria-pressed") !== "true";
      button.setAttribute("aria-pressed", String(enabled));
      body.dataset[key] = enabled ? on : off;
      setState(body.dataset.state);
    });
  };

  document.querySelectorAll('[data-action="play"]').forEach((button) => button.addEventListener("click", play));
  action("next").addEventListener("click", () => {
    playing = false;
    if (index < steps.length - 1) go(index + 1);
  });
  action("end").addEventListener("click", () => {
    if (notice) return pause("ended");
    playing = false;
    go(0);
  });
  toggle("microphone", "muted", "false", "true");
  toggle("captions", "captions", "on", "off");
  go(0);

  if (!notice) return;
  action("notice").addEventListener("click", () => NOTICES[body.dataset.state].run());
  picker.addEventListener("change", () => showScene(picker.value));

  // Na telefonie w pionie auta są nad paskiem rozmowy, więc stoją przed nim także dla klawisza Tab.
  const narrow = window.matchMedia("(max-width: 899px) and (min-height: 501px), (max-width: 599px)");
  const results = document.querySelector(".results");
  const placeResults = () => (narrow.matches ? find("start").before(results) : app.append(results));
  narrow.addEventListener("change", placeResults);
  placeResults();

  const showFromAddress = () => showScene(window.location.hash.slice(1));
  window.addEventListener("hashchange", showFromAddress);
  showFromAddress();
})();
