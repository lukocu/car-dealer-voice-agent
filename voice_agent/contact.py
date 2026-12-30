"""Prośba o kontakt z pracownikiem: dane, podsumowanie, zgoda klienta i zapis."""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, ClassVar, Literal, Protocol
from uuid import UUID, uuid4

from app.contacts import ContactRequest, ContactsUnavailable
from voice_agent.calendar_text import fold
from voice_agent.client_data import PHONE_ATTEMPT, ask_for_missing, spoken_digits
from voice_agent.consent import NUMBER_WORDS, SAY, Answer, Consent, Said, has_number, hint, plain
from voice_agent.trial_details import parse_name, parse_phone, person_data

MATTER_LENGTH = range(3, 121)
CONSENT = Consent(
    question="Czy przekazać tę prośbę?",
    orders=frozenset(
        "przekazac przekaz przekazcie przekazuj przekazujcie przekazanie "
        "zapisac zapisz zapiszcie zapisanie".split()
    ),
    about=frozenset(
        ("prosbe", "prosba", "sprawe", "o", "kontakt", "pracownikowi", "dalej", "zapis")
        + ("kierownikowi", "sprzedawcy", "doradcy")
    ),
)
OFFER = "Czy przekazać pracownikowi salonu prośbę o kontakt?"
DATA_QUESTION = "Na jakie imię i jaki numer telefonu przekazać prośbę?"
REPEAT = "Proszę powtórzyć."
# Po zapisanej prośbie zwykła propozycja brzmiałaby jak pytanie o to samo.
NEW_OFFER = "Zapisana jest tylko poprzednia prośba. Czy przekazać pracownikowi nową?"
AFTER_REFUSAL = "Czy mogę pomóc w czymś innym?"
TIME_UNKNOWN = "Nie wiem, kiedy pracownik się odezwie."
SAVED_TEXT = "Prośba zapisana. Pracownik salonu ją zobaczy, ale nie wiem, kiedy się odezwie."
DATABASE_ERROR = "Prośba nie została zapisana, bo wystąpił błąd. Czy spróbować jeszcze raz?"

