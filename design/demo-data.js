// Dane scenki dla obu makiet. Auta pochodzą z cars_50.csv, opisy zdjęć z photos.json.
window.DEMO_DATA = {
  "request": "Szukam rodzinnego SUV-a na benzynę, do 80 tysięcy złotych.",
  "conversation": [
    {
      "speaker": "agent",
      "text": "Dzień dobry, tu asystent AI salonu. Jakiego auta Pan lub Pani szuka?",
      "car_id": null
    },
    {
      "speaker": "client",
      "text": "Szukam rodzinnego SUV-a na benzynę, do 80 tysięcy złotych.",
      "car_id": null
    },
    {
      "speaker": "agent",
      "text": "Mam trzy takie auta. Pierwszy to biały Nissan Qashqai z 2015 roku za 52 000 zł. Ma dach panoramiczny, klimatyzację dwustrefową oraz czujniki parkowania z przodu i z tyłu.",
      "car_id": 95
    },
    {
      "speaker": "agent",
      "text": "Drugi to czarny Mitsubishi Outlander z 2016 roku za 74 900 zł.",
      "car_id": 90
    },
    {
      "speaker": "agent",
      "text": "Trzecia jest czarna Kia Sportage z 2014 roku za 62 000 zł, z najmniejszym przebiegiem: 26 100 km.",
      "car_id": 70
    }
  ],
  "cars": [
    {
      "id": 95,
      "brand": "Nissan",
      "model": "Qashqai",
      "version": "1.2 DIG-T Acenta",
      "year": 2015,
      "price_pln": 52000,
      "mileage_km": 70403,
      "power_hp": 115,
      "engine_cm3": 1197,
      "fuel": "benzyna",
      "transmission": "manualna",
      "drive": "przedni",
      "body_type": "SUV",
      "doors": 5,
      "colour": "biały",
      "features": [
        "czujniki parkowania tył",
        "klimatyzacja automatyczna",
        "tempomat",
        "alufelgi",
        "dach panoramiczny",
        "klimatyzacja dwustrefowa",
        "relingi dachowe",
        "światła LED",
        "czujniki parkowania przód",
        "Isofix"
      ],
      "generation": "II (2013-)",
      "photo": {
        "file": "photos/nissan-qashqai.jpg",
        "title": "Nissan Qashqai 1.6 dCi ALL-MODE 4x4i Tekna Qab-Pearl-White-Metallic Vorderansicht Bahndamm",
        "author": "Kickaffe (Mario von Berg)",
        "license": "CC BY-SA 3.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/3.0/",
        "source_url": "https://commons.wikimedia.org/wiki/File:Nissan_Qashqai_1.6_dCi_ALL-MODE_4x4i_Tekna_Qab-Pearl-White-Metallic_Vorderansicht_Bahndamm.jpg",
        "changes": "Przycięte do 16:10, zmniejszone, rozjaśnione, zakryta tablica rejestracyjna, zamazana naklejka na szybie."
      }
    },
    {
      "id": 90,
      "brand": "Mitsubishi",
      "model": "Outlander",
      "version": "2.0 City Style 2WD",
      "year": 2016,
      "price_pln": 74900,
      "mileage_km": 91765,
      "power_hp": 150,
      "engine_cm3": 1998,
      "fuel": "benzyna",
      "transmission": "manualna",
      "drive": "przedni",
      "body_type": "SUV",
      "doors": 5,
      "colour": "czarny",
      "features": [
        "klimatyzacja automatyczna",
        "relingi dachowe",
        "Bluetooth",
        "klimatyzacja dwustrefowa",
        "alufelgi",
        "Isofix",
        "światła LED",
        "tempomat"
      ],
      "generation": "III (2012-)",
      "photo": {
        "file": "photos/mitsubishi-outlander.jpg",
        "title": "Mitsubishi Outlander - PHEV - Free Car Picture - Give Credit Via Link",
        "author": "Motor Verso (www.motorverso.com)",
        "license": "CC BY 2.0",
        "license_url": "https://creativecommons.org/licenses/by/2.0/",
        "source_url": "https://commons.wikimedia.org/wiki/File:Mitsubishi_Outlander_-_PHEV_-_Free_Car_Picture_-_Give_Credit_Via_Link.jpg",
        "changes": "Przycięte do 16:10, zmniejszone, zakryta tablica rejestracyjna."
      }
    },
    {
      "id": 70,
      "brand": "Kia",
      "model": "Sportage",
      "version": "1.6 GDI L 2WD",
      "year": 2014,
      "price_pln": 62000,
      "mileage_km": 26100,
      "power_hp": 135,
      "engine_cm3": 1591,
      "fuel": "benzyna",
      "transmission": "manualna",
      "drive": "przedni",
      "body_type": "SUV",
      "doors": 5,
      "colour": "czarny",
      "features": [
        "relingi dachowe",
        "tempomat",
        "Bluetooth",
        "Isofix",
        "podgrzewana szyba przednia",
        "alufelgi",
        "klimatyzacja automatyczna",
        "światła LED"
      ],
      "generation": "III (2010-2015)",
      "photo": {
        "file": "photos/kia-sportage.jpg",
        "title": "Kia Sportage diesel registered December 2013 1995cc",
        "author": "Charles01",
        "license": "CC BY-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        "source_url": "https://commons.wikimedia.org/wiki/File:Kia_Sportage_diesel_registered_December_2013_1995cc.jpg",
        "changes": "Przycięte do 16:10, zmniejszone, usunięta osoba w tle."
      }
    }
  ]
};
