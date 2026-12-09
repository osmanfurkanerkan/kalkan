package telemetry

import (
	"context"
	"encoding/json"
	"fmt"
	"log"
	"sync/atomic"
	"time"

	"github.com/google/uuid"
	"github.com/osmanfurkanerkan/kalkan/services/telemetry-gateway/internal/proto"
	"github.com/redis/go-redis/v9"
	"github.com/segmentio/kafka-go"
)

type GeoStore interface {
	SaveBatch(ctx context.Context, batch []proto.UnitPosition) error
	ListUnits(ctx context.Context, scenarioID string) ([]proto.UnitPosition, error)
	FindNearby(ctx context.Context, scenarioID string, lat, lon, radiusM float64) ([]proto.UnitPosition, error)
}

type KafkaBatchSink interface {
	PublishBatch(ctx context.Context, batch []proto.UnitPosition) error
	Close() error
}

type Metrics struct {
	Accepted  atomic.Uint64
	Rejected  atomic.Uint64
	Dropped   atomic.Uint64
	Flushed   atomic.Uint64
	FlushErrs atomic.Uint64
}

func (m *Metrics) RenderPrometheus() string {
	return fmt.Sprintf(
		"# HELP kalkan_telemetry_accepted_total Dogrulanan ve kanala alinan konum sayisi\n"+
			"# TYPE kalkan_telemetry_accepted_total counter\n"+
			"kalkan_telemetry_accepted_total %d\n"+
			"# HELP kalkan_telemetry_rejected_total Gecersiz koordinat/sicrama nedeniyle reddedilen konum sayisi\n"+
			"# TYPE kalkan_telemetry_rejected_total counter\n"+
			"kalkan_telemetry_rejected_total %d\n"+
			"# HELP kalkan_telemetry_backpressure_dropped_total Kanal dolulugu (geri basinc) nedeniyle dusen istek\n"+
			"# TYPE kalkan_telemetry_backpressure_dropped_total counter\n"+
			"kalkan_telemetry_backpressure_dropped_total %d\n"+
			"# HELP kalkan_telemetry_flushed_total Redis GEO ve Kafka'ya yazilan konum sayisi\n"+
			"# TYPE kalkan_telemetry_flushed_total counter\n"+
			"kalkan_telemetry_flushed_total %d\n",
		m.Accepted.Load(), m.Rejected.Load(), m.Dropped.Load(), m.Flushed.Load(),
	)
}

// Pipeline receives positions on a bounded channel and flushes in batches (goroutine + channel pattern).
type Pipeline struct {
	validator     *Validator
	geo           GeoStore
	sink          KafkaBatchSink
	ch            chan proto.UnitPosition
	batchSize     int
	flushInterval time.Duration
	Metrics       *Metrics
}

func NewPipeline(validator *Validator, geo GeoStore, sink KafkaBatchSink, queueCap, batchSize int, flushInterval time.Duration) *Pipeline {
	return &Pipeline{
		validator:     validator,
		geo:           geo,
		sink:          sink,
		ch:            make(chan proto.UnitPosition, queueCap),
		batchSize:     batchSize,
		flushInterval: flushInterval,
		Metrics:       &Metrics{},
	}
}

// Enqueue validates and puts a position onto the bounded channel (non-blocking backpressure!).
func (p *Pipeline) Enqueue(pos proto.UnitPosition) (int, error) {
	if err := p.validator.Validate(&pos); err != nil {
		p.Metrics.Rejected.Add(1)
		return 400, err
	}
	// [ÖĞREN] Go select + default: kanal doluysa goroutine kilitlenmez;
	// istemciye HTTP 429 (geri basınç / backpressure) döner.
	select {
	case p.ch <- pos:
		p.Metrics.Accepted.Add(1)
		return 202, nil
	default:
		p.Metrics.Dropped.Add(1)
		return 429, fmt.Errorf("telemetri kuyrugu dolu (geri basinc)")
	}
}

// Run executes the background batch flusher goroutine until ctx is cancelled.
func (p *Pipeline) Run(ctx context.Context) {
	ticker := time.NewTicker(p.flushInterval)
	defer ticker.Stop()

	buf := make([]proto.UnitPosition, 0, p.batchSize)
	flush := func() {
		if len(buf) == 0 {
			return
		}
		fCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()

		if err := p.geo.SaveBatch(fCtx, buf); err != nil {
			p.Metrics.FlushErrs.Add(1)
			log.Printf("Redis GEO yazma hatasi: %v", err)
		}
		if err := p.sink.PublishBatch(fCtx, buf); err != nil {
			p.Metrics.FlushErrs.Add(1)
			log.Printf("Kafka batch yazma hatasi: %v", err)
		} else {
			p.Metrics.Flushed.Add(uint64(len(buf)))
		}
		buf = buf[:0]
	}

	for {
		select {
		case <-ctx.Done():
			flush()
			return
		case item := <-p.ch:
			buf = append(buf, item)
			if len(buf) >= p.batchSize {
				flush()
			}
		case <-ticker.C:
			flush()
		}
	}
}

