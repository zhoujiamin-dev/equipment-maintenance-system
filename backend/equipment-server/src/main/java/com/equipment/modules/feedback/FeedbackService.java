package com.equipment.modules.feedback;

import com.equipment.exception.BusinessException;
import jakarta.validation.constraints.*;
import java.util.*;
import javax.sql.DataSource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class FeedbackService {
    public record Submission(@NotBlank @Size(max=240) String cause,
                             @NotBlank @Size(max=500) String solution) {}
    public enum Decision { VERIFIED, REJECTED, REVOKED }
    public record Review(@NotNull Decision decision) {}
    private final JdbcTemplate db;

    public FeedbackService(DataSource source) { db = new JdbcTemplate(source); }

    public Map<String,Object> get(long order) {
        return db.queryForList("""
            SELECT f.order_id AS orderId,f.cause,f.solution,f.state,f.submitted_at AS submittedAt,
                   f.reviewed_at AS reviewedAt, f.equipment_model AS model
            FROM repair_feedback f WHERE f.order_id=?
            """,order).stream().findFirst().orElse(Map.of());
    }

    @Transactional
    public void submit(long order,long actor,Submission value) {
        try {
            int changed = db.update("""
                INSERT INTO repair_feedback(order_id,cause,solution,author,equipment_model,equipment_type)
                SELECT w.id,?,?,?,e.model,e.equipment_type FROM work_order w
                JOIN equipment e ON w.equipment_id=e.id
                WHERE w.id=? AND w.status='已完成' AND LENGTH(TRIM(w.result))>0
                """,value.cause().strip(),value.solution().strip(),actor,order);
            if (changed!=1) throw new BusinessException(409,"仅可提交已完成且有结果的维修工单");
        } catch (org.springframework.dao.DuplicateKeyException ex) {
            throw new BusinessException(409,"该工单已经提交反馈");
        }
    }

    @Transactional
    public void review(long order,long actor,Review review) {
        var target=review.decision();
        String expected=target==Decision.REVOKED ? "VERIFIED" : "PENDING";
        int changed=db.update("""
            UPDATE repair_feedback f JOIN work_order w ON w.id=f.order_id
            JOIN equipment e ON w.equipment_id=e.id
            SET f.state=?,f.reviewer=?,f.reviewed_at=NOW()
            WHERE f.order_id=? AND f.state=? AND f.author<>? AND w.status='已完成'
              AND (? <> 'VERIFIED' OR (CAST(e.model AS BINARY) <=> CAST(f.equipment_model AS BINARY) AND CAST(e.equipment_type AS BINARY) <=> CAST(f.equipment_type AS BINARY)))
            """,target.name(),actor,order,expected,actor,target.name());
        if (changed!=1) throw new BusinessException(409,"不可自审、重复审核或核验已变更的设备");
    }

    public List<Map<String,Object>> history(long device) {
        return db.queryForList("""
            SELECT w.id,w.title,w.result,w.update_time,f.cause AS verifiedCause,
                   f.solution AS verifiedSolution
            FROM work_order w JOIN equipment e ON e.id=w.equipment_id
            LEFT JOIN repair_feedback f ON f.order_id=w.id AND f.state='VERIFIED'
                AND CAST(f.equipment_model AS BINARY) <=> CAST(e.model AS BINARY) AND CAST(f.equipment_type AS BINARY) <=> CAST(e.equipment_type AS BINARY)
            WHERE w.equipment_id=? AND w.status='已完成'
            ORDER BY w.update_time DESC,w.id DESC LIMIT 5
            """,device);
    }
}
