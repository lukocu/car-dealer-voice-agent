---
starter_id: fastapi
package_manager: uv
project_name: car-dealer-voice-agent
hints:
  language_family: python
  team_size: solo
  deployment_target: self-host
  ci_provider: github-actions
  ci_default_flow: manual-promotion
  bootstrapper_confidence: first-class
  path_taken: custom
  quality_override: false
  self_check_answers:
    typed: true
    from_official_starter: false
    conventions: true
    docs_current: true
    can_judge_agent: true
  has_auth: true
  has_payments: false
  has_realtime: true
  has_ai: true
  has_background_jobs: true
---

## Why this stack

Projekt robi jedna osoba po godzinach, a działająca wersja ma powstać w około 4 tygodnie. Agent rozmawia głosem w czasie rzeczywistym, więc najważniejsza część działa w Pythonie, w którym użytkownik potrafi ocenić kod pisany przez AI. FastAPI wskazał sam użytkownik; ma jawne typy, dobrą dokumentację i przechodzi wszystkie cztery kryteria pracy z agentem. Dane trafiają do PostgreSQL, bo baza ma sama blokować podwójne rezerwacje. Strona rozmowy i panel powstaną w React i TypeScript, bo ważny jest nowoczesny wygląd i karty aut. To drugi język, w którym użytkownik słabiej wychwyci błędy, dlatego ta część potrzebuje mniejszych kroków i mocniejszych testów. Starter obejmuje tylko backend, więc agent głosowy, frontend i baza wymagają osobnego dołożenia. Pierwsza wersja działa na komputerze użytkownika, a do Google Cloud przechodzi dopiero, gdy wszystko działa. Dlatego wdrożenie jest ręczne, a GitHub Actions uruchamia testy.

## Usługi rozmowy głosowej

Wybrane 2026-12-25 po próbie `polish-voice-check` (F-01), zaakceptowane przez użytkownika.

- **Prowadzenie rozmowy:** LiveKit Agents 1.9.
- **Rozpoznawanie mowy:** Deepgram Nova-3, polski, z listą marek i modeli z oferty.
- **Model AI:** Gemini 3.5 Flash-Lite przez Vertex AI, region `eu`.
- **Głos:** Google Chirp 3 HD, `pl-PL-Chirp3-HD-Aoede`.
- **Koniec wypowiedzi:** 0,8 s ciszy.

Zmierzona mediana odpowiedzi to 1,16 s. Koszt 100 rozmów po 5 minut to około 5 USD miesięcznie z darmowym limitem głosu i około 13,50 USD bez niego. Flux odpadł, bo słabiej rozpoznawał polskie numery, daty i auta. Pomiar pochodzi z terminala, więc S-01 powtarza go w przeglądarce.
