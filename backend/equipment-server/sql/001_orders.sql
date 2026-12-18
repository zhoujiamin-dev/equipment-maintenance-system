-- MySQL 8. Apply once after V1, never reload the dump on an existing database.
ALTER TABLE work_order
 ADD COLUMN request_key CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL,
 ADD COLUMN request_hash CHAR(64) NULL,
 ADD COLUMN version INT NOT NULL DEFAULT 0,
 ADD UNIQUE KEY uk_order_request(request_key),
 ADD KEY ix_history(equipment_id,status,update_time DESC);
