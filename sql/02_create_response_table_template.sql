
-- 02_create_response_table_template.sql
-- Replace __TENANT_ID__ with the actual tenant id (validated) before executing.

CREATE TABLE IF NOT EXISTS responses___CLIENT_ID__ (
  id VARCHAR(100) PRIMARY KEY,
  responses_json JSONB NOT NULL,
  processed_questions_json JSONB,
  created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
  updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_responses___CLIENT_ID___updated_at ON responses___CLIENT_ID__(updated_at);
