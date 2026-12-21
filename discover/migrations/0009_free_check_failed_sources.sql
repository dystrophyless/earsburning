-- Record source labels that failed during a free check attempt.
ALTER TABLE free_checks ADD COLUMN IF NOT EXISTS failed_sources TEXT;
