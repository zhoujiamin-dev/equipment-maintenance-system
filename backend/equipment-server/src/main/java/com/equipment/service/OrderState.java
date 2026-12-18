package com.equipment.service;

import com.equipment.exception.BusinessException;

public enum OrderState {
    待处理, 处理中, 已完成, 已驳回;

    public static void check(String from, String to, String result) {
        if ("待处理".equals(from) && ("处理中".equals(to) || "已驳回".equals(to))) return;
        if ("处理中".equals(from) && "已完成".equals(to)) {
            if (result == null || result.isBlank() || result.length() > 500)
                throw new BusinessException(2008, "请填写有效处理结果");
            return;
        }
        throw new BusinessException(2006, "工单状态流转不合法");
    }
}
