---
change_id: contact-request
title: Prośba o kontakt z pracownikiem
status: archived
created: 2026-12-26
updated: 2026-12-27
archived_at: 2026-12-27T00:37:15Z
---

## Notes

Element S-06 z `context/foundation/roadmap.md` (US-03, FR-006). Klient zostawia głosem prośbę o kontakt z człowiekiem, a pracownik widzi ją w panelu.

- Zasady z PRD: prośba powstaje tylko za zgodą klienta, a agent nie obiecuje, że ktoś odezwie się od razu. Numery telefonów znikają po 7 dniach.
- Powody z PRD: klient prosi o człowieka, chce negocjować cenę, pyta o kredyt lub zostawienie auta w rozliczeniu, agent dwa razy nie zrozumiał, brakuje odpowiedzi w danych.
- Ryzyko: prośba, której nikt nie widzi, jest pustą obietnicą.
- Wejście: zgoda i podsumowanie z `voice_agent/booking.py`, panel z S-05.
- Poza zakresem: dzwonienie przez agenta, SMS-y, ocena szansy sprzedaży (S-07), kalendarz (S-08).
