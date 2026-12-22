package com.equipment.controller;

import com.equipment.config.AgentSecurity;
import com.equipment.modules.approval.ApprovalService;
import com.equipment.exception.BusinessException;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import io.github.resilience4j.ratelimiter.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.servlet.mvc.method.annotation.StreamingResponseBody;
import org.slf4j.LoggerFactory;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.*;

@RestController
public class AgentGateway {
    private final AgentSecurity security;
    private final io.micrometer.core.instrument.MeterRegistry metrics;
    private final ObjectMapper json;
    private final ApprovalService tools;
    private final CircuitBreaker breaker = CircuitBreaker.of("agent",
            io.github.resilience4j.circuitbreaker.CircuitBreakerConfig.custom().slidingWindowSize(10)
                    .minimumNumberOfCalls(4).build());
    private final RateLimiter limiter = RateLimiter.of("agent", RateLimiterConfig.custom()
            .limitRefreshPeriod(Duration.ofSeconds(1)).limitForPeriod(12).timeoutDuration(Duration.ZERO).build());
    @Value("${AGENT_URL:http://127.0.0.1:8000}") String url;
    @Value("${AGENT_SECRET:}") String secret;

    public AgentGateway(AgentSecurity security, ObjectMapper json, ApprovalService tools,
                        io.micrometer.core.instrument.MeterRegistry metrics) {
        this.metrics=metrics;
        this.tools = tools;
        this.security = security;
        this.json = json;
    }

    public record Turn(UUID session_id, long device, String message, String action, UUID draft, String digest) {}

    @PostMapping(value="/agent/stream", produces="text/event-stream;charset=UTF-8")
    public StreamingResponseBody stream(@RequestAttribute("actor") Long actor, @RequestAttribute("role") String role,
                                        @RequestBody Turn turn, jakarta.servlet.http.HttpServletResponse response) {
        if (turn.action == null || turn.session_id == null || turn.device <= 0 || turn.message == null || turn.message.length() > 480 ||
                !Set.of("ask","order","confirm","cancel","restore").contains(turn.action))
            throw new BusinessException(400, "无效会话");
        if ("VIEWER".equals(role) && !Set.of("ask","restore").contains(turn.action)) {
            response.setStatus(403);
            return out -> {};
        }
        boolean confirm = turn.action.equals("confirm");
        if ((confirm || turn.action.equals("cancel")) && (turn.draft == null || turn.digest == null))
            throw new BusinessException(400, "缺少草稿凭证");

        response.setContentType("text/event-stream;charset=UTF-8");
        response.setHeader("Cache-Control","no-store");
        response.setHeader("X-Accel-Buffering","no");
        return out -> {
            UUID request = UUID.randomUUID();
            long start = System.nanoTime();
            if (turn.action.equals("cancel") && !tools.cancel(actor,turn.session_id,turn.device,turn.draft,turn.digest)) {
                out.write("data: {\"stage\":\"error\",\"message\":\"草稿无效或已提交，请核对工单\"}\n\n".getBytes(StandardCharsets.UTF_8));
                return;
            }
            var log = LoggerFactory.getLogger(AgentGateway.class);
            log.info("request_id={} trace_id={} session_id={} action={}",request,request,turn.session_id,turn.action);
            try {
                if (secret.isBlank() || !limiter.acquirePermission()) throw new IllegalStateException();
                String grant = security.issue(actor,turn.session_id,confirm ? turn.draft : null,
                        turn.digest,turn.device,role,request);
                try {
                    breaker.executeCallable(() -> {
                        HttpURLConnection conn = (HttpURLConnection) URI.create(url + "/stream").toURL().openConnection();
                        try {
                            conn.setInstanceFollowRedirects(false);
                            conn.setDoOutput(true);
                            conn.setConnectTimeout(2500);
                            conn.setReadTimeout(65000);
                            conn.setRequestProperty("Content-Type","application/json");
                            conn.setRequestProperty("X-Agent-Secret",secret);
                            conn.setRequestProperty("X-Grant",grant);
                            conn.setRequestProperty("X-Actor",actor.toString());
                            conn.setRequestProperty("X-Request-Id",request.toString());
                            conn.setRequestProperty("traceparent","00-"+request.toString().replace("-","")
                                    +"-"+UUID.randomUUID().toString().replace("-","").substring(0,16)+"-01");
                            try (var body = conn.getOutputStream()) { json.writeValue(body,turn); }
                            try (var in = conn.getInputStream()) {
                                byte[] buf = new byte[4096];
                                for (int n; (n=in.read(buf)) != -1;) { out.write(buf,0,n); out.flush(); }
                            }
                            return true;
                        } finally { conn.disconnect(); }
                    });
                } finally { security.revoke(grant); }
            } catch (Exception ex) {
                metrics.counter("maintenance.agent.gateway.failures").increment();
                log.warn("request_id={} agent_failure={}",request,ex.getClass().getSimpleName());
                out.write("data: {\"stage\":\"error\",\"message\":\"诊断暂不可用，可手工报修或恢复会话核对结果\"}\n\n".getBytes(StandardCharsets.UTF_8));
            } finally {
                metrics.timer("maintenance.agent.gateway","action",turn.action)
                        .record(System.nanoTime()-start,java.util.concurrent.TimeUnit.NANOSECONDS);
            }
        };
    }
}
