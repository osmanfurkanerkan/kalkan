package com.kalkan.orchestrator.application;

import java.time.Duration;
import java.util.Optional;

/**
 * [ÖĞREN] Dağıtık kilit (Distributed Lock) arayüzü: aynı senaryo için eşzamanlı
 *         çakışan iki yeniden planlama Saga'sını engeller (Redis SET NX EX).
 */
public interface DistributedLockManager {

    /**
     * Kilit alınırsa benzersiz token döner; başka bir işlem kilidi tutuyorsa Optional.empty() döner.
     */
    Optional<String> tryAcquire(String lockKey, Duration ttl);

    void release(String lockKey, String token);
}
