package com.equipment.controller;

import com.equipment.common.Result;
import com.equipment.config.AgentSecurity.Delegation;
import com.equipment.service.BusinessTools;
import jakarta.validation.Valid;
import org.springframework.web.bind.annotation.*;

@RestController
public class ToolController {
    private final BusinessTools tools;
    public ToolController(BusinessTools tools) { this.tools = tools; }

    @GetMapping("/parts/{id}")
    public Result<?> list(@PathVariable long id) { return Result.success(tools.parts(id)); }

    @PostMapping("/parts/save")
    public Result<?> save(@RequestBody @Valid BusinessTools.Part part) {
        tools.save(part);
        return Result.success(tools.parts(part.device()));
    }

    @PostMapping("/internal/draft")
    public Object prepare(@RequestAttribute("grant") Delegation grant, @RequestBody @Valid BusinessTools.Draft d) {
        if (d.device() != grant.device()) throw new IllegalArgumentException();
        return tools.draft(grant,d);
    }
}
