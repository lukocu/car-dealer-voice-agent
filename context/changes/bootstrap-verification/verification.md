---
bootstrapped_at: 2026-12-25T16:38:27Z
starter_id: fastapi
starter_name: FastAPI
project_name: car-dealer-voice-agent
language_family: python
package_manager: uv
cwd_strategy: subdir-then-move
bootstrapper_confidence: first-class
phase_3_status: ok
audit_command: pip-audit
---

## Hand-off

```yaml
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
```

**Why this stack**

Projekt robi jedna osoba po godzinach, a działająca wersja ma powstać w około 4 tygodnie. Agent rozmawia głosem w czasie rzeczywistym, więc najważniejsza część działa w Pythonie, w którym użytkownik potrafi ocenić kod pisany przez AI. FastAPI wskazał sam użytkownik; ma jawne typy, dobrą dokumentację i przechodzi wszystkie cztery kryteria pracy z agentem. Dane trafiają do PostgreSQL, bo baza ma sama blokować podwójne rezerwacje. Strona rozmowy i panel powstaną w React i TypeScript, bo ważny jest nowoczesny wygląd i karty aut. To drugi język, w którym użytkownik słabiej wychwyci błędy, dlatego ta część potrzebuje mniejszych kroków i mocniejszych testów. Starter obejmuje tylko backend, więc agent głosowy, frontend i baza wymagają osobnego dołożenia. Pierwsza wersja działa na komputerze użytkownika, a do Google Cloud przechodzi dopiero, gdy wszystko działa. Dlatego wdrożenie jest ręczne, a GitHub Actions uruchamia testy.

## Pre-scaffold verification

| Signal | Value | Severity | Notes |
| --- | --- | --- | --- |
| npm package | not run | n/a | starter Pythona |
| GitHub repo | not run | n/a | docs_url nie wskazuje na GitHub; brak sygnału |

## Scaffold log

**Resolved invocation**: `uv init --bare` oraz `uv add fastapi uvicorn` w katalogu tymczasowym
**Strategy**: subdir-then-move zamiast domyślnego native-cwd, żeby środowisko Pythona z Linuksa nie trafiło do folderu na Windowsie
**Exit code**: 0
**Files moved**: 9
**Conflicts**: brak

Dodane ponad starter: endpoint `/health` i jego test, konfiguracja pytest i ruff, `.env.example`, `.gitignore`, `README.md`, Python przypięty do 3.12.

Sprawdzone w Linuksie: test przechodzi, ruff bez uwag, `/health` odpowiada. Na Windowsie jeszcze nie uruchamiano.

## Post-scaffold audit

**Tool**: pip-audit
**Summary**: 0 CRITICAL, 0 HIGH, 0 MODERATE, 0 LOW
**Direct vs transitive**: not distinguished by this tool

## Hints recorded but not acted on

| Hint | Value |
| --- | --- |
| team_size | solo |
| deployment_target | self-host |
| ci_provider | github-actions |
| ci_default_flow | manual-promotion |
| bootstrapper_confidence | first-class |
| path_taken | custom |
| quality_override | false |
| has_auth | true |
| has_payments | false |
| has_realtime | true |
| has_ai | true |
| has_background_jobs | true |

## Next steps

- Uruchomić projekt na Windowsie: `uv sync`, `uv run pytest`.
- Założyć repozytorium Git. Przed pierwszym commitem sprawdzić, że `.agents/`, `.claude/`, `references/` i `.env` są pominięte.