// --- Redis GEO Store ---

type RedisGeoStore struct {
	client *redis.Client
}

func NewRedisGeoStore(addr string) *RedisGeoStore {
	return &RedisGeoStore{client: redis.NewClient(&redis.Options{Addr: addr})}
}

func (r *RedisGeoStore) Ping(ctx context.Context) error {
	return r.client.Ping(ctx).Err()
}

func (r *RedisGeoStore) SaveBatch(ctx context.Context, batch []proto.UnitPosition) error {
	pipe := r.client.Pipeline()
	for _, u := range batch {
		geoKey := "geo:units:" + u.ScenarioID
		metaKey := "geo:unit_meta:" + u.ScenarioID
		// [ÖĞREN] Redis GEOADD: (lon, lat) sırasıyla Geohash indexine ekler -> O(log N)
		pipe.GeoAdd(ctx, geoKey, &redis.GeoLocation{
			Name:      u.UnitID,
			Longitude: u.Lon,
			Latitude:  u.Lat,
		})
		raw, _ := json.Marshal(u)
		pipe.HSet(ctx, metaKey, u.UnitID, string(raw))
		pipe.Expire(ctx, geoKey, 30*time.Minute)
		pipe.Expire(ctx, metaKey, 30*time.Minute)
	}
	_, err := pipe.Exec(ctx)
	return err
}

func (r *RedisGeoStore) ListUnits(ctx context.Context, scenarioID string) ([]proto.UnitPosition, error) {
	all, err := r.client.HGetAll(ctx, "geo:unit_meta:"+scenarioID).Result()
	if err != nil {
		return nil, err
	}
	out := make([]proto.UnitPosition, 0, len(all))
	for _, raw := range all {
		var u proto.UnitPosition
		if err := json.Unmarshal([]byte(raw), &u); err == nil {
			out = append(out, u)
		}
	}
	return out, nil
}

func (r *RedisGeoStore) FindNearby(ctx context.Context, scenarioID string, lat, lon, radiusM float64) ([]proto.UnitPosition, error) {
	ids, err := r.client.GeoSearch(ctx, "geo:units:"+scenarioID, &redis.GeoSearchQuery{
		Longitude:  lon,
		Latitude:   lat,
		Radius:     radiusM,
		RadiusUnit: "m",
		Sort:       "ASC",
	}).Result()
	if err != nil || len(ids) == 0 {
		return []proto.UnitPosition{}, err
	}
	vals, err := r.client.HMGet(ctx, "geo:unit_meta:"+scenarioID, ids...).Result()
	if err != nil {
		return nil, err
	}
	out := make([]proto.UnitPosition, 0, len(vals))
	for _, v := range vals {
		if s, ok := v.(string); ok {
			var u proto.UnitPosition
			if json.Unmarshal([]byte(s), &u) == nil {
				out = append(out, u)
			}
		}
	}
	return out, nil
}

// --- Pure-Go Kafka Batch Producer ---

type KafkaProducer struct {
	writer *kafka.Writer
}

func NewKafkaProducer(brokers []string, topic string) *KafkaProducer {
	return &KafkaProducer{
		writer: &kafka.Writer{
			Addr:         kafka.TCP(brokers...),
			Topic:        topic,
			Balancer:     &kafka.Hash{},
			RequiredAcks: kafka.RequireAll,
			BatchTimeout: 50 * time.Millisecond,
		},
	}
}

func (k *KafkaProducer) PublishBatch(ctx context.Context, batch []proto.UnitPosition) error {
	msgs := make([]kafka.Message, 0, len(batch))
	for _, u := range batch {
		payload := proto.MarshalUnitPositionReported(u)
		env := proto.MarshalEventEnvelope(
			uuid.NewString(),
			"units.positions.v1",
			"telemetry-gateway",
			u.ScenarioID,
			time.Now().UTC(),
			payload,
		)
		msgs = append(msgs, kafka.Message{
			Key:   []byte(u.ScenarioID),
			Value: env,
		})
	}
	return k.writer.WriteMessages(ctx, msgs...)
}

func (k *KafkaProducer) Close() error {
	return k.writer.Close()
}
