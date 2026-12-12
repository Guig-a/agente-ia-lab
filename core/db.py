import psycopg

from core.config import Settings, get_settings


def check_connection(settings: Settings) -> int:
    with psycopg.connect(settings.database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            row = cursor.fetchone()

    if row is None or row[0] != 1:
        raise RuntimeError("Postgres nao respondeu a SELECT 1.")

    return int(row[0])


def main() -> None:
    value = check_connection(get_settings())
    print(f"Postgres ok: SELECT 1 -> {value}")


if __name__ == "__main__":
    main()
