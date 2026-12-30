from datetime import datetime

import pytest

from app.calendar_rules import TIMEZONE
from voice_agent.client_data import ASK_PHONE, NAME_NOT_SAID
from voice_agent.consent import HINT, SAY, Said
from voice_agent.contact import (
    AFTER_REFUSAL,
    CONSENT,
    DATA_QUESTION,
    DATABASE_ERROR,
    NEW_OFFER,
    OFFER,
    SAVED_TEXT,
    ContactDesk,
    MemoryContacts,
    agrees_to_contact,
    declines_offer,
    is_refusal,
    parse_matter,
    refused_contact,
)

NOW = datetime(2027, 1, 2, 10, tzinfo=TIMEZONE)
WORDS = ["Anna, 500 100 200"]
DETAILS = {
    **{"name": "Anna", "phone": "500 100 200", "matter": "kredyt na Mazdę 6"},
    "client_words": WORDS,
}
SUMMARY = (
    "Podsumowuję: prośba o kontakt, sprawa: kredyt na Mazdę 6, imię Anna, "
    "numer telefonu 500 100 200. Czy przekazać tę prośbę?"
)


def client(text):
    return Said(True, text)


def agent(text):
    return Said(False, text)


@pytest.fixture
def contacts():
    return MemoryContacts()


@pytest.fixture
def desk(contacts):
    return ContactDesk(contacts, lambda: NOW)


def test_summary_and_clear_yes_save_one_request(desk, contacts):
    before = [client("Anna, 500 100 200")]
    assert desk.check(**DETAILS, said_before=1) == {SAY: SUMMARY}
    assert not desk.can_say_saved
    said = [*before, agent(SUMMARY), client("Tak, proszę przekazać tę prośbę.")]

    assert desk.save(said) == {SAY: SAVED_TEXT}
    assert desk.can_say_saved
    assert "Żadna prośba nie czeka" in desk.save([*said, client("Tak")])[HINT]

    (request,) = contacts.requests.values()
    assert (request.client_name, request.phone) == ("Anna", "500100200")
    assert (request.matter, request.created_at) == ("kredyt na Mazdę 6", NOW)


@pytest.mark.parametrize(
    "text",
    [
        "Tak",
        "Przekaż.",
        "Tak, o kontakt.",
        "Zgadza się, dziękuję",
        "Tak, dane się zgadzają.",
        "Tak, można przekazać dalej.",
        "Tak, to już mój numer.",
        "Tak, z tym numerem.",
        "Tak, z tymi danymi proszę przekazać.",
        "Tak, na to imię.",
    ],
)
def test_clear_consent(text):
    assert CONSENT.is_yes(text)


@pytest.mark.parametrize(
    "text",
    [
        "Mhm",
        "Dobrze",
        "Tak, zapisz jazdę",
        "Tak, jutro",
        "Nie",
        "Tak, Kowalska",
        "O kontakt",
        "Dalej",
        "Idźmy dalej",
        "Tak, chcę jeszcze zapytać",
        "Tak, będę po południu",
        "Tak, z tym numerem?",
        "Tak, z numerem żony",
        "Tak, w tym terminie",
        "Tak, tym autem",
    ],
)
def test_not_a_clear_consent(text):
    assert not CONSENT.is_yes(text)


@pytest.mark.parametrize(
    ("said", "expected"),
    [
        ([client("Tak")], SAY),
        ([agent("Podsumowuję: prośba o kontakt, sprawa"), client("Tak")], SAY),
        ([agent(SUMMARY)], HINT),
        ([agent(SUMMARY), client("Mhm")], HINT),
        ([agent(SUMMARY), client("Nie")], HINT),
        ([agent(SUMMARY), client("Nie, 201"), agent(CONSENT.question), client("Tak")], HINT),
        ([agent(SUMMARY), client("Ile kosztuje?"), agent("Pokazać kartę?"), client("Tak")], HINT),
    ],
)
def test_no_consent_saves_nothing(desk, contacts, said, expected):
    desk.check(**DETAILS, said_before=0)

    assert expected in desk.save(said)
    assert contacts.requests == {}


