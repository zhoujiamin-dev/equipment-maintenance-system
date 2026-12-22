package com.equipment.modules.feedback;

import com.equipment.common.Result;
import jakarta.validation.Valid;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/work-order/{id}/feedback")
public class FeedbackController {
    private final FeedbackService feedback;
    public FeedbackController(FeedbackService feedback) { this.feedback = feedback; }

    @GetMapping
    public Result<?> get(@PathVariable long id) {
        return Result.success(feedback.get(id));
    }

    @PostMapping
    public Result<?> submit(@PathVariable long id, @RequestAttribute("actor") Long actor,
                            @Valid @RequestBody FeedbackService.Submission body) {
        feedback.submit(id,actor,body);
        return get(id);
    }

    @PutMapping("/review")
    public Result<?> review(@PathVariable long id, @RequestAttribute("actor") Long actor,
                            @Valid @RequestBody FeedbackService.Review review) {
        feedback.review(id,actor,review);
        return get(id);
    }
}