ABOUT_CONTACT = re.compile(
    r"(?<!\w)(?:prosb\w*|kontakt\w*|skontaktow\w*|pracownik\w*|czlowiek\w*|konsultant\w*|"
    r"sprzedawc\w*|doradc\w*|(?:od|za)dzwon\w*)"
)
REFUSAL = re.compile(r"(?<!\w)(?:nie|rezygnuj\w*|anuluj\w*)(?!\w)(?! wiem)")
# „Nie, tylko Hanna” to poprawka danych, a nie odmowa.
CORRECTION = re.compile(
    r"(?<!\w)(?:tylko|ale(?! dziek)|popraw\w*|zmien\w*|zle|imie|numer\w*)(?!\w)"
)
# „Nie chcę podawać numeru” odmawia, choć mówi o numerze.
KEEPS_DATA = re.compile(
    r"(?<!\w)nie (?:chc\w*|bede|zamierzam|wole) (?:\w+ ){0,2}?(?:poda|zostawi)\w*"
)
# Po samej propozycji kontaktu nie ma jeszcze danych do poprawy, więc „nie” to odmowa.
DECLINED = re.compile(
    r"(?<!\w)(?:nie|rezygnuj\w*|anuluj\w*|obejdzie sie|podziekuje|(?:moze|to) pozniej|"
    r"innym razem)(?!\w)"
)
NOT_DECLINED = re.compile(
    r"^\W*tak(?!\w)|(?<!\w)(?:(?:czemu|dlaczego) nie|nie (?:wiem|rozumiem|zrozumial\w*|"
    r"slysz\w*|uslyszal\w*|doslyszal\w*|ma (?:problemu|sprawy)|mam nic przeciw\w*))(?!\w)"
)
# Klient pyta o pracownika albo sam chce zadzwonić, ale o kontakt jeszcze nie prosi.
ONLY_ASKS = re.compile(
    r"(?<!\w)(?:kto|kim|kiedy|gdzie|po co|dlaczego|czemu)(?!\w)|"
    r"(?<!\w)(?:mam|mamy|moge|mozemy|musze|musimy|mozna|trzeba|wystarczy|powin\w+) "
    r"(?:\w+ ){0,3}?(?:za|od)?dzwonic(?!\w)"
)
# W pytaniu samo słowo „pracownik” to za mało: „Czy pracownik jedzie ze mną?”.
CONTACT_ACTION = re.compile(
    r"(?<!\w)(?:prosb\w*|kontakt\w*|skontaktow\w*|(?:od|za)dzwon\w*|polacz\w*|"
    r"(?:po)?rozm[ao]wi\w*|rozmow\w*|przekaz\w*)"
)
STAFF = (
    r"(?:kims|pracowni\w*|czlowiekiem|konsultant\w*|sprzedawc\w*|doradc\w*|kierownik\w*|szef\w*|"
    r"obslug\w*|specjalist\w*|handlowc\w*|zyw\w* (?:osob|czlowiek)\w*)"
)
CALLS = r"(?:za|od|prze)?dzwoni(?:l|la|li|lby|c)?|skontaktuj\w*|skontaktow\w*|odezwi\w*|odezwal\w*"
WANTS = r"(?:chc[eia]\w*|chcial\w*|wol[ei]\w*|wolal\w*|prosz\w*|poprosz\w*|prosic|potrzebuj\w*)"
# Wyraźna prośba o rozmowę. Przecinka nie ma w środku, bo „Nie, wolę…” i „Nie wolę…” to co innego.
REQUEST = re.compile(
    r"(?<!\w)(?:"
    r"(?:po|roz)?(?:rozmawiac|mowic) (?:\w+ ){0,3}?z(?:e)? (?:\w+ ){0,2}?" + STAFF + r"|"
    r"(?:polacz|przelacz)\w* (?:\w+ )?(?:mnie|nas|mi|z(?:e)? " + STAFF + r")|"
    r"(?:mnie|nas) (?:\w+ )?(?:polacz|przelacz)\w*|"
    r"(?:niech|zeby|aby) (?:\w+ ){0,5}?(?:" + CALLS + r")|"
    r"czy (?:ktos|pracownik|ktokolwiek|doradca|sprzedawca) (?!ma )(?:\w+ ){0,3}?(?:"
    + CALLS
    + r")|"
    + WANTS
    + r" (?:\w+ ){0,3}?(?:o )?(?:kontakt\w*|telefon od|telefon z salonu|oddzwoni\w*|"
    r"rozmow[ey] z(?:e)? (?:\w+ ){0,2}?"
    + STAFF
    + r")|"
    + WANTS
    + r" (?:\w+ ){0,3}?dowiedziec (?:\w+ ){0,2}?od (?:pracownik|kogos|doradc|sprzedawc)\w*|"
    r"(?:prosz\w* )?(?:za|od)dzwoncie (?:\w+ )?(?:do mnie|do nas)|"
    r"skontaktujcie sie ze mna"
    r")(?!\w)"
)
NOT_REQUESTED = re.compile(
    r"(?<!\w)nie (?:chc\w*|potrzeb\w*|musi\w*|trzeba|wol[ei]\w*|prosz\w*|mam|dzwon\w*|niech|"
    r"zeby)(?!\w)[^,;.!?]*$|(?<!\w)nie chc\w*, (?:zeby|aby)(?!\w)[^,;.!?]*$"
)
INTRODUCED = re.compile(r"(?<!\w)(?:mam na imie|nazywam sie|z tej strony)(?!\w)")
PHONE_WORD = re.compile(r"(?<!\w)(?:tel|telefon\w*|numer\w*|nr|komork\w*)(?!\w)")


class Contacts(Protocol):
    def save(
        self, key: UUID, client_name: str, phone: str, matter: str, now: datetime
    ) -> ContactRequest: ...


class MemoryContacts:
    """Prośby w pamięci do prób i testów. Prawdziwa baza zostaje nietknięta."""

    def __init__(self) -> None:
        self.requests: dict[UUID, ContactRequest] = {}
        self.broken = False

    def save(
        self, key: UUID, client_name: str, phone: str, matter: str, now: datetime
    ) -> ContactRequest:
        if self.broken:
            raise ContactsUnavailable
        number = len(self.requests) + 1
        request = ContactRequest(number, client_name, matter, now, None, False, phone, None)
        return self.requests.setdefault(key, request)


