"""Rebuild the database from data/, with `uv run -m backend.seed`."""

from backend.db import seed

if __name__ == "__main__":
    seed()
    print("The database is reset, with every claim waiting.")
