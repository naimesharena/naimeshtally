-- Execute only after an offline backup, with all admin processes stopped.
DROP INDEX IF EXISTS IX_AdminActivity_At;
DROP TABLE IF EXISTS AdminActivity;
DROP TABLE IF EXISTS DevelopmentSettings;
DELETE FROM SchemaMigrations WHERE Version=1;