@pytest.mark.parametrize(
    "text",
    ["Dobrze.", "Okej", "No dobra", "Pewnie", "Jak najbardziej!", "Tak, może pani przekazać."],
)
def test_short_yes_right_after_the_question_saves(desk, contacts, text):
    desk.check(**DETAILS, said_before=0)

    assert desk.save([agent(SUMMARY), client(text)]) == {SAY: SAVED_TEXT}
    assert len(contacts.requests) == 1


@pytest.mark.parametrize(
    "said",
    [
        [agent(SUMMARY.removesuffix(f" {CONSENT.question}")), client("Dobrze")],
        [agent(SUMMARY), client("Ile kosztuje?"), agent("Pokazać kartę?"), client("Dobrze")],
        [agent(f"{SUMMARY} Czy pokazać auto?"), client("Okej")],
        *(
            [agent(SUMMARY), client(text)]
            for text in ("Dobrze, ale 201", "Okej?", "Może dobrze", "Dobrze, Kowalska", "Niedobrze")
        ),
    ],
)
def test_short_yes_is_not_enough_elsewhere(desk, contacts, said):
    desk.check(**DETAILS, said_before=0)

    desk.save(said)
    assert contacts.requests == {}


def test_yes_after_another_answer_counts_when_the_question_was_repeated(desk, contacts):
    desk.check(**DETAILS, said_before=0)
    talk = [agent(SUMMARY), client("Ile kosztuje?"), agent(f"86 900 zł. {CONSENT.question}")]

    assert desk.save([*talk, client("Tak")]) == {SAY: SAVED_TEXT}
    assert len(contacts.requests) == 1


def test_correction_needs_a_new_consent(desk, contacts):
    desk.check(**DETAILS, said_before=0)
    said = [agent(SUMMARY), client("Nie, 201 na końcu")]
    summary = desk.check(
        **{**DETAILS, "phone": "500100201", "client_words": [*WORDS, "Końcówka 201"]}, said_before=2
    )[SAY]

    assert "500 100 201" in summary
    assert SAY in desk.save([*said, client("Tak")])
    desk.save([*said, agent(summary), client("Tak")])
    assert [one.phone for one in contacts.requests.values()] == ["500100201"]


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"phone": "500 100"}, "cyfr"),
        ({"name": "brak"}, "imi"),
        ({"matter": " "}, "sprawę"),
        ({"matter": "x" * 121}, "sprawę"),
        ({"matter": "telefon 500 100 200"}, "bez numeru"),
        ({"matter": "kredyt, tel. 500.100.200"}, "bez numeru"),
        ({"matter": "kredyt, telefon pięćset sto dwieście"}, "bez numeru"),
    ],
)
def test_wrong_details_are_not_summarized(desk, change, problem):
    desk.check(**DETAILS, said_before=0)
    answer = desk.check(**{**DETAILS, **change}, said_before=0)

    assert SAY not in answer
    assert problem in answer[HINT]
    # Poprzednie podsumowanie też już nie czeka.
    assert "Żadna prośba nie czeka" in desk.save([agent(SUMMARY), client("Tak")])[HINT]


def test_matter_is_one_clean_line():
    assert parse_matter("  auto\n w rozliczeniu. ") == "auto w rozliczeniu"


@pytest.mark.parametrize(
    "matter",
    ["zmiana numeru telefonu", "rabat na Mazdę 6 za 86 900 zł", "telefon w sprawie jazdy o ósmej"],
)
def test_matter_may_have_other_numbers(matter):
    assert parse_matter(matter) == matter


def test_failed_save_is_repeated_with_the_same_key(desk, contacts):
    contacts.broken = True
    keys = []
    for broken in (True, False):
        contacts.broken = broken
        desk.check(**DETAILS, said_before=0)
        keys.append(desk._pending.key)
        answer = desk.save([agent(SUMMARY), client("Tak")])
        assert answer[SAY] == (DATABASE_ERROR if broken else SAVED_TEXT)

    assert keys[0] == keys[1]
    desk.check(**{**DETAILS, "name": "Ola", "client_words": [*WORDS, "Ola"]}, said_before=0)
    assert desk._pending.key != keys[0]


