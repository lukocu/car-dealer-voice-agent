---
change_id: no-match-guidance
title: Rozmowa, gdy żadne auto nie pasuje
status: implementing
created: 2026-12-26
updated: 2026-12-26
archived_at: null
---

## Notes

Element S-03 z `context/foundation/roadmap.md` (US-02, FR-002). Klient słyszy wprost, że nie ma takiego auta, i ustala z agentem, z czego może zrezygnować.

- Wejście: wyszukiwanie w `app/cars.py`, narzędzie `search_cars` w `voice_agent/agent.py` i zasady rozmowy w `voice_agent/prompt.py` z S-01.
- Stan obecny: przy pustym wyniku program każe modelowi powiedzieć, że nic nie pasuje, i poprosić o zmianę wymagań. Nie mówi, które wymaganie przeszkadza.
- Ryzyko z roadmapy: przy braku wyników agent najłatwiej zmyśla, więc ten przypadek ma własne testy.
- Próby na żywo S-01, S-04 i S-05 pozostają odłożone na prośbę użytkownika.

## Odstępstwa od planu

- Część 1: `over_budget` nadal jest wypełnione przy pustym wyniku, choć plan zakładał puste. Dzięki temu obecny agent dalej wspomina o aucie trochę ponad budżet. W części 2 agent ma pomijać `trochę_droższe`, gdy są `nearest`.
- Część 1, decyzje użytkownika po obejrzeniu propozycji (2026-12-26): przy dwóch zmianach ważniejsze są życzenia niż budżet, a auto droższe o ponad połowę budżetu pojawia się tylko wtedy, gdy nie ma innego.
