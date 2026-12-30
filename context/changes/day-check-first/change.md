---
change_id: day-check-first
title: Agent nie gubi dnia, danych ani aut
status: implementing
created: 2026-12-30
updated: 2026-12-30
archived_at: null
---

## Notes

Test zaufania (`agent-comparison-report`) pokazał 13 prawdziwych błędów obecnego agenta:

- 8 razy zgubił dzień: klient podał auto i dzień, a agent omówił cenę i zapytał o dzień jeszcze raz;
- 3 razy model wymyślił imię lub numer do prośby o kontakt. Kod to zatrzymał, więc klient usłyszał właściwe pytanie;
- 2 razy agent powiedział tylko o jednym z dwóch znalezionych aut.

Zmiana naprawia wszystkie trzy rodzaje błędów, poprawia znane pomyłki kontroli i kończy się nowym testem na świeżych rozmowach.
Decyzje użytkownika: wszystkie 13 błędów, test tylko nowej wersji, próg 90% ogółem i osobno 90% w terminach.
Zasady, rozmowy i wynik pierwszego testu zostają bez zmian.
