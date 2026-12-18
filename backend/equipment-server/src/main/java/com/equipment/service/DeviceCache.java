package com.equipment.service;

import com.equipment.entity.Equipment;
import com.equipment.mapper.EquipmentMapper;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.slf4j.LoggerFactory;

import java.time.Duration;
import java.util.BitSet;
import java.util.concurrent.ThreadLocalRandom;

@Component
public class DeviceCache {
    private final EquipmentMapper mapper;
    private final StringRedisTemplate redis;
    private final ObjectMapper json;
    private final Object[] stripes = new Object[128];
    private final BitSet bloom = new BitSet(1 << 20);
    private boolean initialized;
    // An unsuccessful eviction must not expose stale data when Redis reconnects.
    private final java.util.Set<Long> pendingDeletes = java.util.concurrent.ConcurrentHashMap.newKeySet();

    public DeviceCache(EquipmentMapper mapper, StringRedisTemplate redis, ObjectMapper json) {
        this.mapper = mapper;
        this.redis = redis;
        this.json = json;
        java.util.Arrays.setAll(stripes, i -> new Object());
    }

    private int bit(long id, int salt) {
        long h = id + 0x9e3779b97f4a7c15L * (salt + 1);
        h = (h ^ (h >>> 30)) * 0xbf58476d1ce4e5b9L;
        h = (h ^ (h >>> 27)) * 0x94d049bb133111ebL;
        return (int)(h ^ (h >>> 31)) & 0xfffff;
    }

    private synchronized void remember(long id) {
        for (int i = 0; i < 4; i++) bloom.set(bit(id, i));
    }

    private synchronized boolean possible(long id) {
        if (!initialized) {
            mapper.selectList(new QueryWrapper<Equipment>().select("id")).forEach(e -> remember(e.getId()));
            initialized = true;
        }
        for (int i = 0; i < 4; i++) if (!bloom.get(bit(id, i))) return false;
        return true;
    }

    private Object lock(long id) { return stripes[Math.floorMod(id, stripes.length)]; }

    public Equipment get(long id) {
        if (!possible(id)) return null;
        synchronized (lock(id)) {
            String key = "equipment:" + id;
            try {
                if (pendingDeletes.contains(id)) {
                    redis.delete(key);
                    pendingDeletes.remove(id);
                }
                String value = redis.opsForValue().get(key);
                if (value != null) return json.readValue(value, Equipment.class);
            } catch (Exception e) {
                degraded(e);
                return mapper.selectById(id);
            }
            Equipment row = mapper.selectById(id);
            if (row != null) {
                try {
                    redis.opsForValue().set(key, json.writeValueAsString(row),
                            Duration.ofSeconds(ThreadLocalRandom.current().nextInt(540, 661)));
                } catch (Exception e) { degraded(e); }
            }
            return row;
        }
    }

    static void degraded(Exception e) {
        LoggerFactory.getLogger(DeviceCache.class).warn("cache_degraded reason={}", e.getClass().getSimpleName());
    }

    public void changed(long id) {
        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
            @Override public void afterCommit() {
                remember(id);
                synchronized (lock(id)) {
                    pendingDeletes.add(id);
                    try {
                        redis.delete("equipment:" + id);
                        pendingDeletes.remove(id);
                    }
                    catch (RuntimeException e) { degraded(e); }
                }
            }
        });
    }
}
