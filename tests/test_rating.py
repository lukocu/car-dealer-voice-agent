import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from livekit.agents import APIConnectionError

from app import rating_model
from app.contacts import ContactRequest
from app.conversations import HIDDEN_NUMBER, BookedDrive, Conversation, Message
from app.rating import Rating, drive_rating
from app.rating_model import AnswerRejected, RatingFailed, rate

NOW = datetime(2027, 1, 2, 10, tzinfo=UTC)
GOOD = {
    "basis": "Klient szuka kombi do 40 000 zł.",
    "level": "warm",
    "reason_detail": "Passat był dla klienta za drogi.",
    "reason": "price",
}


class FakeModel:
    """Zwraca gotowy tekst i zapamiętuje, co dostał."""

    def __init__(self, text="", error=None, delay=0):
        self.text, self.error, self.delay = text, error, delay
        self.calls = []

    def chat(self, **call):
        self.calls.append(call)
        return self

    async def collect(self):
        await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        usage = SimpleNamespace(prompt_tokens=400, completion_tokens=60)
        return SimpleNamespace(text=self.text, usage=usage)


def talk(*lines, contacts=()):
    messages = tuple(
        Message("client" if number % 2 == 0 else "assistant", text, NOW)
        for number, text in enumerate(lines)
    )
    return Conversation(1, NOW, NOW, messages, (), tuple(contacts), False)


def contact(name="Anna", matter="kredyt na Passata"):
    return ContactRequest(
        id=1,
        client_name=name,
        matter=matter,
        created_at=NOW,
        conversation_id=1,
        is_example=False,
        phone="501234567",
        handled_at=None,
    )


TALK = talk("Szukam kombi do 40 tysięcy", "Mam Passata za 57 000 zł.", "Za drogo, do widzenia")


def ask(conversation=TALK, **changes):
    model = FakeModel(json.dumps(GOOD | changes))
    rating, usage = asyncio.run(rate(model, conversation))
    assert (usage.input_tokens, usage.output_tokens) == (400, 60)
    return rating


def test_booked_drive_is_hot_without_ai():
    drives = [BookedDrive(car, NOW, "Anna", "501234567") for car in ("Kia Ceed", "Kia Ceed")]
    assert drive_rating(drives) == Rating("hot", "Klient umówił jazdę próbną: Kia Ceed.")
    assert drive_rating([]) is None


def test_good_answer_becomes_rating():
    assert ask() == Rating("warm", GOOD["basis"], "price", GOOD["reason_detail"])


def test_rating_hides_sentences_in_logs():
    assert "kombi" not in repr(ask())
    assert "Passat" not in repr(ask())


@pytest.mark.parametrize("level", ["hot", "warm", "cold"])
def test_client_without_a_free_slot_is_hot(level):
    assert ask(level=level, reason="no_slot").level == "hot"


def test_extra_sentences_are_removed():
    assert ask(level="unclear") == Rating("unclear", None)
    assert ask(reason="not_said") == Rating("warm", GOOD["basis"], "not_said")


@pytest.mark.parametrize(
    "sentence",
    [
        "",
        "  ",
        "Aż",
        "a" * 201,
        "Klient szuka kombi.\nPilnie.",
        "Klient prosi o telefon pod 501 234 567.",
        "Numer klienta to pięćset jeden dwieście trzydzieści cztery.",
        f"Klient podał {HIDDEN_NUMBER}.",
        "Klient chce auto za 45 000 zł.",
        "Klient ma dziesięć tysięcy euro.",
        "Anna szuka kombi.",
        "Klientka Annie podobna szuka kombi.",
    ],
)
@pytest.mark.parametrize("place", ["basis", "reason_detail"])
def test_bad_sentence_is_rejected_without_quoting(place, sentence):
    conversation = talk(*(message.text for message in TALK.messages), contacts=[contact()])
    with pytest.raises(AnswerRejected) as caught:
        ask(conversation, **{place: sentence})
    assert not sentence.strip() or sentence not in str(caught.value)


@pytest.mark.parametrize("said", ["do 40", "do 40 tysięcy", "do 40 000 zł", "czterdziestu 1000"])
def test_amount_from_conversation_is_allowed(said):
    assert ask(talk(f"Szukam kombi {said}")).basis == GOOD["basis"]


@pytest.mark.parametrize(
    ("said", "sentence"),
    [
        ("SUV do osiemdziesięciu", "Klient szuka SUV-a do 80 000 zł."),
        ("tak do pięćdziesiątki", "Klient ma do 50 000 zł."),
        ("najwyżej trzydziestka", "Klient ma do 30 000 zł."),
        ("mam dwudziestkę", "Klient ma 20 000 zł."),
        ("do setki", "Klient ma do 100 000 zł."),
        ("mam sto dwadzieścia", "Klient ma 120 000 zł."),
        ("czterdzieści, pięćdziesiąt", "Klient ma od 40 000 zł do 50 000 zł."),
        ("czterdzieści pięćdziesiąt", "Klient ma od 40 000 zł do 50 000 zł."),
        ("rata do 800", "Klient chce ratę do 800 zł."),
        ("rata do ośmiuset", "Klient chce ratę do 800 zł."),
        ("wpłacę 1 500", "Klient ma 1500 zł wpłaty."),
        ("półtora tysiąca wpłaty", "Klient ma 1500 zł wpłaty."),
    ],
)
def test_amount_said_in_short_is_allowed(said, sentence):
    assert ask(talk(said), basis=sentence, reason="not_said").basis == sentence