def test_after_a_failed_save_the_earlier_request_does_not_count_as_saved(desk, contacts):
    talk = [agent(SUMMARY), client("Tak")]
    desk.check(**DETAILS, said_before=0)
    desk.save(talk)
    for broken in (True, False):
        contacts.broken = broken
        summary = desk.check(**{**DETAILS, "matter": "rabat"}, said_before=2)[SAY]
        desk.save([*talk, agent(summary), client("Tak")])
        assert desk.can_say_saved is not broken

    assert len(contacts.requests) == 2


def test_unheard_summary_is_repeated_after_yes(desk):
    desk.check(**DETAILS, said_before=0)

    assert desk.unheard_summary([agent("Podsumowuję: prośba"), client("Tak")]) == SUMMARY
    assert desk.unheard_summary([agent("Podsumowuję: prośba"), client("Dobrze")]) == SUMMARY
    assert desk.unheard_summary([agent(SUMMARY), client("Tak")]) is None
    assert desk.unheard_summary([agent("Podsumowuję: prośba"), client("Ile?")]) is None


def test_no_removes_details_from_the_screen_and_a_new_summary_brings_them_back(desk):
    desk.check(**DETAILS, said_before=0)
    assert (desk.view.state, desk.view.phone, desk.question) == (
        "to_confirm",
        "500100200",
        CONSENT.question,
    )
    desk.notice_refusal([agent(SUMMARY), client("Nie, dziękuję")])
    assert (desk.view, desk.question) == (None, None)
    desk.check(**DETAILS, said_before=2)
    assert desk.view is not None


def test_set_aside_request_cannot_be_saved(desk, contacts):
    desk.check(**DETAILS, said_before=0)
    desk.set_aside()

    assert desk.view is None
    assert SAY not in desk.save([agent(SUMMARY), client("Tak")])
    assert contacts.requests == {}


@pytest.mark.parametrize(
    "text",
    ["Nie", "Nie, dziękuję.", "Nie trzeba", "Rezygnuję",
     "Nie chcę podawać numeru.", "Nie, nie chcę zostawiać swojego numeru", "Nie, ale dziękuję"],
)  # fmt: skip
def test_refusal(text):
    assert is_refusal(text)


@pytest.mark.parametrize(
    "text",
    ["Tak", "Nie, tylko Hanna", "Nie, 201", "Nie wiem", "Nieźle", "Nie, zły numer",
     "Nie chcę podawać tego numeru, tylko 500 100 201"],
)  # fmt: skip
def test_correction_is_not_a_refusal(text):
    assert not is_refusal(text)


@pytest.mark.parametrize(
    "text",
    ["Nie", "Nie chcę podawać numeru.", "Nie, ale dziękuję", "Może później",
     "Raczej nie, tylko pytam", "Dziękuję, obejdzie się", "Nie, jeden samochód mi wystarczy",
     "Nie, pokaż mi inne auto za 60 tysięcy"],
)  # fmt: skip
def test_declined_offer(text):
    assert declines_offer(text)
    assert refused_contact([agent(OFFER), client(text)])


@pytest.mark.parametrize(
    "text",
    ["Tak", "Tak, bo nie znam się na ratach", "Czemu nie", "Nie ma problemu", "Nie wiem",
     "Nie zrozumiałam", "Nie mam nic przeciwko", "Poproszę"],
)  # fmt: skip
def test_not_a_declined_offer(text):
    assert not declines_offer(text)


def test_correction_of_the_summary_is_not_a_refused_contact():
    assert not refused_contact([agent(SUMMARY), client("Nie, 201 na końcu")])
    assert refused_contact([agent(SUMMARY), client("Nie chcę zostawiać numeru")])


def test_refused_contact_is_remembered_until_the_client_asks():
    talk = [client("Chcę taniej"), agent(f"Cena jest stała. {OFFER}")]
    assert not refused_contact(talk)
    talk += [client("Nie, dziękuję"), agent(AFTER_REFUSAL), client("Pokaż Mazdę")]
    assert refused_contact(talk)
    assert not refused_contact([*talk, client("Jednak chcę rozmowę z pracownikiem")])


