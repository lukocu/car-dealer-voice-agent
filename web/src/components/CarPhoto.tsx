import type { CarPhoto as Photo } from "../conversation/conversation.ts";
import type { usePhoto } from "./usePhoto.ts";

interface CarPhotoProps extends ReturnType<typeof usePhoto> {
  name: string;
  /** Lista jest niżej, więc jej zdjęcia wczytują się dopiero, gdy klient jest blisko. */
  lazy?: boolean;
}

export function CarPhoto({ name, lazy, photo, loaded, onLoad, onError }: CarPhotoProps) {
  if (!photo) return <MissingPhoto />;
  return (
    <>
      {!loaded && <div className="car-photo__missing car-photo__loading">Wczytuję auto</div>}
      <img
        loading={lazy ? "lazy" : undefined}
        src={photo.url}
        alt={`${name}, zdjęcie poglądowe`}
        hidden={!loaded}
        onLoad={() => onLoad(photo.url)}
        onError={() => onError(photo.url)}
      />
    </>
  );
}

const MissingPhoto = () => (
  <div className="car-photo__missing">
    <svg viewBox="0 0 48 24" aria-hidden="true">
      <path d="M8 18H4v-5l5-2 6-6h14l7 6 8 2v5h-4M16 18h16M15 5v6h21" />
      <circle cx="12" cy="18" r="4" />
      <circle cx="36" cy="18" r="4" />
    </svg>
    Brak zdjęcia
  </div>
);

// Osobna karta przeglądarki, żeby kliknięcie nie przerwało rozmowy.
const CreditLink = ({ href, text }: { href: string; text: string }) => (
  <a href={href} target="_blank" rel="noopener">
    {text}
  </a>
);

export const Credit = ({ photo }: { photo: Photo }) => (
  <p className="car-photo__credit" title={photo.changes}>
    Fot. <CreditLink href={photo.source_url} text={photo.author} />,{" "}
    <CreditLink href={photo.license_url} text={photo.license} />, zmienione
  </p>
);
