-- Isolated development-admin.db only; do not apply to company data or licensing DB.
CREATE TABLE DevelopmentSettings(Key TEXT PRIMARY KEY CHECK(length(Key)<=80), Value TEXT NOT NULL CHECK(length(Value)<=2048));
CREATE TABLE AdminActivity(Id INTEGER PRIMARY KEY AUTOINCREMENT, AtUtc TEXT NOT NULL, ActorSid TEXT NOT NULL, Action TEXT NOT NULL, Outcome TEXT NOT NULL);
CREATE INDEX IX_AdminActivity_At ON AdminActivity(AtUtc DESC);
INSERT INTO SchemaMigrations(Version) VALUES(1);
