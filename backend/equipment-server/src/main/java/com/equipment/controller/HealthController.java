package com.equipment.controller;

import java.util.Map;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.http.ResponseEntity;

@RestController
public class HealthController {
    private final JdbcTemplate db;

    public HealthController(javax.sql.DataSource dataSource) {
        this.db = new JdbcTemplate(dataSource);
    }

    @GetMapping("/health")
    public ResponseEntity<Map<String,String>> health() {
        try {
            // Require the business schema, while leaving Redis and AI optional.
            db.queryForList("SELECT version,request_key FROM work_order LIMIT 0");
            db.queryForList("SELECT confirmed_at,cancelled_at FROM order_confirmation LIMIT 0");
            db.queryForList("SELECT state FROM repair_feedback LIMIT 0");
            db.queryForList("SELECT device FROM cache_invalidation LIMIT 0");
            return ResponseEntity.ok(Map.of("status", "up"));
        } catch (org.springframework.dao.DataAccessException ex) {
            return ResponseEntity.status(503).body(Map.of("status", "down"));
        }
    }
}
