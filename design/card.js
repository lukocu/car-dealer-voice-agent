// Karta auta, wspólna dla obu układów. Teksty trafiają do strony tylko przez textContent.
(() => {
  const number = new Intl.NumberFormat("pl-PL", { useGrouping: "always" });

  const element = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  };

  const link = (href, text) => {
    const node = element("a", "", text);
    node.href = href;
    node.target = "_blank";
    node.rel = "noopener";
    return node;
  };

  // Wygląda celowo, a nie jak zepsuty obrazek.
  const missingPhoto = () => {
    const box = element("div", "car-card__missing");
    box.innerHTML =
      '<svg viewBox="0 0 48 24" aria-hidden="true"><path d="M8 18H4v-5l5-2 6-6h14l7 6 8 2v5h-4M16 18h16M15 5v6h21"/><circle cx="12" cy="18" r="4"/><circle cx="36" cy="18" r="4"/></svg>';
    box.append(element("span", "", "Brak zdjęcia"));
    return box;
  };

  // Ma układ zwykłej karty, więc po wczytaniu nic nie skacze.
  window.createLoadingCard = () => {
    const card = element("article", "car-card car-card--loading");
    card.setAttribute("aria-label", "Wczytuję auto");
    card.setAttribute("aria-busy", "true");
    const photo = element("div", "car-card__photo");
    photo.append(element("div", "car-card__missing", "Wczytuję auto"));
    const body = element("div", "car-card__body");
    body.append(
      element("span", "car-card__bone car-card__bone--name"),
      element("span", "car-card__bone"),
      element("span", "car-card__bone"),
      element("span", "car-card__bone car-card__bone--button"),
    );
    card.append(photo, body);
    return card;
  };

  window.createCarCard = (car, onBook) => {
    const name = `${car.brand} ${car.model}`;
    const card = element("article", "car-card");
    card.dataset.carId = car.id;
    card.setAttribute("aria-label", name);

    const photo = element("div", "car-card__photo");
    const now = element("span", "car-card__now", "Teraz omawiane");
    const showMissing = () => photo.replaceChildren(missingPhoto(), now);
    if (car.photo) {
      const image = element("img");
      image.addEventListener("error", () => {
        showMissing();
        credit.remove();
      });
      image.src = car.photo.file;
      image.alt = `${name}, zdjęcie poglądowe`;
      image.width = 1600;
      image.height = 1000;
      photo.append(image, now, element("span", "car-card__label", "zdjęcie poglądowe"));
    } else {
      showMissing();
    }

    const button = element("button", "button button--primary", "Umów jazdę");
    button.type = "button";
    button.setAttribute("aria-label", `Umów jazdę: ${name}`);
    button.addEventListener("click", () => onBook(car));

    const credit = element("p", "car-card__credit");
    if (car.photo) {
      credit.append(
        "Fot. ",
        link(car.photo.source_url, car.photo.author),
        ", ",
        link(car.photo.license_url, car.photo.license),
        ", zmienione",
      );
      credit.title = car.photo.changes;
    }

    const body = element("div", "car-card__body");
    body.append(
      element("h3", "car-card__name", name),
      element("p", "car-card__fact", `${car.year} · ${number.format(car.mileage_km)} km · ${car.colour}`),
      element("p", "car-card__fact", `${car.fuel} · ${car.power_hp} KM · ${car.transmission}`),
      element("p", "car-card__price", `${number.format(car.price_pln)} zł`),
      button,
    );
    if (car.photo) body.append(credit);
    card.append(photo, body);
    return card;
  };
})();
