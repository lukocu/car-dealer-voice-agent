interface Props {
  caption: string;
  head: readonly string[];
  rows: readonly (readonly (string | number)[])[];
}

/** Pierwsza kolumna nazywa wiersz. Na telefonie szeroka tabela przewija się sama, a nie strona. */
export function Table({ caption, head, rows }: Props) {
  return (
    <div className="table" role="region" aria-label={caption} tabIndex={0}>
      <table>
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            {head.map((name) => (
              <th key={name} scope="col">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([name, ...values]) => (
            <tr key={name}>
              <th scope="row">{name}</th>
              {values.map((value, column) => (
                <td key={head[column + 1]}>{value}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
