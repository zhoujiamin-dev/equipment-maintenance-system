-- Apply once to a V2.0 database before starting V2.5.
CREATE TABLE IF NOT EXISTS cache_invalidation (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  device BIGINT NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS repair_feedback (
  order_id BIGINT PRIMARY KEY,
  cause VARCHAR(240) NOT NULL,
  solution VARCHAR(500) NOT NULL,
  author BIGINT NOT NULL,
  submitted_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  reviewer BIGINT NULL,
  reviewed_at DATETIME NULL,
  state VARCHAR(12) NOT NULL DEFAULT 'PENDING',
  equipment_model VARCHAR(80) NULL,
  equipment_type VARCHAR(128) NULL,
  FOREIGN KEY (order_id) REFERENCES work_order(id),
  FOREIGN KEY (author) REFERENCES sys_user(id),
  FOREIGN KEY (reviewer) REFERENCES sys_user(id),
  CHECK (state IN ('PENDING','VERIFIED','REJECTED','REVOKED')),
  CHECK (reviewer IS NULL OR reviewer <> author)
);
