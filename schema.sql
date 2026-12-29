CREATE TABLE IF NOT EXISTS groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 50),
    name_key TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 100),
    -- Тип TEXT сохраняет начальные нули и знак плюса.
    phone TEXT NOT NULL CHECK(length(trim(phone)) BETWEEN 1 AND 32),
    email TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    -- Нельзя удалить группу, пока в ней остались контакты.
    group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS contacts_group ON contacts(group_id);
