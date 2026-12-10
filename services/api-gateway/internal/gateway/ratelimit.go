package gateway

import (
	"context"
	"fmt"
	"sync"
	"time"

	"github.com/redis/go-redis/v9"
)

// RateLimiter istemci bazlı hız sınırlama soyutlamasıdır (HTTP 429 koruması).
type RateLimiter interface {
	Allow(ctx context.Context, key string) (allowed bool, remaining int, limit int)
}

// RedisRateLimiter Redis INCR + EXPIRE ile dağıtık hız sınırı uygular.
type RedisRateLimiter struct {
	client *redis.Client
	limit  int
	window time.Duration
}

func NewRedisRateLimiter(addr string, limit int, window time.Duration) *RedisRateLimiter {
	return &RedisRateLimiter{
		client: redis.NewClient(&redis.Options{Addr: addr}),
		limit:  limit,
		window: window,
	}
}

func (r *RedisRateLimiter) Allow(ctx context.Context, key string) (bool, int, int) {
	bucket := time.Now().Unix() / int64(r.window.Seconds())
	redisKey := fmt.Sprintf("rl:gw:%s:%d", key, bucket)
	pipe := r.client.Pipeline()
	incr := pipe.Incr(ctx, redisKey)
	pipe.Expire(ctx, redisKey, r.window+time.Second)
	if _, err := pipe.Exec(ctx); err != nil {
		// [NEDEN] Redis geçici erişilemezse gateway tüm trafiği durdurmak yerine fail-open davranır.
		return true, r.limit, r.limit
	}
	count := int(incr.Val())
	if count > r.limit {
		return false, 0, r.limit
	}
	return true, r.limit - count, r.limit
}

// MemoryRateLimiter birim testler ve Redis'siz yerel denemeler için bellek içi sınırlayıcıdır.
type MemoryRateLimiter struct {
	mu     sync.Mutex
	limit  int
	window time.Duration
	counts map[string]int
	reset  time.Time
}

func NewMemoryRateLimiter(limit int, window time.Duration) *MemoryRateLimiter {
	return &MemoryRateLimiter{
		limit:  limit,
		window: window,
		counts: make(map[string]int),
		reset:  time.Now().Add(window),
	}
}

func (m *MemoryRateLimiter) Allow(_ context.Context, key string) (bool, int, int) {
	m.mu.Lock()
	defer m.mu.Unlock()
	now := time.Now()
	if now.After(m.reset) {
		m.counts = make(map[string]int)
		m.reset = now.Add(m.window)
	}
	m.counts[key]++
	if m.counts[key] > m.limit {
		return false, 0, m.limit
	}
	return true, m.limit - m.counts[key], m.limit
}
