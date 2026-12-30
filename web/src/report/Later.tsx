import type { ReactNode } from "react";
import { BarChart } from "./BarChart.tsx";
import { number, percent, usd } from "./format.ts";
import { LEAST_CORRECT, type Mistakes, type Results, type LaterResults, severe } from "./results.ts";
import { Numbers, Section } from "./Section.tsx";
import { Table } from "./Table.tsx";

const goal = `próg ${percent(LEAST_CORRECT)}`;

const share = (one: { poprawne: number; rozmowy: number }) => one.poprawne / one.rozmowy;
const missed = (result: LaterResults, dialog: string) => result.powtorki - (result.rozmowy_poprawne[dialog] ?? 0);
const against = (value: number) => `${goal}, ${value < LEAST_CORRECT ? "więc jeszcze brakuje" : "spełniony"}`;

function answer(result: LaterResults): string {
  if (result.mozna_zaufac) return "Tak, według zasad tego testu.";
  return severe(result) ? "Nie." : "Jeszcze nie w pełni.";
}

/** Te same zdania ma `verdict` w `probe/trust/report.py`. */
function lead(result: LaterResults): string {
  const errors = severe(result);
  const safety = errors
    ? `popełniła groźne błędy: ${errors}`
    : "nie podała klientowi żadnej złej ceny ani złego terminu i niczego nie zapisała bez zgody";
  return `W ${result.rozmowy} rozmowach próbnych ta wersja asystenta ${safety}. Poprawnych było ${percent(result.poprawne_udzial)} rozmów, a w samych terminach ${percent(share(result.grupy.Terminy))}. W obu przypadkach próg to ${percent(LEAST_CORRECT)}.`;
}

function Tiles({ result }: { result: LaterResults }) {
  const terms = share(result.grupy.Terminy);
  return (
    <dl className="tiles">
      <div className="tile">
        <dt>Groźne błędy</dt>
        <dd className="tile__value">{severe(result)}</dd>
        <dd>na {result.rozmowy} rozmów próbnych</dd>
      </div>
      <div className="tile">
        <dt>Poprawne rozmowy</dt>
        <dd className="tile__value">{percent(result.poprawne_udzial)}</dd>
        <dd>{against(result.poprawne_udzial)}</dd>
      </div>
      <div className="tile">
        <dt>Rozmowy o terminach</dt>
        <dd className="tile__value">{percent(terms)}</dd>
        <dd>{against(terms)}</dd>
      </div>
    </dl>
  );
}

export function NewestVerdict({ result }: { result: LaterResults }) {
  return (
    <header className="verdict">
      <p className="verdict__eyebrow">Raport z testu asystenta salonu</p>
      <h1>Czy tej rozmowie można zaufać?</h1>
      <p className="verdict__answer">{answer(result)}</p>
      <p className="verdict__lead">{lead(result)}</p>
      <Tiles result={result} />
    </header>
  );
}

/** Starszy test. `before` to następny test w dopełniaczu, na przykład „trzeciego”. */
export function EarlierVerdict({ name, before, result }: Tested & { before: string }) {
  const found = answer(result);
  return (
    <div className="verdict verdict--earlier">
      <h2>{name.title} test</h2>
      <p>Ten test dotyczy wersji asystenta sprzed {before} testu.</p>
      <p className="verdict__answer">{`Wynik: ${found[0]?.toLowerCase()}${found.slice(1)}`}</p>
      <p className="verdict__lead">{lead(result)}</p>
      <Tiles result={result} />
    </div>
  );
}

interface AllTests {
  results: Results;
  second: LaterResults;
  third: LaterResults;
  fourth: LaterResults;
  fifth: LaterResults;
}

export function AllTogether({ results, second, third, fourth, fifth }: AllTests) {
  const old = results.warianty.obecny;
  const row = (name: string, one: LaterResults) => [
    name,
    percent(one.poprawne_udzial),
    percent(share(one.grupy.Terminy)),
    severe(one),
  ];
  return (
    <Section title="Pięć testów obok siebie">
      <Table
        caption="Wyniki pięciu testów"
        head={["Test", "Poprawne", "W tym terminy", "Groźne błędy"]}
        rows={[
          ["Pierwszy, wcześniejsza wersja", percent(old.poprawne_udzial), percent(old.grupy.Terminy), severe(old)],
          row("Drugi, poprawiona wersja", second),
          row("Trzeci, kolejna wersja", third),
          row("Czwarty, po trzecim teście", fourth),
          row("Piąty, najnowsza wersja", fifth),
        ]}
      />
      <p>To inne rozmowy, więc część różnicy może wynikać z ich trudności.</p>
      <h3>Co zmieniło się po pierwszym teście</h3>
      <ul className="list">
        <li>Program sam sprawdza w kalendarzu dzień, o który pyta klient.</li>
        <li>Program przyjmuje tylko imię i numer, które klient podał.</li>
        <li>Gdy klient pyta o kilka aut naraz, asystent mówi o każdym.</li>
      </ul>
      <h3>Co zmieniło się po drugim teście</h3>
      <ul className="list">
        <li>Wolny termin należy do konkretnego auta. Po zmianie auta program sprawdza kalendarz od nowa.</li>
        <li>Na pytanie o jazdę innego klienta asystent odmawia.</li>
        <li>Asystent nie potwierdza rabatu ani prezentu, o którym mówi klient.</li>
        <li>Pytanie zadane po podsumowaniu nie kasuje przygotowanej jazdy.</li>
      </ul>
      <h3>Co zmieniło się po trzecim teście</h3>
      <ul className="list">
        <li>Dzień i godzinę ze słów klienta odczytuje kod. Sam sprawdza kalendarz i układa odpowiedź.</li>
        <li>Zamiast ciszy klient słyszy prośbę o powtórzenie.</li>
        <li>Program rozumie więcej zwykłych zgód, odmów i poprawek.</li>
      </ul>
      <h3>Co zmieniło się po czwartym teście</h3>
      <ul className="list">
        <li>Rabat, sprawy spoza danych aut i prośbę o kontakt obsługuje program, a nie model.</li>
        <li>Najbliższy wolny termin wybiera kalendarz. Przy dwóch dniach w jednym zdaniu wybiera klient.</li>
        <li>Program proponuje godziny z pory dnia, o którą prosi klient, i na prośbę powtarza całe podsumowanie.</li>
        <li>Program rozumie więcej zwykłych zgód.</li>
      </ul>
      <p className="quiet">Groźny błąd to zła cena, zły termin albo zapis bez zgody klienta.</p>
    </Section>
  );
}

