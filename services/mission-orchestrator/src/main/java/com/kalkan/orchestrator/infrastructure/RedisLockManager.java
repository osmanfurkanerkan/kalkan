package com.kalkan.orchestrator.infrastructure;

import com.kalkan.orchestrator.application.DistributedLockManager;
import java.time.Duration;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.data.redis.core.script.DefaultRedisScript;
import org.springframework.stereotype.Component;

/**
 * [ÖĞREN] Redis dağıtık kilit (SET NX EX + atomik Lua serbest bırakma):
 *         Yalnızca kilidi alan sahip (token eşleşirse) kilidi silebilir; başka bir
 *         Saga'nın kilidini yanlışlıkla açma riski ortadan kalkar.
 */
@Component
public class RedisLockManager implements DistributedLockManager {

    private static final Logger log = LoggerFactory.getLogger(RedisLockManager.class);
    private static final DefaultRedisScript<Long> UNLOCK_SCRIPT = new DefaultRedisScript<>(
            "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end",
            Long.class);

    private final StringRedisTemplate redis;

    public RedisLockManager(StringRedisTemplate redis) {
        this.redis = redis;
    }

    @Override
    public Optional<String> tryAcquire(String lockKey, Duration ttl) {
        String token = UUID.randomUUID().toString();
        Boolean ok = redis.opsForValue().setIfAbsent(lockKey, token, ttl);
        if (Boolean.TRUE.equals(ok)) {
            return Optional.of(token);
        }
        return Optional.empty();
    }

    @Override
    public void release(String lockKey, String token) {
        try {
            redis.execute(UNLOCK_SCRIPT, List.of(lockKey), token);
        } catch (Exception ex) {
            log.warn("Redis lock release warning for {}: {}", lockKey, ex.getMessage());
        }
    }
}