def parse_matter(matter: str) -> str:
    matter = " ".join(matter.split()).rstrip(".")
    if len(matter) not in MATTER_LENGTH:
        raise ValueError("Opisz sprawę klienta w kilku słowach, np. „kredyt na Mazdę 6”.")
    if has_phone(matter):
        raise ValueError("Opisz samą sprawę, bez numeru telefonu.")
    return matter


def has_phone(text: str) -> bool:
    """Numer cyframi, np. „500.100.200”, albo słowami po „telefon” lub „numer”."""
    if re.search(r"(?:\d[\W_]*){9}", text):
        return True
    _, found, after = PHONE_WORD.sub("\n", plain(text), count=1).partition("\n")
    return bool(found) and sum(word in NUMBER_WORDS for word in after.split()) >= 3


def contact_summary(name: str, phone: str, matter: str) -> str:
    return f"Podsumowuję: {contact_data(name, phone, matter)} {CONSENT.question}"


def contact_data(name: str, phone: str, matter: str) -> str:
    return f"prośba o kontakt, sprawa: {matter}, {person_data(name, phone)}"


def is_refusal(text: str) -> bool:
    """Odmowa, gdy agent pyta o dane albo o podsumowanie. Poprawka danych nią nie jest."""
    folded = plain(text)
    if has_number(folded):
        return False
    refuses = REFUSAL.search(folded) and not CORRECTION.search(folded)
    return bool(refuses or KEEPS_DATA.search(folded))


def declines_offer(text: str) -> bool:
    """Odmowa po pytaniu, czy przekazać prośbę, np. „Nie, pokaż auta do 60 tysięcy”."""
    folded = plain(text)
    return bool(DECLINED.search(folded)) and not NOT_DECLINED.search(folded)


def mentions_contact(text: str) -> bool:
    return bool(ABOUT_CONTACT.search(plain(text))) or requests_contact(text)


def requests_contact(text: str) -> bool:
    """Wyraźna prośba, np. „Połączcie mnie z kimś” albo „Niech ktoś do mnie oddzwoni”."""
    folded = fold(text)
    return any(
        not NOT_REQUESTED.search(folded[: found.start()] + found.group())
        for found in REQUEST.finditer(folded)
    )


def gave_data(said: Sequence[Said]) -> bool:
    """Czy w rozmowie padło już imię albo numer klienta."""
    return any(
        len(spoken_digits(one.text)) >= PHONE_ATTEMPT or INTRODUCED.search(plain(one.text))
        for one in said
        if one.by_client
    )


def asks_for_contact(text: str) -> bool:
    """„Czy ktoś może do mnie zadzwonić?”, ale nie „Kto się ze mną skontaktuje?”."""
    if requests_contact(text):
        return True
    folded = plain(text)
    if not ABOUT_CONTACT.search(folded) or is_refusal(text) or ONLY_ASKS.search(folded):
        return False
    return "?" not in text or bool(CONTACT_ACTION.search(folded))


def is_contact_offer(text: str) -> bool:
    """Czy wypowiedź agenta kończy się pytaniem tylko o to, czy przekazać prośbę."""
    question = plain(re.split(r"[.!?…]\s+", text.strip())[-1])
    words = question.split()
    # „Czy przekazać prośbę, czy pokazać inne auta?” to wybór, więc samo „tak” nic nie mówi.
    return (
        text.strip().endswith("?")
        and words.count("czy") == 1
        and {"albo", "lub"}.isdisjoint(words)
        and any(word in question for word in ("przekaza", "zapisa"))
        and bool(ABOUT_CONTACT.search(question))
        and question != plain(CONSENT.question)
    )


def wants_contact(said: Sequence[Said]) -> bool:
    """Czy klient sam poprosił o kontakt albo zgodził się na niego w tej części rozmowy."""
    if refused_contact(said):
        return False
    for before, one in zip([None, *said], said, strict=False):
        if not one.by_client:
            continue
        if asks_for_contact(one.text):
            return True
        if before is None or before.by_client or "?" in one.text:
            continue
        offered = is_contact_offer(before.text)
        if offered and (CONSENT.is_short_yes(one.text) or plain(one.text).startswith("tak")):
            return True
        # Po propozycji i po pytaniu o dane klient zgadza się także wtedy, gdy podaje numer.
        asked = offered or plain(before.text).endswith(plain(DATA_QUESTION))
        if asked and len(spoken_digits(one.text)) >= PHONE_ATTEMPT:
            return True
    return False


