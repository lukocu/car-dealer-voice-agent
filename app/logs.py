import logging


def show_info(logger: logging.Logger) -> None:
    """Serwer domyślnie pomija zwykłe wpisy, więc nie byłoby widać pracy zadań w tle."""
    logger.setLevel(logging.INFO)
    if not logger.hasHandlers():
        logger.addHandler(logging.StreamHandler())
