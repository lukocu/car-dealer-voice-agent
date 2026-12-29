import type { ReactNode } from "react";
import "../styles/tokens.css";
import "../styles/base.css";
import "../styles/report.css";
import { BarChart } from "./BarChart.tsx";
import { day, number, percent, usd } from "./format.ts";
import { LEAST_CORRECT, type Results, severe, VARIANTS } from "./results.ts";
import { Table } from "./Table.tsx";

const goal = `próg ${percent(LEAST_CORRECT)}`;

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="section">
      <h2>{title}</h2>
      {children}
    </section>
  );
}

function Numbers({ children }: { children: ReactNode }) {
  return (
    <details className="numbers">
      <summary>Pokaż liczby w tabeli</summary>
      {children}
    </details>
  );
}

function Verdict({ results }: { results: Results }) {
  const now = results.warianty.obecny;
  const after = results.po_poprawce_kontroli.warianty.obecny;
  return (
    <header className="verdict">
      <p className="verdict__eyebrow">Raport z testu asystenta salonu</p>
      <h1>Czy tej rozmowie można zaufać?</h1>
      <p className="verdict__answer">Jeszcze nie w pełni.</p>
      <p className="verdict__lead">
        Agent nie podał klientowi żadnej złej ceny ani złego terminu i niczego nie zapisał bez zgody. Za często myli się
        jednak w drobniejszych sprawach.
      </p>
      <dl className="tiles">
        <div className="tile">
          <dt>Groźne błędy</dt>
          <dd className="tile__value">{severe(now)}</dd>
          <dd>na {now.rozmowy} rozmów próbnych</dd>
        </div>
        <div className="tile">
          <dt>Poprawne rozmowy</dt>
          <dd className="tile__value">{percent(now.poprawne_udzial)}</dd>
          <dd>{goal}, więc jeszcze brakuje</dd>
        </div>
        <div className="tile">
          <dt>Miesiąc rozmów</dt>
          <dd className="tile__value">{usd(now.miesiac_usd)}</dd>
          <dd>limit {number(results.limit_miesieczny_usd)} USD, mieści się</dd>
        </div>
      </dl>
      <p className="note">
        Część błędów popełniła sama kontrola. Po jej poprawieniu wychodzi{" "}
        <strong>{percent(after.poprawne_udzial)}</strong>, czyli powyżej progu. Poprawki powstały już po obejrzeniu
        wyników, więc liczy się pierwszy wynik, a rozstrzygnie nowy test.
      </p>
    </header>
  );
}

function Variants({ results }: { results: Results }) {
  const fixed = results.po_poprawce_kontroli.warianty;
  return (
    <Section title="Cztery warianty">
      <p>Każdy dostał te same {results.warianty.obecny.rozmowy} rozmów. Groźny błąd to zła cena, zły termin albo zapis bez zgody.</p>
      <BarChart
        title="Poprawne rozmowy"
        top={1}
        limit={LEAST_CORRECT}
        limitText={goal}
        bars={VARIANTS.map(({ key, name, model }) => ({
          label: name,
          note: model,
          value: results.warianty[key].poprawne_udzial,
          text: percent(results.warianty[key].poprawne_udzial),
          dot: fixed[key].poprawne_udzial,
        }))}
      />
      <Table
        caption="Wyniki czterech wariantów"
        head={["Wariant", "Poprawne", "Po poprawce", "Groźne błędy"]}
        rows={VARIANTS.map(({ key, name }) => {
          const one = results.warianty[key];
          return [name, percent(one.poprawne_udzial), percent(fixed[key].poprawne_udzial), severe(one)];
        })}
      />
    </Section>
  );
}

function Guards({ results }: { results: Results }) {
  const now = results.warianty.obecny;
  const bare = results.warianty["bez-blokad"];
  const stopped = now.zatrzymane_przez_kod;
  const review = results.przeglad.warianty["bez-blokad"];
  return (
    <Section title="Co dają zabezpieczenia">
      <p>Blokada zatrzymuje zdanie ze złą ceną lub terminem, zanim klient je usłyszy.</p>
      <dl className="pair">
        <div className="pair__side">
          <dt>Z blokadami</dt>
          <dd className="tile__value">{severe(now)}</dd>
          <dd>
            groźnych błędów. Kod zatrzymał {stopped.ceny + stopped.terminy + stopped.zapisy} wypowiedzi z niepotwierdzonym
            terminem.
          </dd>
        </div>
        <div className="pair__side pair__side--bad">
          <dt>Bez blokad</dt>
          <dd className="tile__value">{severe(bare)}</dd>
          <dd>
            groźne błędy: {bare.grozne_bledy.ceny} zła cena i {bare.grozne_bledy.terminy} złe terminy.
          </dd>
        </div>
      </dl>
      <p className="quiet">
        Różnica jest mała, więc to wskazówka, a nie dowód. W przeglądzie bez znajomości wariantu AI uznało za groźny{" "}
        {review.grozne_wedlug_przegladu} z tych {review.grozne_wedlug_programu} błędów.
      </p>
    </Section>
  );
}

