-- Search (R18): the text of the pages, the letters' names and senders, in any of the three languages.
-- Trigrams find parts of words, names and reference numbers, and work for Arabic as for German. pg_trgm is a trusted
-- extension: the owner of the tables may install it, no superuser needed.

CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA helo;

CREATE INDEX pages_text_search ON pages USING gin (text gin_trgm_ops);
CREATE INDEX documents_title_search ON documents USING gin (title gin_trgm_ops);
CREATE INDEX facts_sender_search ON facts USING gin (value gin_trgm_ops) WHERE kind = 'sender';