def agrees_to_contact(said: Sequence[Said]) -> bool:
    """Czy klient zgodził się na propozycję kontaktu, a nie podał jeszcze imienia ani numeru.

    Model AI wpisywał wtedy zmyślone dane, zamiast o nie zapytać, więc pyta program.
    """
    if len(said) < 2 or not said[-1].by_client or said[-2].by_client:
        return False
    answer = said[-1].text
    if not is_contact_offer(said[-2].text) or "?" in answer:
        return False
    if not (CONSENT.is_yes(answer) or CONSENT.is_short_yes(answer)):
        return False
    return not gave_data(said)


def declined_contact(said: Sequence[Said]) -> bool:
    """Czy klient właśnie odmówił samej propozycji kontaktu."""
    return (
        len(said) > 1
        and said[-1].by_client
        and not said[-2].by_client
        and is_contact_offer(said[-2].text)
        and declines_offer(said[-1].text)
    )


def is_lost_again(said: Sequence[Said]) -> bool:
    """Czy agent przed chwilą już prosił o powtórzenie. Druga taka prośba byłaby błędnym kołem."""
    answers = [one.text for one in said if not one.by_client]
    return bool(answers) and answers[-1].strip().endswith(REPEAT) and not refused_contact(said)


def refused_contact(said: Sequence[Said]) -> bool:
    """Czy klient odmówił ostatniej propozycji kontaktu i sam o niego potem nie poprosił."""
    refused = offered = False
    declines = is_refusal
    for one in said:
        folded = plain(one.text)
        about_contact = bool(ABOUT_CONTACT.search(folded))
        if not one.by_client:
            offered = about_contact and "?" in one.text
            # Przy podsumowaniu i pytaniu o imię klient może poprawiać dane.
            only_offer = "czy" in folded.split() and plain(CONSENT.question) not in folded
            declines = declines_offer if only_offer else is_refusal
        elif offered and declines(one.text):
            refused = True
        elif requests_contact(one.text) or (about_contact and not is_refusal(one.text)):
            refused = False
    return refused


@dataclass(frozen=True)
class Pending:
    """Dane czekające na zgodę. `said_before` to długość rozmowy w chwili sprawdzenia."""

    # Powtórzony zapis z tym samym kluczem nie tworzy drugiej prośby.
    key: UUID
    details: tuple[str, str, str] = field(repr=False)
    said_before: int

    @property
    def data(self) -> str:
        return contact_data(*self.details)

    @property
    def summary(self) -> str:
        return contact_summary(*self.details)


@dataclass(frozen=True)
class ContactView:
    """Prośba na ekranie klienta. Telefon jest tylko przed zapisem, żeby klient go sprawdził."""

    kind: ClassVar = "contact"
    state: Literal["to_confirm", "saved"]
    matter: str = field(repr=False)
    name: str = field(repr=False)
    phone: str | None = field(default=None, repr=False)


