package com.equipment.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.equipment.entity.WorkOrder;
import org.apache.ibatis.annotations.Mapper;

@Mapper
public interface WorkOrderMapper extends BaseMapper<WorkOrder> {
    @org.apache.ibatis.annotations.Select("SELECT (SELECT COUNT(*) FROM order_confirmation WHERE order_id=#{id}) + (SELECT COUNT(*) FROM repair_feedback WHERE order_id=#{id})")
    int linked(@org.apache.ibatis.annotations.Param("id") Long id);
}
