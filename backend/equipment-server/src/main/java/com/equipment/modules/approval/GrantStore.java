package com.equipment.modules.approval;

import com.equipment.config.AgentSecurity.Delegation;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.time.Duration;
import java.util.UUID;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.stereotype.Component;

@Component
public class GrantStore {
    private final ObjectMapper json;
    private final StringRedisTemplate redis;
    private static final String PREFIX = "maintenance:grant:";
    private static final DefaultRedisScript<Long> RATE = new DefaultRedisScript<>("""
            local n = redis.call('INCR',KEYS[1])
            if n == 1 then redis.call('PEXPIRE',KEYS[1],1000) end
            return n
            """, Long.class);

    public GrantStore(ObjectMapper json, StringRedisTemplate redis) {
        this.json = json;
        this.redis = redis;
    }

    public String issue(Delegation grant) {
        String token = UUID.randomUUID().toString();
        try {
            Long count = redis.execute(RATE, java.util.List.of("maintenance:limit:"+grant.actor()));
            if (count==null || count>12) throw new IllegalStateException("Agent rate limit");
            redis.opsForValue().set(PREFIX+token, json.writeValueAsString(grant), Duration.ofSeconds(90));
            return token;
        } catch (com.fasterxml.jackson.core.JsonProcessingException ex) {
            throw new IllegalStateException("Cannot encode grant", ex);
        }
    }

    public Delegation get(String token) {
        if (token.length()!=36) return null;
        try {
            String data = redis.opsForValue().get(PREFIX+token);
            return data==null ? null : json.readValue(data, Delegation.class);
        } catch (Exception ex) {
            return null;
        }
    }

    public void revoke(String token) {
        try { redis.delete(PREFIX+token); }
        catch (RuntimeException ex) {
            org.slf4j.LoggerFactory.getLogger(GrantStore.class).warn("grant_revoke_failed reason={}",ex.getClass().getSimpleName());
        }
    }
}