class ContactDesk:
    """Stan prośby o kontakt w jednej rozmowie."""

    def __init__(self, contacts: Contacts, clock: Callable[[], datetime]) -> None:
        self._contacts = contacts
        self._clock = clock
        self._pending: Pending | None = None
        # Tej prośby nie udało się zapisać. Te same dane dostaną ten sam klucz.
        self._failed: Pending | None = None
        self._saved: ContactView | None = None
        # Klient odrzucił podsumowanie, więc znika z ekranu do następnego.
        self._rejected = False

    @property
    def can_say_saved(self) -> bool:
        """Czy ostatnia prośba naprawdę jest zapisana."""
        return self._saved is not None and self._pending is None and self._failed is None

    @property
    def question(self) -> str | None:
        """Pytanie, które pasuje, gdy dane czekają na zgodę."""
        return CONSENT.question if self._pending and not self._rejected else None

    @property
    def refused(self) -> bool:
        """Czy klient odrzucił ostatnie podsumowanie i nie dostał jeszcze nowego."""
        return self._pending is not None and self._rejected

    @property
    def view(self) -> ContactView | None:
        """Dane do sprawdzenia, a bez nich ostatnia zapisana prośba."""
        if self._pending is None or self._rejected:
            return self._saved
        name, phone, matter = self._pending.details
        return ContactView("to_confirm", matter, name, phone)

    def set_aside(self) -> None:
        """Klient przeszedł do jazdy. Prośba będzie potrzebować nowego podsumowania."""
        self._pending = None

    def check(
        self, name: str, phone: str, matter: str, said_before: int, client_words: Sequence[str]
    ) -> dict[str, Any]:
        """Sprawdza dane i układa podsumowanie. Wcześniejsza zgoda przestaje działać.

        Imię i numer muszą być w `client_words`, czyli w wypowiedziach klienta.
        """
        self._pending = None
        self._rejected = False
        if missing := ask_for_missing(name, phone, client_words, DATA_QUESTION):
            return missing
        try:
            details = (parse_name(name), parse_phone(phone), parse_matter(matter))
        except ValueError as error:
            return hint(str(error))
        failed = self._failed
        key = failed.key if failed and failed.details == details else uuid4()
        self._pending = Pending(key, details, said_before)
        return {SAY: self._pending.summary}

    def unheard_summary(self, said: Sequence[Said]) -> str | None:
        """Podsumowanie do powtórzenia, gdy klient przerwał je słowem „tak” lub „dobrze”."""
        pending = self._pending
        unheard = pending and CONSENT.is_unheard(pending.data, said, pending.said_before)
        return pending.summary if unheard else None

    def repeated(self, said: Sequence[Said]) -> str | None:
        """Dane jeszcze raz, gdy klient o nie prosi. Podsumowanie układa program, a nie model."""
        pending = self._pending
        if pending and not self._rejected and CONSENT.is_repeat_wanted(said):
            return pending.summary
        return None

    def notice_refusal(self, said: Sequence[Said]) -> None:
        """Po „nie” dane znikają z ekranu, nawet gdy model AI nie użyje żadnego narzędzia."""
        pending = self._pending
        if pending and said and said[-1].by_client and is_refusal(said[-1].text):
            answer = CONSENT.read_answer(pending.data, said[pending.said_before :])
            self._rejected = self._rejected or answer is Answer.CHANGE

    def save(self, said: Sequence[Said]) -> dict[str, Any]:
        """Zapisuje prośbę tylko po wyraźnej zgodzie na pełne podsumowanie."""
        pending = self._pending
        if pending is None:
            return hint(
                "Żadna prośba nie czeka na zgodę. Gdy klient chce kontaktu, użyj check_contact. "
                "Nie mów, że coś zostało teraz zapisane lub przekazane."
            )
        answer = CONSENT.read_answer(pending.data, said[pending.said_before :])
        if answer is Answer.NOT_HEARD:
            return {SAY: pending.summary}
        if answer is Answer.CHANGE:
            self._rejected = True
            return hint(
                "Nic nie zostało zapisane, bo klient coś zmienia albo odmawia. Gdy podał poprawkę, "
                f"użyj check_contact z poprawionymi danymi. Gdy odmawia, zapytaj: „{AFTER_REFUSAL}”"
            )
        if answer is Answer.UNCLEAR:
            return hint(
                "Nic nie zostało zapisane, bo brakuje wyraźnej zgody. Gdy klient poprawia dane, "
                "użyj check_contact. W innym razie odpowiedz krótko na jego wypowiedź i zakończ "
                f"dokładnie pytaniem: „{CONSENT.question}”"
            )
        self._pending = None
        name, phone, matter = pending.details
        try:
            request = self._contacts.save(pending.key, name, phone, matter, self._clock())
        except ContactsUnavailable:
            self._failed = pending
            again = (
                "Gdy klient chce spróbować jeszcze raz, użyj check_contact z tymi samymi danymi."
            )
            return {SAY: DATABASE_ERROR} | hint(again)
        self._failed = None
        self._saved = ContactView("saved", request.matter, request.client_name)
        return {SAY: SAVED_TEXT}
