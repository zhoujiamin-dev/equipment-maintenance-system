package com.equipment.service;

import com.equipment.config.AgentSecurity.Delegation;
import com.equipment.entity.WorkOrder;
import com.equipment.exception.BusinessException;
import jakarta.validation.constraints.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.*;
import javax.sql.DataSource;
import java.util.*;

@Service
public class BusinessTools {
    private final JdbcTemplate sql;
    private final WorkOrderService orders;
    private final EquipmentService devices;

    public BusinessTools(DataSource source, WorkOrderService orders, EquipmentService devices) {
        this.sql = new JdbcTemplate(source);
        this.orders = orders;
        this.devices = devices;
    }

    public record Part(@Positive long device, @NotBlank @Size(max=80) String name, @Min(0) int stock) {}
    public record Draft(@Positive long device, @NotBlank @Size(max=100) String title,
                        @NotBlank @Size(max=500) String description, @NotBlank @Size(max=3000) String evidence) {
        String hash() {
            return WorkOrderService.digest(device + ":" + title.length() + ":" + title
                    + description.length() + ":" + description + evidence);
        }
    }

    public List<Map<String,Object>> parts(long device) {
        return sql.queryForList("SELECT id,name,stock FROM spare_part WHERE equipment_id=? ORDER BY id", device);
    }

    public void save(Part part) {
        sql.update("INSERT INTO spare_part(equipment_id,name,stock) VALUES (?,?,?) ON DUPLICATE KEY UPDATE stock=?",
                part.device,part.name,part.stock,part.stock);
    }

    public boolean cancel(long actor, UUID session, long device, UUID id, String digest) {
        return sql.update("""
            UPDATE order_confirmation SET cancelled_at=COALESCE(cancelled_at,NOW())
            WHERE id=? AND actor=? AND session_id=? AND device=? AND digest=? AND order_id IS NULL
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
    public Object invoke(Delegation g, String name, Object value) {
        if (g == null || g.expires() <= System.currentTimeMillis()) throw new BusinessException(403,"授权过期");
        if (name.equals("create_repair_order")) {
            if (!"ADMIN".equals(g.role()) && !"WORKER".equals(g.role())) throw new BusinessException(403,"禁止写入");
            return confirm(g, UUID.fromString(value.toString()));
        }
        long id = Long.parseLong(value.toString());
        if (id <= 0) throw new IllegalArgumentException();
        return switch (name) {
            case "get_device_info" -> devices.getById(id);
            case "get_repair_order" -> {
                WorkOrder order = orders.getById(id);
                if (!Objects.equals(order.getEquipmentId(),g.device())) throw new BusinessException(403,"设备不符");
                yield order;
            }
            case "query_spare_parts" -> parts(id);
            case "search_maintenance_history" -> sql.queryForList("""
                    SELECT id,title,result,update_time FROM work_order
                    WHERE equipment_id=? AND status='已完成' ORDER BY update_time DESC,id DESC LIMIT 5
                    """,id);
            default -> throw new IllegalArgumentException();
        };
    }

    private Map<String,Long> confirm(Delegation g, UUID id) {
        if (!id.equals(g.approved())) throw new BusinessException(403,"未授权草稿");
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
