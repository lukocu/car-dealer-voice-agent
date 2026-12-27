interface CarButtonProps {
  className: string;
  text: string;
  /** Dla czytnika ekranu, z nazwą auta. */
  label: string;
  waiting: boolean;
  onPress: () => void;
}

export const CarButton = ({ className, text, label, waiting, onPress }: CarButtonProps) => (
  <button
    type="button"
    className={className}
    aria-label={label}
    // Zwykłe wyłączenie zabrałoby zaznaczenie z klawiatury.
    aria-disabled={waiting || undefined}
    onClick={() => waiting || onPress()}
  >
    {text}
  </button>
);
