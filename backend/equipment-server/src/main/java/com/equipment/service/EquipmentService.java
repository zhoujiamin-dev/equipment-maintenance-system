package com.equipment.service;

import com.equipment.entity.Equipment;
import com.equipment.mapper.EquipmentMapper;
import org.springframework.stereotype.Service;
import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.baomidou.mybatisplus.extension.plugins.pagination.Page;
import com.equipment.exception.BusinessException;

import java.util.List;
import org.springframework.transaction.annotation.Transactional;

@Service
public class EquipmentService {
    private final EquipmentMapper equipmentMapper;
    private final DeviceCache cache;

    public EquipmentService(EquipmentMapper equipmentMapper, DeviceCache cache) {
        this.equipmentMapper = equipmentMapper;
        this.cache = cache;
    }

    public List<Equipment> list() {
        return equipmentMapper.selectList(null);
    }

    public Equipment getById(Long id) {

        Equipment e = cache.get(id);
        if (e == null) throw new BusinessException(1001, "设备不存在");
        return e;
    }

    @Transactional
    public boolean add(Equipment equipment) {

        // 1. 设备编号不能为空
        if (equipment.getEquipmentNo() == null ||
                equipment.getEquipmentNo().trim().isEmpty()) {
            throw new BusinessException(1002, "设备编号不能为空");
        }

        // 2. 设备名称不能为空
        if (equipment.getEquipmentName() == null ||
                equipment.getEquipmentName().trim().isEmpty()) {
            throw new BusinessException(1003, "设备名称不能为空");
        }

        // 3. 检查设备编号是否重复
        QueryWrapper<Equipment> queryWrapper = new QueryWrapper<>();
        queryWrapper.eq("equipment_no", equipment.getEquipmentNo());

        Long count = equipmentMapper.selectCount(queryWrapper);

        if (count > 0) {
            throw new BusinessException(1004, "设备编号已存在");
        }

        // 4. 如果没有填写状态，默认设为“正常”
        if (equipment.getStatus() == null ||
                equipment.getStatus().trim().isEmpty()) {
            equipment.setStatus("正常");
        }

        // 5. 保存设备
        boolean saved = equipmentMapper.insert(equipment) > 0;
        if (saved) cache.changed(equipment.getId());
        return saved;
    }

    @Transactional
    public boolean update(Equipment equipment) {

        Equipment oldEquipment = equipmentMapper.selectById(equipment.getId());

        if (oldEquipment == null) {
            throw new BusinessException(1005, "设备不存在，无法修改");
        }

        equipment.setStatus(null);
        boolean success = equipmentMapper.updateById(equipment) > 0;

        if (success) cache.changed(equipment.getId());
        return success;
    }

    @Transactional
    public boolean delete(Long id) {

        Equipment equipment = equipmentMapper.selectById(id);

        if (equipment == null) {
            throw new BusinessException(1006, "设备不存在，无法删除");
        }

        boolean success = equipmentMapper.deleteById(id) > 0;

        if (success) cache.changed(id);
        return success;
    }

    public Page<Equipment> page(Long current, Long size, String name, String status) {

        // 1. 创建分页对象
        Page<Equipment> page = new Page<>(current, size);

        // 2. 创建查询条件
        QueryWrapper<Equipment> queryWrapper = new QueryWrapper<>();

        // 3. 如果传了设备名称，就进行模糊查询
        if (name != null && !name.trim().isEmpty()) {
            queryWrapper.like("equipment_name", name);
        }

        // 4. 如果传了设备状态，就按照状态查询
        if (status != null && !status.trim().isEmpty()) {
            queryWrapper.eq("status", status);
        }

        // 5. 分页查询
        return equipmentMapper.selectPage(page, queryWrapper);
    }
}