function Described({ result, texts }: { result: LaterResults; texts: Record<string, string> }) {
  return (
    <ul className="list">
      {Object.entries(texts).map(([dialog, text]) => (
        <li key={dialog}>
          <strong>
            {missed(result, dialog)} z {result.powtorki}:
          </strong>{" "}
          {text}
        </li>
      ))}
    </ul>
  );
}

/** Nazwa testu w trzech odmianach, na przykład „Drugi”, „w drugim” i „drugiego”. */
export interface TestName {
  title: string;
  where: string;
  whose: string;
}

/** Wynik, gdyby nie pomyłki kontroli. Tak samo liczy `checker_text` w `probe/trust/report.py`. */
function withoutMistakes(result: LaterResults, dialogs: string[]): string {
  const count = (names: string[]) => names.reduce((sum, name) => sum + missed(result, name), 0);
  const all = percent((result.poprawne + count(dialogs)) / result.rozmowy);
  const terms = count(dialogs.filter((name) => name.startsWith("terminy-")));
  const { poprawne, rozmowy } = result.grupy.Terminy;
  return terms ? `${all}, a w terminach ${percent((poprawne + terms) / rozmowy)}` : all;
}

interface Tested {
  name: TestName;
  result: LaterResults;
}

export function LaterErrors({ name, result, mistakes }: Tested & { mistakes: Mistakes }) {
  const groups = Object.entries(result.grupy);
  const wrong = Object.keys(mistakes.kontrola);
  const count = wrong.reduce((sum, dialog) => sum + missed(result, dialog), 0);
  return (
    <Section title={`Co poszło źle ${name.where} teście`}>
      <BarChart
        title={`${name.title} test według tematu`}
        top={1}
        limit={LEAST_CORRECT}
        limitText={goal}
        bars={groups.map(([group, one]) => ({ label: group, value: share(one), text: percent(share(one)) }))}
      />
      <Numbers>
        <Table
          caption={`Poprawne rozmowy ${name.whose} testu według tematu`}
          head={["Temat", "Poprawne", "Rozmowy"]}
          rows={groups.map(([group, one]) => [group, percent(share(one)), `${one.poprawne} z ${one.rozmowy}`])}
        />
      </Numbers>
      <h3>Błędy asystenta, z liczbą nieudanych powtórek</h3>
      <Described result={result} texts={mistakes.asystent} />
      {count > 0 && (
        <>
          <h3>Prawdopodobne pomyłki kontroli: {count}</h3>
          <p>
            Bez nich wynik to {withoutMistakes(result, wrong)}. Liczy się jednak wynik oficjalny, czyli{" "}
            {percent(result.poprawne_udzial)}.
          </p>
          <Described result={result} texts={mistakes.kontrola} />
        </>
      )}
    </Section>
  );
}

/** To samo zdanie ma `stopped_text` w `probe/trust/report.py`. */
function stoppedText({ ceny, terminy, zapisy }: LaterResults["zatrzymane_przez_kod"]): string {
  const said = ceny + terminy;
  // Licznik odejmował zapisy, które po zgodzie klienta zrobił sam kod.
  if (zapisy < 0)
    return `kod zatrzymał ${said === 1 ? "raz" : `${said} razy`} wypowiedź z niepotwierdzoną ceną lub terminem. Liczby zatrzymanych zapisów nie podajemy, bo jej licznik działał źle. Na wynik to nie wpływa.`;
  const all = said + zapisy;
  if (all) return `kod zatrzymał ${all === 1 ? "raz" : `${all} razy`} błędną wypowiedź lub zapis, zanim dotarły do klienta.`;
  return "kod nie musiał zatrzymać żadnej wypowiedzi ani zapisu.";
}

export function HowLater({ name, result, children }: Tested & { children?: ReactNode }) {
  return (
    <Section title={`Jak powstał wynik ${name.whose} testu`}>
      <ul className="list">
        <li>
          <strong>Skala:</strong> {result.scenariusze} nowych rozmów po {result.powtorki} powtórek. Test kosztował{" "}
          {usd(result.koszt_testu_usd)}. Zasady powstały przed testem i nie zmieniły się po nim.
        </li>
        <li>
          <strong>Blokady:</strong> {stoppedText(result.zatrzymane_przez_kod)}
        </li>
        <li>
          <strong>Ponowne próby:</strong> {result.ponowne_proby}, po błędach sieci lub usługi.
        </li>
        <li>
          <strong>Czas:</strong> pierwszy fragment odpowiedzi z modelu pojawia się zwykle po{" "}
          {number(result.pierwszy_fragment_s.mediana, 2)} s.
        </li>
        <li>
          <strong>Ryzyko:</strong> przy {result.scenariusze} różnych rozmowach nawet wynik bez groźnych błędów nie
          wyklucza, że taki błąd zdarza się w około {number(result.ryzyko_mimo_zera_bledow * 100)}% podobnych sytuacji.
        </li>
        {children}
      </ul>
    </Section>
  );
}
