DO $migration$
BEGIN
    ALTER TABLE verifications ALTER COLUMN id SET DEFAULT gen_random_uuid();
    ALTER TABLE email_accepting_policy ALTER COLUMN id SET DEFAULT gen_random_uuid();

    IF EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = 'verifications'::regclass AND attname = 'code_hash' AND atttypmod = 10
    ) THEN
        ALTER TABLE verifications ALTER COLUMN code_hash TYPE varchar(64);
    END IF;
END
$migration$;
