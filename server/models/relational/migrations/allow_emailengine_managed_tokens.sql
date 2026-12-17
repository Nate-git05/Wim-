ALTER TABLE user_address
    ALTER COLUMN access_token DROP NOT NULL,
    ALTER COLUMN expires_at DROP NOT NULL;
