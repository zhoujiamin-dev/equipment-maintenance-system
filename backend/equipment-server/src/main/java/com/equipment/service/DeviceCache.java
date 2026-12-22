package com.equipment.service;

import com.equipment.entity.Equipment;
import com.equipment.mapper.EquipmentMapper;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.slf4j.LoggerFactory;
import javax.sql.DataSource;
import java.time.Duration;
import java.util.*;
import java.util.concurrent.ThreadLocalRandom;

@Component
public class DeviceCache {
    private final EquipmentMapper mapper;
    private final StringRedisTemplate redis;
    private final ObjectMapper json;
    private final JdbcTemplate db;
    private final io.micrometer.core.instrument.MeterRegistry metrics;
    private static final String BLOOM = "maintenance:known-devices";
    // Eviction also invalidates the previous loader's lease. A stale read can never refill it.
    private static final DefaultRedisScript<Long> PUBLISH = new DefaultRedisScript<>("""
        if redis.call('GET',KEYS[2]) ~= ARGV[1] then return 0 end
        redis.call('SET',KEYS[1],ARGV[2],'EX',ARGV[3])
        redis.call('DEL',KEYS[2])
        return 1
        """, Long.class);
    private static final DefaultRedisScript<Long> FILTER = new DefaultRedisScript<>("""
        local found=1
        for i=1,4 do
            if ARGV[5]=='add' then redis.call('SETBIT',KEYS[1],ARGV[i],1)
            elseif redis.call('GETBIT',KEYS[1],ARGV[i])==0 then found=0 end
        end
        return found
        """, Long.class);

    public DeviceCache(EquipmentMapper mapper, StringRedisTemplate redis, ObjectMapper json, DataSource source, io.micrometer.core.instrument.MeterRegistry metrics) {
        this.metrics=metrics;
        this.mapper = mapper;
        this.redis = redis;
        this.json = json;
        this.db = new JdbcTemplate(source);
    }

    private int bit(long id, int salt) {
        long h = id + 0x9e3779b97f4a7c15L * (salt + 1);
        h = (h ^ (h >>> 30)) * 0xbf58476d1ce4e5b9L;
        h = (h ^ (h >>> 27)) * 0x94d049bb133111ebL;
        return (int)(h ^ (h >>> 31)) & 0xfffff;
    }

    private boolean filter(long id, String action) {
        return Long.valueOf(1).equals(redis.execute(FILTER,List.of(BLOOM),
                String.valueOf(bit(id,0)), String.valueOf(bit(id,1)),
                String.valueOf(bit(id,2)), String.valueOf(bit(id,3)), action));
    }

    private String key(long id) { return "equipment:" + id; }

    public Equipment get(long id) {
        String key = key(id), lock = key+":loader";
        String owner = UUID.randomUUID().toString();
        try {
            for (int attempt=0; attempt<4; attempt++) {
                String cached = redis.opsForValue().get(key);
                if (cached!=null) {
                    metrics.counter("maintenance.device.cache","result","hit").increment();
                    return "-".equals(cached) ? null : json.readValue(cached, Equipment.class);
                }
                if (Boolean.TRUE.equals(redis.opsForValue().setIfAbsent(lock,owner,Duration.ofSeconds(4)))) {
                    // Double-check after acquiring the lease. The filter is only a hint during warm-up.
                    cached = redis.opsForValue().get(key);
                    if (cached!=null) {
                        release(lock,owner);
                        return "-".equals(cached) ? null : json.readValue(cached, Equipment.class);
                    }
                    break;
                }
                if (attempt==3) return mapper.selectById(id);
                Thread.sleep(15L*(attempt+1));
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return mapper.selectById(id);
        } catch (Exception e) {
            degraded(e);
            return mapper.selectById(id);
        }

        metrics.counter("maintenance.device.cache","result","miss").increment();
        Equipment row = mapper.selectById(id);
        try {
            int ttl = ThreadLocalRandom.current().nextInt(540,661);
            if (row==null) {
                // Short negative cache for a potentially deleted device, longer for a never-seen ID.
                ttl = filter(id,"check") ? 3 : 20;
            } else {
                filter(id,"add");
            }
            redis.execute(PUBLISH,List.of(key,lock),owner,row==null?"-":json.writeValueAsString(row),String.valueOf(ttl));
        } catch (Exception e) { degraded(e); }
        return row;
    }

    private void release(String lock, String owner) {
        redis.execute(new DefaultRedisScript<>("""
                if redis.call('GET',KEYS[1]) == ARGV[1] then return redis.call('DEL',KEYS[1]) end
                return 0
                """, Long.class), List.of(lock), owner);
    }

    static void degraded(Exception e) {
        LoggerFactory.getLogger(DeviceCache.class).warn("cache_degraded reason={}", e.getClass().getSimpleName());
    }

    public void changed(long id) {
        db.update("INSERT INTO cache_invalidation(device) VALUES (?)",id);
        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
            @Override public void afterCommit() {
                try { invalidate(id); }
                catch (RuntimeException ex) { degraded(ex); }
            }
        });
    }

    private void invalidate(long id) {
        redis.delete(List.of(key(id),key(id)+":loader"));
    }

    // Redeliver even after a crash between commit and cache eviction. Deletes are idempotent.
    @Scheduled(fixedDelayString="${CACHE_RETRY_MS:2000}")
    public void retry() {
        var events = db.query("SELECT id,device FROM cache_invalidation ORDER BY id LIMIT 100",
                (rs,n) -> new long[]{rs.getLong(1),rs.getLong(2)});
        for (long[] event:events) {
            try { invalidate(event[1]); }
            catch (RuntimeException e) { degraded(e); break; }
            db.update("DELETE FROM cache_invalidation WHERE id=?",event[0]);
        }
    }
}
