---
change_id: test-drive-booking
title: Umówienie jazdy próbnej głosem
status: implementing
created: 2026-12-26
updated: 2026-12-26
archived_at: null
---

## Notes

Element S-04 z `context/foundation/roadmap.md` (US-01, FR-004, FR-005). Klient wybiera auto i wolny termin, potwierdza powtórzone dane i zapisuje jazdę. Dane jazdy znikają 7 dni po jej terminie.

- Zasady z PRD: pon.-pt. 9-17 i sob. 9-13, po 60 minut, od następnego dnia do 14 dni naprzód. O tej samej godzinie najwyżej dwie jazdy, każda innym autem. Agent zbiera tylko imię i numer telefonu.
- Wejście: rozmowa i karty z `context/changes/voice-car-search/`, sprawdzanie danych jazdy w `voice_agent/trial_details.py`, ukryty do tej pory przycisk „Umów jazdę”.
- Przeniesione z F-01 (F4 w `context/archive/2026-12-25-polish-voice-check/follow-ups/review-fixes.md`): program, a nie tylko instrukcja modelu, wymaga potwierdzenia danych przed zapisem.
- Przeniesione z S-01: pomiar numerów telefonu i terminów w rozmowie na żywo.
- Ryzyko: dwie osoby mogą wybrać to samo auto i godzinę, więc podwójną jazdę blokuje sam zapis w bazie.
- Stan S-01: próby na żywo z części 7 (oraz punkty 4.6, 5.5 i 5.6) są odłożone na prośbę użytkownika z 2026-12-26. Ich wynik może jeszcze zmienić rozmowę, na której opiera się ta zmiana.
- 2026-12-26: próby na żywo z części 4 (punkty 4.3-4.8) oraz próbka głosu 2.9 odłożone na prośbę użytkownika. Pozostają otwarte w `plan.md`; bez nich zmiana nie jest gotowa do przeglądu i archiwum. Przebieg opisuje `probe/booking-script.md`. Najlepiej połączyć je z odłożonymi próbami S-01.
- 2026-12-26: próba głosem w `trial-report.md`. Otwarte: 4.6 (95% odpowiedzi trwa do 3,68 s zamiast 2,5 s) i 4.7 (telefon).
- 2026-12-27: w rozmowie głosowej model zamiast odpowiedzieć na „Czy godzina 12 też wchodzi w grę?” od razu podsumował jazdę ze zmyślonym imieniem i numerem. Teraz imię i numer muszą paść w wypowiedziach klienta (`voice_agent/client_data.py`), także przy prośbie o kontakt. W innym razie program mówi, czy godzina jest wolna, i pyta o brakujące dane.