def test_no_to_another_question_is_not_a_refused_contact():
    assert not refused_contact([agent("Czy ma mieć automat?"), client("Nie")])


@pytest.mark.parametrize(
    ("words", "answer"),
    [
        (["Proszę o kontakt"], {SAY: DATA_QUESTION}),
        (["Anna"], {SAY: ASK_PHONE}),
        (["500 100 200"], {HINT: NAME_NOT_SAID}),
    ],
)
def test_invented_data_is_asked_for(desk, contacts, words, answer):
    assert desk.check(**{**DETAILS, "client_words": words}, said_before=0) == answer
    assert desk.view is None
    desk.save([agent(SUMMARY), client("Tak")])
    assert contacts.requests == {}


NO_DISCOUNT = "Nie mogę zmienić ceny auta, ale czy przekazać pracownikowi salonu prośbę o kontakt?"


@pytest.mark.parametrize(
    "offer",
    [
        *(OFFER, NEW_OFFER, NO_DISCOUNT, f"Nie znam rat. {OFFER}"),
        "Tego nie wiem. Czy zapisać prośbę o kontakt z pracownikiem salonu?",
    ],
)
@pytest.mark.parametrize("answer", ["Tak, bardzo proszę.", "Tak", "Dobrze.", "No jasne, poproszę."])
def test_agreement_to_contact_needs_client_data(offer, answer):
    assert agrees_to_contact([client("Chcę raty"), agent(offer), client(answer)])


@pytest.mark.parametrize(
    ("offer", "answer"),
    [
        (OFFER, "Nie, dziękuję."),
        (OFFER, "Tak, ale najpierw pokaż inne auta."),
        (OFFER, "To proszę zapisać, że cena jest z rabatem."),
        (OFFER, "Tak, a kiedy zadzwonią?"),
        (OFFER, "Dobrze?"),
        (OFFER, "Tak, Anna, 601 234 045."),
        (OFFER, "Szukam Mazdy."),
        # Tu „tak” znaczy coś innego.
        (CONSENT.question, "Tak"),
        ("Czy umówić jazdę próbną?", "Tak"),
        ("Czy zapisać tę jazdę?", "Tak"),
        ("Czy przekazać pracownikowi prośbę, czy pokazać inne auta?", "Tak"),
        ("Czy przekazać prośbę pracownikowi albo pokazać inne auta?", "Tak"),
        ("Czy przekazać pracownikowi", "Tak"),
        (f"{OFFER} Mogę też pokazać auta.", "Tak"),
    ],
)
def test_other_answers_are_left_to_the_model(offer, answer):
    assert not agrees_to_contact([client("Chcę raty"), agent(offer), client(answer)])


@pytest.mark.parametrize("earlier", ["Mam na imię Anna.", "601 234 045", "Nazywam się Jan."])
def test_data_given_earlier_is_not_asked_for_again(earlier):
    assert not agrees_to_contact([client(earlier), agent(OFFER), client("Tak")])


def test_agreement_needs_the_offer_just_before():
    assert not agrees_to_contact([])
    assert not agrees_to_contact([client("Tak")])
    assert not agrees_to_contact([agent(OFFER)])
    assert not agrees_to_contact([agent(OFFER), client("Tak"), client("Tak")])


@pytest.mark.parametrize(
    ("name", "phone"),
    [("", ""), ("Klient", "999999999"), ("klient", "brak"), ("Kamil", "500 600 700"), (" ", "-")],
)
def test_empty_or_invented_data_becomes_a_question(name, phone):
    contacts = MemoryContacts()
    desk = ContactDesk(contacts, lambda: NOW)
    words = ["Chcę raty", "Tak, bardzo proszę."]

    assert desk.check(name, phone, "raty", 0, words) == {SAY: DATA_QUESTION}
    assert desk.view is None
    desk.save([agent(DATA_QUESTION), client("Tak")])
    assert contacts.requests == {}
