CREATE TABLE spare_part (
 id BIGINT PRIMARY KEY AUTO_INCREMENT,
 equipment_id BIGINT NOT NULL,
 name VARCHAR(80) NOT NULL,
 stock INT NOT NULL CHECK(stock >= 0),
 UNIQUE KEY uk_part(equipment_id,name),
 FOREIGN KEY(equipment_id) REFERENCES equipment(id)
);
CREATE TABLE order_confirmation (
 id CHAR(36) PRIMARY KEY,
 actor BIGINT NOT NULL,
 session_id CHAR(36) NOT NULL,
 device BIGINT NOT NULL,
 title VARCHAR(100) NOT NULL,
 description VARCHAR(500) NOT NULL,
 evidence TEXT NOT NULL,
 digest CHAR(64) NOT NULL,
 expires DATETIME NOT NULL,
 order_id BIGINT UNIQUE,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 KEY ix_actor(actor,session_id)
);
