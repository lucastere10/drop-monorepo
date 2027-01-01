"""Find what is worth telling in several linked tables, without AI and without a database."""

__all__ = ["Analysis", "analyze"]


def __getattr__(name: str):
    # pandas is slow to load, and most of the API only needs `words`.
    if name in __all__:
        from core.services.findings import engine

        return getattr(engine, name)
    raise AttributeError(name)
