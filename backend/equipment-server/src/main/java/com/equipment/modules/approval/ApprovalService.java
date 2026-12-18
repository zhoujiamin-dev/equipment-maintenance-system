package com.equipment.modules.approval;

import com.equipment.config.AgentSecurity.Delegation;
import com.equipment.entity.WorkOrder;
import com.equipment.exception.BusinessException;
import com.equipment.service.WorkOrderService;
import jakarta.validation.constraints.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.*;
import javax.sql.DataSource;
import java.util.*;

@Service
public class ApprovalService {
    private final JdbcTemplate sql;
    private final WorkOrderService orders;

    public ApprovalService(DataSource source, WorkOrderService orders) {
        this.sql = new JdbcTemplate(source);
        this.orders = orders;
    }

    public record Receipt(UUID operation, String state, Long orderId) {}

    // The draft UUID is the durable operation ID. Never resolve by latest user request.
    public Receipt receipt(long actor, UUID session, long device, UUID id, String digest) {
        return sql.query("""
            SELECT order_id, CASE WHEN order_id IS NOT NULL THEN 'SUCCEEDED'
                WHEN cancelled_at IS NOT NULL THEN 'CANCELLED'
                WHEN expires <= NOW() THEN 'EXPIRED' ELSE 'PENDING_CONFIRMATION' END AS state
            FROM order_confirmation
            WHERE id=? AND actor=? AND session_id=? AND device=? AND BINARY digest=?
            """, (rs,n) -> new Receipt(id,rs.getString("state"),rs.getObject("order_id",Long.class)),
            id.toString(),actor,session.toString(),device,digest)
            .stream().findFirst().orElseThrow(() -> new BusinessException(404,"未找到匹配的操作"));
    }

    public record Draft(@Positive long device, @NotBlank @Size(max=100) String title,
                        @NotBlank @Size(max=500) String description, @NotBlank @Size(max=3000) String evidence) {
        String hash() {
            return WorkOrderService.digest(device + ":" + title.length() + ":" + title
                    + description.length() + ":" + description + evidence);
        }
    }

    public boolean cancel(long actor, UUID session, long device, UUID id, String digest) {
        return sql.update("""
            UPDATE order_confirmation SET cancelled_at=COALESCE(cancelled_at,NOW())
            WHERE id=? AND actor=? AND session_id=? AND device=? AND BINARY digest=? AND order_id IS NULL AND expires>NOW()
            """, id.toString(), actor, session.toString(), device, digest) == 1;
    }

    public Map<String,Object> draft(Delegation g, Draft d) {
        if (!Set.of("ADMIN","WORKER").contains(g.role())) throw new BusinessException(403,"无写权限");
        UUID id = UUID.randomUUID();
        sql.update("""
            INSERT INTO order_confirmation(id,actor,session_id,device,title,description,evidence,digest,expires)
            VALUES (?,?,?,?,?,?,?,?,DATE_ADD(NOW(), INTERVAL 10 MINUTE))
            """,id.toString(),g.actor(),g.session().toString(),d.device,d.title,d.description,d.evidence,d.hash());
        return Map.of("draft",id,"digest",d.hash(),"content",d);
    }

    @Transactional(isolation=Isolation.READ_COMMITTED)
    public Map<String,Long> confirm(Delegation g, UUID id) {
        if (g.expires() <= System.currentTimeMillis() || !Set.of("ADMIN","WORKER").contains(g.role()) || !id.equals(g.approved())) throw new BusinessException(403,"未授权草稿");
        Draft d = sql.queryForObject("""
                SELECT device,title,description,evidence FROM order_confirmation
                WHERE id=? AND actor=? AND session_id=? AND order_id IS NULL AND cancelled_at IS NULL AND expires>NOW() FOR UPDATE
                """, (rs,n) -> new Draft(rs.getLong(1),rs.getString(2),rs.getString(3),rs.getString(4)),
                id.toString(),g.actor(),g.session().toString());
        if (d == null || !d.hash().equals(g.digest()) || d.device != g.device())
            throw new BusinessException(409,"草稿已变更");
        WorkOrder order = new WorkOrder();
        order.setEquipmentId(d.device);
        order.setTitle(d.title);
        order.setDescription(d.description);
        Long created = orders.create(order,"agent",id.toString());
        if (sql.update("UPDATE order_confirmation SET order_id=?,confirmed_at=NOW() WHERE id=? AND digest=? AND order_id IS NULL AND cancelled_at IS NULL AND expires>NOW()",
                created,id.toString(),d.hash()) != 1) throw new BusinessException(409,"确认冲突");
        return Map.of("orderId",created);
    }
}
