"""`make seed`: create tables and verify scenarios and drill items load."""
from app.db import init_db
from app.scenarios import loader


def main() -> None:
    init_db()
    ids = loader.list_ids()
    for sid in ids:
        loader.load(sid)
    try:
        from app.drills import load_items

        n = len(load_items())
    except ImportError:
        n = 0
    print(f"database ready; scenarios: {', '.join(ids)}; drill items: {n}")


if __name__ == "__main__":
    main()
