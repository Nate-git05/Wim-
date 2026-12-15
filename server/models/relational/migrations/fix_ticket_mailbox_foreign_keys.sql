DO $migration$
DECLARE
    column_name text;
    expected_table regclass;
    reversed_table regclass;
    legacy_constraint text;
    has_expected boolean;
    reversed_columns integer := 0;
BEGIN
    FOR column_name, expected_table, reversed_table IN
        SELECT 'agent_address_id', 'agent_address'::regclass, 'user_address'::regclass
        UNION ALL
        SELECT 'user_address_id', 'user_address'::regclass, 'agent_address'::regclass
    LOOP
        SELECT c.conname INTO legacy_constraint
        FROM pg_constraint AS c
        JOIN pg_attribute AS a ON a.attrelid = c.conrelid AND c.conkey = ARRAY[a.attnum]
        WHERE c.conrelid = 'tickets'::regclass AND c.contype = 'f'
            AND a.attname = column_name AND c.confrelid = reversed_table;

        IF legacy_constraint IS NOT NULL THEN
            EXECUTE format('ALTER TABLE tickets DROP CONSTRAINT %I', legacy_constraint);
            reversed_columns := reversed_columns + 1;
        END IF;
    END LOOP;

    -- Preserve mailbox references written while both old constraints were reversed.
    IF reversed_columns = 2 THEN
        UPDATE tickets
        SET (agent_address_id, user_address_id) = (user_address_id, agent_address_id)
        WHERE agent_address_id IS NOT NULL OR user_address_id IS NOT NULL;
    END IF;

    FOR column_name, expected_table IN
        SELECT 'agent_address_id', 'agent_address'::regclass
        UNION ALL
        SELECT 'user_address_id', 'user_address'::regclass
    LOOP
        SELECT EXISTS (
            SELECT 1 FROM pg_constraint AS c
            JOIN pg_attribute AS a ON a.attrelid = c.conrelid AND c.conkey = ARRAY[a.attnum]
            WHERE c.conrelid = 'tickets'::regclass AND c.contype = 'f'
                AND a.attname = column_name AND c.confrelid = expected_table
        ) INTO has_expected;

        IF NOT has_expected THEN
            EXECUTE format('ALTER TABLE tickets ADD FOREIGN KEY (%I) REFERENCES %s (id)',
                           column_name, expected_table);
        END IF;
    END LOOP;
END
$migration$;
