-- Reference PostgreSQL DDL matching backend/app/db/models.py.
-- Note: SQLAlchemy Base.metadata.create_all() and additive migrations initialize these tables automatically on startup.

CREATE TABLE IF NOT EXISTS users (
  user_id VARCHAR(64) PRIMARY KEY,
  email VARCHAR(255) UNIQUE NOT NULL,
  name VARCHAR(255) NOT NULL,
  password_hash VARCHAR(512),
  is_demo BOOLEAN NOT NULL DEFAULT FALSE,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS auth_sessions (
  session_id VARCHAR(64) PRIMARY KEY,
  user_id VARCHAR(64) NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  token_hash VARCHAR(128) UNIQUE NOT NULL,
  session_kind VARCHAR(16) NOT NULL DEFAULT 'user',
  expires_at TIMESTAMPTZ NOT NULL,
  revoked_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  last_seen_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_auth_sessions_user_id ON auth_sessions(user_id);
CREATE INDEX IF NOT EXISTS ix_auth_sessions_expires_at ON auth_sessions(expires_at);

CREATE TABLE IF NOT EXISTS projects (
  project_id VARCHAR(64) PRIMARY KEY,
  user_id VARCHAR(64) NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  name VARCHAR(200) NOT NULL,
  description TEXT DEFAULT '',
  input_type VARCHAR(32) NOT NULL,
  status VARCHAR(32) DEFAULT 'created',
  environment_tag VARCHAR(32) DEFAULT 'DEMO',
  retention_until TIMESTAMPTZ NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_projects_user_id ON projects(user_id);

CREATE TABLE IF NOT EXISTS pending_blob_uploads (
  upload_id VARCHAR(64) PRIMARY KEY,
  user_id VARCHAR(64) NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
  project_id VARCHAR(64) NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
  pathname VARCHAR(512) NOT NULL,
  blob_url VARCHAR(1024),
  expected_size_bytes INTEGER NOT NULL,
  content_type VARCHAR(128) NOT NULL DEFAULT 'application/zip',
  status VARCHAR(32) NOT NULL DEFAULT 'pending',
  expires_at TIMESTAMPTZ NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW(),
  consumed_at TIMESTAMPTZ,
  cleaned_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS ix_pending_blob_uploads_user_id ON pending_blob_uploads(user_id);
CREATE INDEX IF NOT EXISTS ix_pending_blob_uploads_project_id ON pending_blob_uploads(project_id);

CREATE TABLE IF NOT EXISTS rate_limit_counters (
  bucket_key VARCHAR(200) PRIMARY KEY,
  window_id BIGINT NOT NULL,
  request_count INTEGER NOT NULL DEFAULT 1,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_rate_limit_counters_window_id ON rate_limit_counters(window_id);

CREATE TABLE IF NOT EXISTS sources (
  source_id VARCHAR(64) PRIMARY KEY,
  project_id VARCHAR(64) NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
  kind VARCHAR(32) NOT NULL,
  repo_ref VARCHAR(512),
  archive_hash VARCHAR(128),
  byte_size INTEGER DEFAULT 0,
  file_count INTEGER DEFAULT 0,
  status VARCHAR(32) DEFAULT 'completed',
  inventory_json JSONB DEFAULT '{}'::jsonb,
  safety_report_json JSONB DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analysis_runs (
  run_id VARCHAR(64) PRIMARY KEY,
  project_id VARCHAR(64) NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
  source_id VARCHAR(64) REFERENCES sources(source_id) ON DELETE CASCADE,
  analyzer_version VARCHAR(64) NOT NULL,
  status VARCHAR(32) DEFAULT 'completed',
  summary_json JSONB DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS components (
  component_id VARCHAR(64) PRIMARY KEY,
  run_id VARCHAR(64) NOT NULL REFERENCES analysis_runs(run_id) ON DELETE CASCADE,
  type VARCHAR(64) NOT NULL,
  name VARCHAR(200) NOT NULL
);

CREATE TABLE IF NOT EXISTS findings (
  finding_id VARCHAR(64) PRIMARY KEY,
  component_id VARCHAR(64) NOT NULL REFERENCES components(component_id) ON DELETE CASCADE,
  run_id VARCHAR(64) NOT NULL REFERENCES analysis_runs(run_id) ON DELETE CASCADE,
  capability VARCHAR(64) NOT NULL,
  label VARCHAR(200) NOT NULL,
  evidence_path VARCHAR(512) NOT NULL,
  evidence_excerpt_sanitized TEXT NOT NULL,
  confidence DOUBLE PRECISION NOT NULL,
  rule_id VARCHAR(64) NOT NULL,
  analyzer_version VARCHAR(64) NOT NULL,
  user_status VARCHAR(32) DEFAULT 'needs_confirmation',
  warning TEXT DEFAULT '',
  edited_notes TEXT
);

CREATE TABLE IF NOT EXISTS requirement_profiles (
  profile_id VARCHAR(64) PRIMARY KEY,
  project_id VARCHAR(64) NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
  version INTEGER NOT NULL,
  is_confirmed BOOLEAN DEFAULT FALSE,
  confirmed_at TIMESTAMPTZ,
  workload_json JSONB DEFAULT '{}'::jsonb,
  regions_json JSONB DEFAULT '{}'::jsonb,
  constraints_json JSONB DEFAULT '{}'::jsonb,
  weights_json JSONB DEFAULT '{}'::jsonb,
  sources_map_json JSONB DEFAULT '{}'::jsonb,
  notes TEXT DEFAULT '',
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS providers (
  provider_id VARCHAR(64) PRIMARY KEY,
  code VARCHAR(16) UNIQUE NOT NULL,
  name VARCHAR(120) NOT NULL,
  geography VARCHAR(120) NOT NULL
);

CREATE TABLE IF NOT EXISTS regions (
  region_id VARCHAR(64) PRIMARY KEY,
  provider_id VARCHAR(64) NOT NULL REFERENCES providers(provider_id) ON DELETE CASCADE,
  code VARCHAR(64) NOT NULL,
  display_name VARCHAR(160) NOT NULL,
  geography VARCHAR(32) NOT NULL,
  is_india_region BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS services (
  service_id VARCHAR(64) PRIMARY KEY,
  provider_id VARCHAR(64) NOT NULL REFERENCES providers(provider_id) ON DELETE CASCADE,
  role VARCHAR(64) NOT NULL,
  name VARCHAR(160) NOT NULL,
  attributes_json JSONB DEFAULT '{}'::jsonb,
  limitations_json JSONB DEFAULT '[]'::jsonb,
  catalogue_version VARCHAR(64) NOT NULL,
  supported_for_terraform BOOLEAN DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS capabilities (
  capability_id VARCHAR(64) PRIMARY KEY,
  service_id VARCHAR(64) NOT NULL REFERENCES services(service_id) ON DELETE CASCADE,
  role VARCHAR(64) NOT NULL,
  attributes_json JSONB DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS price_records (
  price_id VARCHAR(64) PRIMARY KEY,
  service_id VARCHAR(64) NOT NULL REFERENCES services(service_id) ON DELETE CASCADE,
  region_id VARCHAR(64) NOT NULL REFERENCES regions(region_id) ON DELETE CASCADE,
  sku_meter VARCHAR(120) NOT NULL,
  unit VARCHAR(64) NOT NULL,
  quantity_formula VARCHAR(120) NOT NULL,
  unit_price DOUBLE PRECISION,
  currency VARCHAR(8) DEFAULT 'INR',
  tier VARCHAR(64) DEFAULT 'demo-standard',
  model VARCHAR(64) DEFAULT 'synthetic-fixture',
  effective_date VARCHAR(32) DEFAULT '2026-01-15',
  source_url VARCHAR(512),
  retrieved_at VARCHAR(64) DEFAULT '2026-01-15T00:00:00Z',
  adapter_version VARCHAR(64) DEFAULT 'fixture-pricing-v1',
  fixture_flag BOOLEAN DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS architectures (
  architecture_id VARCHAR(64) PRIMARY KEY,
  project_id VARCHAR(64) NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
  profile_id VARCHAR(64) NOT NULL,
  profile_version INTEGER NOT NULL,
  name VARCHAR(160) NOT NULL,
  providers_json JSONB DEFAULT '[]'::jsonb,
  hybrid BOOLEAN DEFAULT FALSE,
  feasible BOOLEAN DEFAULT TRUE,
  total_score DOUBLE PRECISION,
  rank_position INTEGER,
  estimate_status VARCHAR(32) DEFAULT 'complete',
  monthly_cost_inr DOUBLE PRECISION,
  monthly_cost_min_inr DOUBLE PRECISION,
  monthly_cost_max_inr DOUBLE PRECISION,
  cost_breakdown_json JSONB DEFAULT '[]'::jsonb,
  warnings_json JSONB DEFAULT '[]'::jsonb,
  assumptions_json JSONB DEFAULT '[]'::jsonb,
  sensitivity_notes_json JSONB DEFAULT '[]'::jsonb,
  pattern_id VARCHAR(64),
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS nodes (
  node_id VARCHAR(64) PRIMARY KEY,
  architecture_id VARCHAR(64) NOT NULL REFERENCES architectures(architecture_id) ON DELETE CASCADE,
  stable_id VARCHAR(64) NOT NULL,
  role VARCHAR(64) NOT NULL,
  provider VARCHAR(16) NOT NULL,
  service_id VARCHAR(64) NOT NULL,
  service_name VARCHAR(160) NOT NULL,
  region VARCHAR(64) NOT NULL,
  label VARCHAR(160) NOT NULL,
  position_x DOUBLE PRECISION DEFAULT 0,
  position_y DOUBLE PRECISION DEFAULT 0,
  position_z DOUBLE PRECISION DEFAULT 0,
  attributes_json JSONB DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS edges (
  edge_id VARCHAR(64) PRIMARY KEY,
  architecture_id VARCHAR(64) NOT NULL REFERENCES architectures(architecture_id) ON DELETE CASCADE,
  stable_id VARCHAR(64) NOT NULL,
  source_node_id VARCHAR(64) NOT NULL,
  target_node_id VARCHAR(64) NOT NULL,
  label VARCHAR(120) NOT NULL,
  relationship_type VARCHAR(64) NOT NULL,
  protocol VARCHAR(64) NOT NULL,
  data_class VARCHAR(64) NOT NULL,
  crosses_boundary BOOLEAN DEFAULT FALSE,
  egress_note TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS score_dimensions (
  score_id VARCHAR(64) PRIMARY KEY,
  architecture_id VARCHAR(64) NOT NULL REFERENCES architectures(architecture_id) ON DELETE CASCADE,
  dimension VARCHAR(64) NOT NULL,
  weight DOUBLE PRECISION NOT NULL,
  raw_value VARCHAR(120) NOT NULL,
  unit VARCHAR(64) NOT NULL,
  normalized_score DOUBLE PRECISION NOT NULL,
  weighted_contribution DOUBLE PRECISION NOT NULL,
  reason_text TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS explanations (
  explanation_id VARCHAR(64) PRIMARY KEY,
  architecture_id VARCHAR(64) NOT NULL REFERENCES architectures(architecture_id) ON DELETE CASCADE,
  kind VARCHAR(32) NOT NULL,
  reason_code VARCHAR(64) NOT NULL,
  explanation TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS artifacts (
  artifact_id VARCHAR(64) PRIMARY KEY,
  architecture_id VARCHAR(64) NOT NULL REFERENCES architectures(architecture_id) ON DELETE CASCADE,
  project_id VARCHAR(64) NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
  kind VARCHAR(32) DEFAULT 'terraform',
  pattern_id VARCHAR(64) NOT NULL,
  supported BOOLEAN DEFAULT TRUE,
  files_json JSONB DEFAULT '{}'::jsonb,
  checksum VARCHAR(128) NOT NULL,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS validation_reports (
  report_id VARCHAR(64) PRIMARY KEY,
  artifact_id VARCHAR(64) NOT NULL REFERENCES artifacts(artifact_id) ON DELETE CASCADE,
  checks_json JSONB DEFAULT '[]'::jsonb,
  result VARCHAR(32) NOT NULL,
  cli_executed BOOLEAN DEFAULT FALSE,
  tool_version VARCHAR(120) NOT NULL,
  notes_json JSONB DEFAULT '[]'::jsonb,
  created_at TIMESTAMPTZ DEFAULT NOW()
);
