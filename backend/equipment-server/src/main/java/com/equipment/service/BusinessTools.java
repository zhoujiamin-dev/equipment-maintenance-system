package com.equipment.service;

import com.equipment.config.AgentSecurity.Delegation;
import com.equipment.entity.WorkOrder;
import com.equipment.modules.approval.ApprovalService;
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

    private final ApprovalService approvals;

    public BusinessTools(ApprovalService approvals, DataSource source, WorkOrderService orders, EquipmentService devices) {
        this.sql = new JdbcTemplate(source);
        this.approvals = approvals;
        this.orders = orders;
        this.devices = devices;
    }

    public record Part(@Positive long device, @NotBlank @Size(max=80) String name, @Min(0) int stock) {}
    public List<Map<String,Object>> parts(long device) {
        return sql.queryForList("SELECT id,name,stock FROM spare_part WHERE equipment_id=? ORDER BY id", device);
    }

    public void save(Part part) {
        sql.update("INSERT INTO spare_part(equipment_id,name,stock) VALUES (?,?,?) ON DUPLICATE KEY UPDATE stock=?",
                part.device,part.name,part.stock,part.stock);
    }

    @Transactional(isolation=Isolation.READ_COMMITTED)
    public Object invoke(Delegation g, String name, Object value) {
        if (g == null || g.expires() <= System.currentTimeMillis()) throw new BusinessException(403,"授权过期");
        if (name.equals("create_repair_order")) {
            if (!"ADMIN".equals(g.role()) && !"WORKER".equals(g.role())) throw new BusinessException(403,"禁止写入");
            return approvals.confirm(g, UUID.fromString(value.toString()));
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

}