function Topics({ results }: { results: Results }) {
  const fixed: Record<string, number> = results.po_poprawce_kontroli.warianty.obecny.grupy;
  const groups = Object.entries(results.warianty.obecny.grupy).map(([name, share]) => ({
    name,
    share,
    after: fixed[name] ?? share,
  }));
  return (
    <Section title="W czym agent się myli">
      <p>Najsłabsze są terminy. Agent czasem nie mówi, że dzień jest za daleko albo że to święto.</p>
      <BarChart
        title="Poprawne rozmowy według tematu"
        top={1}
        limit={LEAST_CORRECT}
        limitText={goal}
        bars={groups.map(({ name, share, after }) => ({ label: name, value: share, text: percent(share), dot: after }))}
      />
      <Numbers>
        <Table
          caption="Poprawne rozmowy obecnego agenta według tematu"
          head={["Temat", "Poprawne", "Po poprawce"]}
          rows={groups.map(({ name, share, after }) => [name, percent(share), percent(after)])}
        />
      </Numbers>
    </Section>
  );
}

function Models({ results }: { results: Results }) {
  const { obecny: now, tanszy: cheap, mocniejszy: strong } = results.warianty;
  const change = results.po_poprawce_kontroli.zmiana_modelu.mocniejszy;
  const [low = 0, high = 0] = change.przedzial_95;
  return (
    <Section title="Czy zmienić model AI">
      <p>
        <strong>Nie.</strong> Żaden z dwóch modeli nie spełnił zasad ustalonych przed testem.
      </p>
      <BarChart
        title="Cały rachunek za miesiąc"
        top={Math.max(...VARIANTS.map(({ key }) => results.warianty[key].miesiac_usd))}
        limit={results.limit_miesieczny_usd}
        limitText={`limit ${number(results.limit_miesieczny_usd)} USD`}
        bars={VARIANTS.map(({ key, name }) => ({
          label: name,
          value: results.warianty[key].miesiac_usd,
          text: usd(results.warianty[key].miesiac_usd),
        }))}
      />
      <ul className="list">
        <li>
          <strong>Tańszy:</strong> {percent(cheap.poprawne_udzial)} poprawnych rozmów, a rachunek niższy tylko o{" "}
          {usd(now.miesiac_usd - cheap.miesiac_usd)}.
        </li>
        <li>
          <strong>Mocniejszy:</strong> zaczyna odpowiadać po {number(strong.pierwszy_fragment_s.mediana, 2)} s zamiast{" "}
          {number(now.pierwszy_fragment_s.mediana, 2)} s. Po poprawce kontroli ma o{" "}
          {number(change.roznica_poprawnych * 100, 1)} punktu procentowego więcej poprawnych rozmów, ale to może być
          przypadek: przedział sięga od {number(low * 100)} do {number(high * 100)}.
        </li>
      </ul>
      <p className="quiet">Czas dotyczy pierwszego fragmentu tekstu z modelu, a nie całej odpowiedzi głosem.</p>
    </Section>
  );
}

function Voices({ results }: { results: Results }) {
  const { glosy: voices, limit_miesieczny_usd: limit } = results;
  const { google, elevenlabs } = voices.miesiac_usd;
  const heard = voices.odsluch;
  return (
    <Section title="Czy zmienić głos">
      <p>
        <strong>Nie zalecamy.</strong> Z głosem ElevenLabs v4 Turbo rachunek przekroczyłby limit, nawet gdyby ten głos
        wygrał wszystkie porównania.
      </p>
      <BarChart
        title="Cały rachunek za miesiąc"
        top={elevenlabs}
        limit={limit}
        limitText={`limit ${number(limit)} USD`}
        bars={[
          { label: "Google Aoede", note: "obecny głos", value: google, text: usd(google) },
          { label: "ElevenLabs", note: "v4 Turbo", value: elevenlabs, text: usd(elevenlabs) },
        ]}
      />
      {heard ? (
        <>
          <Table
            caption="Wynik odsłuchu w ciemno"
            head={["Głos", "Wygrane pary", "Złe wymowy", "Pierwszy dźwięk", "Cisza przed słowem"]}
            rows={(["google", "elevenlabs"] as const).map((key) => [
              key === "google" ? "Google Aoede" : "ElevenLabs v4 Turbo",
              heard.wygrane[key],
              heard.bledy_wymowy[key],
              `${number(heard.pierwszy_fragment_s[key], 2)} s`,
              `${number(heard.cisza_na_poczatku_s[key], 2)} s`,
            ])}
          />
          <p className="quiet">
            Bez różnicy: {heard.wygrane.bez_roznicy} z {voices.pary} par. Oceniała jedna osoba, więc to jej gust, a nie
            dowód. Teksty były wcześniej dopasowane do wymowy głosu Google.
          </p>
        </>
      ) : (
        <p className="waiting">
          Odsłuch {voices.pary} par nagrań w ciemno jeszcze się nie odbył. Jego wynik pojawi się w tym miejscu i pokaże
          tylko, czy różnicę słychać.
        </p>
      )}
    </Section>
  );
}

