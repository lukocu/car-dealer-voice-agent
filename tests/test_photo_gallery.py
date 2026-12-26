from probe.photo_gallery import build_gallery

CAR = {
    "id": "7",
    "brand": "Testowa",
    "model": "<b>Marka</b>",
    "year": "2020",
    "colour": "biały",
    "body_type": "SUV",
    "generation": "I",
}
PHOTO = {
    "file": "photos/testowa.jpg",
    "car_id": 7,
    "author": "Jan Testowy",
    "license": "CC BY 2.0",
    "license_url": "https://creativecommons.org/licenses/by/2.0/",
    "source_url": "https://commons.wikimedia.org/wiki/File:Test.jpg",
    "changes": "Przycięte.",
}


def test_gallery_shows_photo_with_credit_next_to_car_data():
    page = build_gallery([CAR], [PHOTO], [])
    assert "Zdjęcia aut: 1 z 1" in page
    assert 'src="../design/photos/testowa.jpg"' in page
    assert "2020, biały, SUV" in page
    assert "Jan Testowy" in page and "CC BY 2.0" in page and "Przycięte." in page
    assert "<b>Marka" not in page


def test_gallery_shows_reason_when_there_is_no_photo():
    page = build_gallery([CAR], [], [{"car_id": 7, "reason": "Brak wolnej licencji."}])
    assert "Zdjęcia aut: 0 z 1" in page
    assert "Brak zdjęcia" in page and "Brak wolnej licencji." in page
