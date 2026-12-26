---
change_id: staff-conversation-view
title: Panel pracownika z zapisem rozmowy
status: implementing
created: 2026-12-26
updated: 2026-12-26
archived_at: null
---

## Notes

Element S-05 z `context/foundation/roadmap.md` (US-04, FR-007, FR-008). Pracownik loguje się hasłem do panelu i czyta zapis zakończonej rozmowy. Zapisy i numery telefonów znikają po 7 dniach.

- Zasady z PRD: jedno konto, bez ról, klient nie ma dostępu do panelu. Nie powstają nagrania dźwięku. Przykładowe, zmyślone rozmowy na demo nie są usuwane.
- Ryzyko: zapisy zawierają dane klientów, więc logowanie i usuwanie danych powstają razem z panelem, a nie po nim.
- Wejście: zapis rozmowy z `voice_agent/metrics.py`, usuwanie z `app/cleanup.py`, jazdy z `app/drives.py`, wygląd z `design/README.md`.
- Poza zakresem: ocena szansy i powód braku rezerwacji (S-07), prośba o kontakt (S-06), kalendarz (S-08).
- Stan S-01 i S-04: próby na żywo są odłożone na prośbę użytkownika. Ich wynik może jeszcze zmienić rozmowę, którą pokazuje panel.
- 2026-12-26: próba na żywo. Rozmowy były w bazie najwyżej 0,6 s po zakończeniu, a ich tekst zgadzał się ze stroną. Otwarty jest punkt 4.7 (telefon przez Tailscale).
