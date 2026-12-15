DO $migration$
BEGIN
    ALTER TABLE objectives
        ADD COLUMN IF NOT EXISTS status varchar NOT NULL DEFAULT 'ACTIVE',
        ADD COLUMN IF NOT EXISTS canceled_at timestamptz,
        ADD COLUMN IF NOT EXISTS handed_back_at timestamptz,
        ADD COLUMN IF NOT EXISTS contacts_emails_to varchar[],
        ADD COLUMN IF NOT EXISTS completion_summary varchar;

    ALTER TABLE tickets
        ADD COLUMN IF NOT EXISTS status varchar NOT NULL DEFAULT 'ACTIVE',
        ADD COLUMN IF NOT EXISTS completion_summary varchar;

    ALTER TABLE conversation_thread
        ADD COLUMN IF NOT EXISTS user_address_id uuid REFERENCES user_address (id),
        ADD COLUMN IF NOT EXISTS ticket_id uuid REFERENCES tickets (id),
        ADD COLUMN IF NOT EXISTS objective_id uuid REFERENCES objectives (id);

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'conversation_thread'::regclass AND conname = 'conversation_thread_one_delegation'
    ) THEN
        ALTER TABLE conversation_thread ADD CONSTRAINT conversation_thread_one_delegation
            CHECK (ticket_id IS NULL OR objective_id IS NULL);
    END IF;
END
$migration$;
