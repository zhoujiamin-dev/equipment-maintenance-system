package com.equipment.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.equipment.entity.Equipment;
import org.apache.ibatis.annotations.Mapper;

@Mapper
public interface EquipmentMapper extends BaseMapper<Equipment> {
    @org.apache.ibatis.annotations.Select("SELECT id FROM equipment WHERE id=#{id} FOR UPDATE")
    Long lock(Long id);
}