function Hearing({ results }: { results: Results }) {
  const speech = results.rozpoznawanie_mowy;
  const rows = [
    ["Numery telefonu", speech.numery],
    ["Daty i godziny", speech.terminy],
    ["Marki i modele", speech.auta],
    ["Marki i modele po dopasowaniu do oferty", speech.auta_po_dopasowaniu],
  ] as const;
  return (
    <Section title="Czy agent dobrze słyszy">
      <p>
        To wynik wcześniejszej próby z {day(speech.dzien)}, na nagraniach z syntezatora mowy. Prawdziwy klient w hałasie
        jest trudniejszy.
      </p>
      <Table
        caption={`Co rozpoznaje ${speech.usluga}`}
        head={["Co klient mówi", "Bez błędu"]}
        rows={rows.map(([name, part]) => [
          name,
          `${percent(part.dobrze / part.wszystkie)} (${part.dobrze}/${part.wszystkie})`,
        ])}
      />
    </Section>
  );
}

function Examples({ results }: { results: Results }) {
  return (
    <Section title="Przykłady">
      <p>Krótkie wycinki z testu. Rozmowy są zmyślone.</p>
      <ul className="examples">
        {results.przyklady.map((one) => (
          <li className="example" key={one.mowi_agent}>
            <h3>
              <span className={one.grozny ? "example__kind example__kind--bad" : "example__kind"}>{one.rodzaj}</span>
              <span className="example__variant">{VARIANTS.find(({ key }) => key === one.wariant)?.name}</span>
            </h3>
            <p className="example__client">
              <b>Klient</b> {one.mowi_klient}
            </p>
            <p className="example__agent">
              <b>Agent</b> {one.mowi_agent}
            </p>
            <p>{one.wyjasnienie}</p>
          </li>
        ))}
      </ul>
    </Section>
  );
}

function Method({ results }: { results: Results }) {
  return (
    <Section title="Czego ten wynik nie mówi">
      <ul className="list">
        <li>
          <strong>Zero błędów to nie zero ryzyka.</strong> Przy {results.scenariusze} różnych rozmowach groźny błąd nadal
          może się zdarzać w około {number(results.ryzyko_mimo_zera_bledow * 100)}% podobnych sytuacji.
        </li>
        <li>
          <strong>Rozmowy były pisane.</strong> Test nie sprawdza słuchu ani głosu.
        </li>
        <li>
          <strong>Sprawdzało AI, a nie człowiek.</strong> Scenariusze napisał agent AI, który pomagał budować asystenta.
          Próbkę rozmów też przejrzało AI.
        </li>
      </ul>
      <details className="numbers">
        <summary>Jak powstał wynik</summary>
        <p>
          {results.scenariusze} rozmów po {results.powtorki} powtórek w każdym z czterech wariantów. Test kosztował{" "}
          {usd(results.koszt_testu_usd)}. Zasady powstały przed testem i nie zmieniły się po nim.
        </p>
        <p>
          Rachunek to {results.minuty_miesiecznie} minut rozmów miesięcznie, ceny od {day(results.ceny_od)} i darmowy
          limit głosu Google.
        </p>
        <p>Poprawki kontroli objęły wszystkie warianty:</p>
        <ul className="list">
          {Object.values(results.po_poprawce_kontroli.opis).map((text) => (
            <li key={text}>{text}</li>
          ))}
        </ul>
      </details>
    </Section>
  );
}

export function Report({ results }: { results: Results }) {
  return (
    <main className="report">
      <Verdict results={results} />
      <Variants results={results} />
      <Guards results={results} />
      <Topics results={results} />
      <Models results={results} />
      <Voices results={results} />
      <Hearing results={results} />
      <Examples results={results} />
      <Method results={results} />
    </main>
  );
}
