package com.equipment.service;

import com.equipment.entity.WorkOrder;
import com.equipment.mapper.WorkOrderMapper;
import org.springframework.stereotype.Service;
import com.equipment.mapper.EquipmentMapper;
import com.equipment.entity.Equipment;
import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.data.redis.core.StringRedisTemplate;
import com.equipment.exception.BusinessException;

import java.util.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import com.baomidou.mybatisplus.core.conditions.update.UpdateWrapper;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import java.time.Duration;

@Service
public class WorkOrderService {

    private final WorkOrderMapper workOrderMapper;
    private final EquipmentMapper equipmentMapper;
    private final StringRedisTemplate stringRedisTemplate;
    private final DeviceCache cache;

    public WorkOrderService(WorkOrderMapper workOrderMapper,
                            EquipmentMapper equipmentMapper,
                            StringRedisTemplate stringRedisTemplate, DeviceCache cache) {
        this.cache = cache;
        this.workOrderMapper = workOrderMapper;
        this.equipmentMapper = equipmentMapper;
        this.stringRedisTemplate = stringRedisTemplate;
    }

    public List<WorkOrder> list() {
        return workOrderMapper.selectList(null);
    }

    public WorkOrder getById(Long id) {
        WorkOrder workOrder = workOrderMapper.selectById(id);

        if (workOrder == null) {
            throw new BusinessException(2001, "工单不存在");
        }

        return workOrder;
    }

