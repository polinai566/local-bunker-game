from sqlalchemy import inspect


def run_sqlite_snapshot_migrations(engine):
    """
    Добавляет недостающие столбцы в существующие SQLite-таблицы.

    Для новых баз столбцы создаются через metadata.create_all().
    """
    if engine.dialect.name != "sqlite":
        return

    required_columns = {
        "players": {
            "character_card_snapshot": "JSON",
        },
        "action_card_replacement_cards": {
            "character_card_snapshot": "JSON",
        },
        "world_card_proposals": {
            "is_hidden": "BOOLEAN NOT NULL DEFAULT 0",
        },
    }

    with engine.begin() as connection:
        inspector = inspect(connection)
        existing_tables = set(inspector.get_table_names())

        for table_name, columns in required_columns.items():
            if table_name not in existing_tables:
                continue

            existing_columns = {
                column["name"]
                for column in inspect(connection).get_columns(table_name)
            }

            for column_name, column_type in columns.items():
                if column_name in existing_columns:
                    continue

                connection.exec_driver_sql(
                    f'ALTER TABLE "{table_name}" '
                    f'ADD COLUMN "{column_name}" {column_type}'
                )
