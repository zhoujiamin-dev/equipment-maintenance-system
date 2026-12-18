SET NAMES utf8mb4;
ALTER TABLE order_confirmation
 ADD COLUMN cancelled_at DATETIME NULL,
 ADD COLUMN confirmed_at DATETIME NULL;
ALTER TABLE equipment ADD COLUMN model VARCHAR(80) NULL;
INSERT INTO sys_role(role_code,role_name)
SELECT 'VIEWER','只读用户' WHERE NOT EXISTS (SELECT 1 FROM sys_role WHERE role_code='VIEWER');
