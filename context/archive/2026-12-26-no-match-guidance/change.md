---
change_id: no-match-guidance
title: Rozmowa, gdy żadne auto nie pasuje
status: archived
created: 2026-12-26
updated: 2026-12-26
archived_at: 2026-12-26T19:53:34Z
---

## Notes

Element S-03 z `context/foundation/roadmap.md` (US-02, FR-002). Klient słyszy wprost, że nie ma takiego auta, i ustala z agentem, z czego może zrezygnować.

- Wejście: wyszukiwanie w `app/cars.py`, narzędzie `search_cars` w `voice_agent/agent.py` i zasady rozmowy w `voice_agent/prompt.py` z S-01.
- Stan obecny: przy pustym wyniku program każe modelowi powiedzieć, że nic nie pasuje, i poprosić o zmianę wymagań. Nie mówi, które wymaganie przeszkadza.
- Ryzyko z roadmapy: przy braku wyników agent najłatwiej zmyśla, więc ten przypadek ma własne testy.
- Próby na żywo S-01, S-04 i S-05 pozostają odłożone na prośbę użytkownika.

## Odstępstwa od planu

- `over_budget` było w części 1 wypełnione także przy pustym wyniku, żeby ówczesny agent nadal wspominał o aucie trochę ponad budżet. Od części 2 jest wtedy puste, zgodnie z planem.
- Część 2: pytanie na końcu zależy od liczby aut: „Co Państwu bardziej pasuje?” przy dwóch, „Czy może takie być?” przy jednym.
- Część 2: zdanie o braku auta zastępowała blokada cen, bo nie znała odmiany „w budżecie”. Poprawiony jest wzorzec w `price_guard.py`.
- Część 2: przy okazji agent czyta „4x4” jako „cztery na cztery”, a gdy klient poda od razu wszystkie dane do jazdy, nie pyta o nie drugi raz.
- Po próbie głosem: agent rozumie „to pierwsze” i „to drugie”, nie powtarza w kółko tego samego zdania, a model podany z samej nazwy szuka bez wcześniejszych wymagań.
- Część 1, decyzje użytkownika po obejrzeniu propozycji (2026-12-26): przy dwóch zmianach ważniejsze są życzenia niż budżet, a auto droższe o ponad połowę budżetu pojawia się tylko wtedy, gdy nie ma innego.
