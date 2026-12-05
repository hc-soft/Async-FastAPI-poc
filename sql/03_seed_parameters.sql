
-- 03_seed_parameters.sql
INSERT INTO parameters(key, value, updated_at) VALUES
  ('admin_key_1', 'demo-admin-key', NOW())
ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = EXCLUDED.updated_at;

INSERT INTO parameters(key, value, updated_at) VALUES
  ('admin_key_2', 'CHANGE_ME_ADMIN_KEY', NOW())
ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = EXCLUDED.updated_at;


INSERT INTO parameters(key, value, updated_at) VALUES
  ('environment', 'Test', NOW())
ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = EXCLUDED.updated_at;
