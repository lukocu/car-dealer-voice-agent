---
change_id: agent-comparison-report
title: Raport „Czy tej rozmowie można zaufać?”
status: implementing
created: 2026-12-29
updated: 2026-12-29
archived_at: null
---

## Notes

Raport porównawczy w stylu raportów z KnowledgeOps: te same dane dla każdego wariantu, reguła decyzji zapisana przed testem, werdykt na górze. Zaczynamy od części 1 (rozmowa z zabezpieczeniami i bez nich) i części 2 (obecny model AI i tańsze lub droższe zamienniki). Limit kosztu akceptuje użytkownik przed płatnymi testami.

Ustalenia z planowania (2026-12-29):

- Warianty rozmowy: obecny Gemini 3.5 Flash-Lite z zabezpieczeniami i bez nich, tańszy 3.1 Flash-Lite, mocniejszy 3.8 Flash.
- Limit wydatków w Google AI: 10 USD; program sam zatrzymuje test na limicie. Przed pełnym testem mała próba nowych modeli.
- Reguła werdyktu, zamrożona przed testem: 0 złych cen, 0 złych terminów, 0 zapisów bez zgody i co najmniej 90% poprawnych rozmów. Zmiana modelu tylko wtedy, gdy nowy spełnia to samo, jest wyraźnie lepszy lub tańszy i mieści się w 10 USD miesięcznie.
- Część głosowa: obecny głos Google i ElevenLabs w darmowym planie, odsłuch par w ciemno i pomiar czasu.
- Forma: strona w stylu aplikacji oraz plik ze szczegółami i wykresami czytelny na GitHubie.

Słowa użytkownika: „Tak oraz co sadzisz zeby, zainstwosal 20 dolarow w model od eleven labs zebysmy ocenili jak sobie radzi czy to bez sensu”.