@pytest.mark.parametrize(
    ("said", "sentence"),
    [
        ("mam sto dwadzieścia", "Klient ma 125 000 zł."),
        ("do osiemdziesięciu", "Klient ma do 85 000 zł."),
        ("rata do 800", "Klient chce ratę do 900 zł."),
        ("czterdzieści, pięćdziesiąt", "Klient ma 90 000 zł."),
    ],
)
def test_amount_changed_by_ai_is_rejected(said, sentence):
    with pytest.raises(AnswerRejected):
        ask(talk(said), basis=sentence, reason="not_said")


@pytest.mark.parametrize(
    ("name", "form"),
    [
        ("Ewa", "Ewy"),
        ("Ola", "Oli"),
        ("Jan", "Janem"),
        ("Marek", "Marka"),
        ("Paweł", "Pawłowi"),
        ("Beata", "Beacie"),
        ("Monika", "Monice"),
    ],
)
def test_inflected_name_is_rejected(name, form):
    with pytest.raises(AnswerRejected):
        ask(talk("Kombi do 40", contacts=[contact(name)]), basis=f"Auto jest dla {form}.")


@pytest.mark.parametrize("name", ["Jan", "Ewa", "Kamil", "Marek", "Ola", "Tomasz"])
def test_car_names_are_not_client_names(name):
    sentence = "Klient szuka Mazdy, Kii, Opla, Audi, Forda, Toyoty lub Škody."
    conversation = talk("Kombi do 40", contacts=[contact(name)])
    assert ask(conversation, basis=sentence, reason="not_said").basis == sentence


def test_sentence_is_tidied():
    assert ask(basis=" Klient szuka kombi do 40000 zł. ").basis == GOOD["basis"]


def test_common_words_are_not_names():
    conversation = talk("Szukam kombi do 40 tysięcy", contacts=[contact("Kamil K")])
    assert ask(conversation).level == "warm"


def test_model_gets_no_phone_or_name_field():
    model = FakeModel(json.dumps(GOOD))
    asyncio.run(
        rate(
            model,
            talk(
                "Mój numer to 501 234 567",
                "Powtarzam: 501-234-567.",
                "Kombi do 40 tysięcy",
                contacts=[contact("Zenobia", "oddzwonić na 601234567 w sprawie kredytu")],
            ),
        )
    )
    (call,) = model.calls
    instructions, data = call["chat_ctx"].items
    assert (instructions.role, data.role) == ("system", "user")
    sent = data.text_content
    assert "kredytu" in sent
    assert "Kombi do 40 tysięcy" in sent
    assert "Zenobia" not in sent
    for number in ("501 234 567", "501-234-567", "501234567", "601234567"):
        assert number not in sent
    assert "Kombi" not in instructions.text_content
    assert call["conn_options"].max_retry == 0


@pytest.mark.parametrize(
    ("heard", "sent"),
    [
        ("Do dwudziestu pięciu 1000.", "Do dwudziestu pięciu tysięcy."),
        ("Pojemność 1000 i cena od 1000", "Pojemność 1000 i cena od 1000"),
    ],
)
def test_thousands_from_speech_recognition_are_fixed(heard, sent):
    assert json.loads(rating_model.transcript(talk(heard)))["rozmowa"][0]["tekst"] == sent


def test_interrupted_message_is_marked():
    message = Message("assistant", "Mam trzy", NOW, interrupted=True)
    sent = json.loads(rating_model.transcript(Conversation(1, NOW, NOW, (message,), (), (), False)))
    assert sent["rozmowa"] == [{"kto": "asystent", "tekst": "Mam trzy", "przerwane": True}]


@pytest.mark.parametrize(
    "text",
    [
        "",
        "to nie jest JSON",
        "{}",
        json.dumps(GOOD | {"level": "lukewarm"}),
        json.dumps(GOOD | {"reason": "weather"}),
        json.dumps(GOOD | {"reason": None}),
    ],
)
def test_bad_layout_is_rejected(text):
    with pytest.raises(AnswerRejected) as caught:
        asyncio.run(rate(FakeModel(text), TALK))
    assert str(caught.value) == "zły układ odpowiedzi"


def test_too_slow_model_fails(monkeypatch):
    monkeypatch.setattr(rating_model, "TIMEOUT_S", 0.01)
    with pytest.raises(RatingFailed):
        asyncio.run(rate(FakeModel(json.dumps(GOOD), delay=5), TALK))


def test_service_error_does_not_leak_content():
    model = FakeModel(error=APIConnectionError("Szukam kombi"))
    with pytest.raises(RatingFailed) as caught:
        asyncio.run(rate(model, TALK))
    assert not isinstance(caught.value, AnswerRejected)
    assert "kombi" not in str(caught.value)
    assert len(model.calls) == 1
