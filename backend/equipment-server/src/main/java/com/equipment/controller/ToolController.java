package com.equipment.controller;

import com.equipment.common.Result;
import com.equipment.config.AgentSecurity.Delegation;
import com.equipment.service.BusinessTools;
import jakarta.validation.Valid;
import java.util.UUID;
import com.equipment.modules.approval.ApprovalService;
import org.springframework.web.bind.annotation.*;

@RestController
public class ToolController {
    private final BusinessTools tools;
    private final ApprovalService approvals;
    public ToolController(BusinessTools tools, ApprovalService approvals) {
        this.tools = tools;
        this.approvals = approvals;
    }

    @PostMapping("/internal/receipt")
    public Object receipt(@RequestAttribute("grant") Delegation g, @RequestBody Proof proof) {
        return approvals.receipt(g.actor(),g.session(),g.device(),proof.draft(),proof.digest());
    }

    public record Proof(UUID draft, String digest) {}

    @PostMapping("/agent/receipt")
    public Object receipt(@RequestAttribute("actor") Long actor, @RequestBody Operation op) {
        return approvals.receipt(actor,op.session_id(),op.device(),op.draft(),op.digest());
    }

    public record Operation(UUID session_id, long device, UUID draft, String digest) {}

    @GetMapping("/parts/{id}")
    public Result<?> list(@PathVariable long id) { return Result.success(tools.parts(id)); }

    @PostMapping("/parts/save")
    public Result<?> save(@RequestBody @Valid BusinessTools.Part part) {
        tools.save(part);
        return Result.success(tools.parts(part.device()));
    }

    @PostMapping("/internal/draft")
    public Object prepare(@RequestAttribute("grant") Delegation grant, @RequestBody @Valid ApprovalService.Draft d) {
        if (d.device() != grant.device()) throw new IllegalArgumentException();
        return approvals.draft(grant,d);
    }
}
