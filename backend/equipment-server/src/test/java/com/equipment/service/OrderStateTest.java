package com.equipment.service;

import com.equipment.exception.BusinessException;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class OrderStateTest {
    @Test void transitionMatrix() {
        for (var from : OrderState.values()) for (var to : OrderState.values()) {
            String pair = from + "/" + to;
            if (java.util.Set.of("待处理/处理中","待处理/已驳回","处理中/已完成").contains(pair))
                OrderState.check(from.name(), to.name(), "记录");
            else assertThrows(BusinessException.class, () -> OrderState.check(from.name(), to.name(), "记录"));
        }
    }
    @Test void noEmptyCompletion() {
        assertThrows(BusinessException.class, () -> OrderState.check("处理中", "已完成", " "));
    }
}