    public static String digest(String text) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8)));
        } catch (java.security.NoSuchAlgorithmException impossible) { throw new IllegalStateException(impossible); }
    }

    private void lock(Long device) {
        if (device == null || equipmentMapper.lock(device) == null)
            throw new BusinessException(2004, "设备不存在");
    }

    @Transactional(isolation = Isolation.READ_COMMITTED)
    public Long create(WorkOrder order, String scope, String key) {
        String payload = digest(Arrays.asList(order.getEquipmentId(), order.getTitle(), order.getDescription(),
                order.getAssignee()).stream().map(s -> s == null ? "-" : s.toString().length() + ":" + s)
                .collect(java.util.stream.Collectors.joining()));
        // Legacy callers without an operation ID use a short time bucket.
        String request = digest(scope + ":" + (key == null ? "legacy:" + payload + ":" + System.currentTimeMillis() / 30000 : "key:" + key));
        String marker = "order:v2:" + request;
        Long hint = committedId(marker);
        if (hint != null) {
            WorkOrder recent = workOrderMapper.selectById(hint);
            if (recent != null && request.equals(recent.getRequestKey())) return replay(recent, payload);
        }

        // Do not query by request key before the lock. MyBatis can retain an empty
        // result for this transaction even after another creator has committed.
        lock(order.getEquipmentId());
        WorkOrder saved = previous(request);
        if (saved != null) {
            Long id = replay(saved, payload);
            rememberAfterCommit(marker, id);
            return id;
        }
        order.setId(null);
        order.setStatus("待处理");
        order.setVersion(0);
        order.setResult(null);
        order.setCreateTime(null);
        order.setUpdateTime(null);
        order.setRequestHash(payload);
        order.setRequestKey(request);
        try {
            workOrderMapper.insert(order);
        } catch (org.springframework.dao.DuplicateKeyException ex) {
            throw new BusinessException(409, "请求标识冲突");
        }
        sync(order.getEquipmentId());
        rememberAfterCommit(marker, order.getId());
        return order.getId();
    }

    private Long committedId(String marker) {
        try {
            String id = stringRedisTemplate.opsForValue().get(marker);
            return id == null ? null : Long.valueOf(id);
        } catch (RuntimeException ex) {
            DeviceCache.degraded(ex);
            return null;
        }
    }

    private void rememberAfterCommit(String marker, Long id) {
        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
            @Override public void afterCommit() {
                try {
                    stringRedisTemplate.opsForValue().set(marker, id.toString(), Duration.ofSeconds(30));
                } catch (RuntimeException ex) {
                    DeviceCache.degraded(ex);
                }
            }
        });
    }

    private WorkOrder previous(String request) {
        return workOrderMapper.selectOne(new QueryWrapper<WorkOrder>().eq("request_key", request));
    }

    private Long replay(WorkOrder saved, String payload) {
        if (!payload.equals(saved.getRequestHash())) throw new BusinessException(409, "相同请求标识的内容已变更");
        return saved.getId();
    }

    private void sync(Long device) {
        List<WorkOrder> open = workOrderMapper.selectList(new QueryWrapper<WorkOrder>().select("status")
                .eq("equipment_id", device).in("status", "处理中", "待处理"));
        String state = open.stream().anyMatch(w -> "处理中".equals(w.getStatus())) ? "维修中"
                : open.isEmpty() ? "正常" : "故障";
        equipmentMapper.update(null, new UpdateWrapper<Equipment>().eq("id", device).set("status", state));
        cache.changed(device);
    }

    private UpdateWrapper<WorkOrder> checkVersion(WorkOrder current, Integer version) {
        return new UpdateWrapper<WorkOrder>().eq("id", current.getId())
                .eq("version", version == null ? current.getVersion() : version)
                .eq("status", current.getStatus());
    }

    private void save(UpdateWrapper<WorkOrder> update) {
        if (workOrderMapper.update(null, update.setSql("version=version+1")) != 1)
            throw new BusinessException(409, "工单已变更，请刷新");
    }

    @Transactional
    public boolean update(WorkOrder input) {
        WorkOrder current = getById(input.getId());
        if (input.getVersion() == null || !"待处理".equals(current.getStatus()) ||
                (input.getStatus() != null && !current.getStatus().equals(input.getStatus())) ||
                (input.getEquipmentId() != null && !current.getEquipmentId().equals(input.getEquipmentId())))
            throw new BusinessException(409, "只允许按版本修改待处理工单内容");
        save(checkVersion(current, input.getVersion()).set("title", input.getTitle())
                .set("description", input.getDescription()).set("assignee", input.getAssignee()));
        return true;
    }

    @Transactional(isolation = Isolation.READ_COMMITTED)
    public boolean delete(Long id) {
        WorkOrder current = getById(id);
        lock(current.getEquipmentId());
        if (current.getRequestKey() != null && workOrderMapper.linked(id) > 0)
            throw new BusinessException(409,"已有诊断凭据的工单不可删除");
        if (workOrderMapper.delete(checkVersion(current, null)) != 1) throw new BusinessException(409, "工单已变更");
        sync(current.getEquipmentId());
        return true;
    }

    @Transactional(isolation = Isolation.READ_COMMITTED)
    public void transition(Long id, String status, String result, Integer version) {
        WorkOrder current = getById(id);
        lock(current.getEquipmentId());
        OrderState.check(current.getStatus(), status, result);
        save(checkVersion(current, version).set("status", status).set("result", result));
        sync(current.getEquipmentId());
    }

    public Page<WorkOrder> page(Long current, Long size, Long equipmentId, String status, String title) {
        Page<WorkOrder> page = new Page<>(current, size);

        QueryWrapper<WorkOrder> queryWrapper = new QueryWrapper<>();

        if (equipmentId != null) {
            queryWrapper.eq("equipment_id", equipmentId);
        }

        if (status != null && !status.trim().isEmpty()) {
            queryWrapper.eq("status", status);
        }

        if (title != null && !title.trim().isEmpty()) {
            queryWrapper.like("title", title);
        }


        return workOrderMapper.selectPage(page, queryWrapper);
    }

    public List<WorkOrder> getHistoryByEquipmentId(Long equipmentId) {

        QueryWrapper<WorkOrder> queryWrapper = new QueryWrapper<>();

        queryWrapper.eq("equipment_id", equipmentId)
                .eq("status", "已完成")
                .orderByDesc("update_time");

        return workOrderMapper.selectList(queryWrapper);
    }
}
