package com.equipment.modules.equipment;

import com.equipment.entity.Equipment;
import jakarta.validation.constraints.*;
import java.time.LocalDate;

/** Only business fields belong in a profile edit, never the order-derived state. */
public record EquipmentEdit(@NotNull @Positive Long id, @NotBlank String equipmentNo,
        @NotBlank String equipmentName, String equipmentType, String model,
        String manufacturer, LocalDate purchaseDate, String location, String remark) {
    public Equipment toEntity() {
        Equipment row = new Equipment();
        row.setId(id);
        row.setEquipmentNo(equipmentNo);
        row.setEquipmentName(equipmentName);
        row.setEquipmentType(equipmentType);
        row.setModel(model);
        row.setManufacturer(manufacturer);
        row.setPurchaseDate(purchaseDate);
        row.setLocation(location);
        row.setRemark(remark);
        return row;
    }
}
