package telemetry

import (
	"context"
	"sync"
	"testing"
	"time"

	"github.com/osmanfurkanerkan/kalkan/services/telemetry-gateway/internal/proto"
	"google.golang.org/protobuf/encoding/protowire"
)

type fakeGeo struct {
	mu      sync.Mutex
	batches int
	saved   []proto.UnitPosition
}

func (f *fakeGeo) SaveBatch(_ context.Context, batch []proto.UnitPosition) error {
	f.mu.Lock()
	defer f.mu.Unlock()
	f.batches++
	f.saved = append(f.saved, batch...)
	return nil
}

func (f *fakeGeo) ListUnits(_ context.Context, _ string) ([]proto.UnitPosition, error) { return f.saved, nil }
func (f *fakeGeo) FindNearby(_ context.Context, _ string, _, _, _ float64) ([]proto.UnitPosition, error) {
	return f.saved, nil
}

type fakeSink struct {
	mu        sync.Mutex
	published []proto.UnitPosition
}

func (f *fakeSink) PublishBatch(_ context.Context, batch []proto.UnitPosition) error {
	f.mu.Lock()
	defer f.mu.Unlock()
	f.published = append(f.published, batch...)
	return nil
}
func (f *fakeSink) Close() error { return nil }

func TestValidatorRejectsBoundsAndTeleportationJumps(t *testing.T) {
	v := NewValidator(100.0)
	t0 := time.Date(2026, 12, 9, 12, 0, 0, 0, time.UTC)

	// Gecersiz enlem
	badLat := proto.UnitPosition{ScenarioID: "sc1", UnitID: "u1", Lat: 95.0, Lon: 32.8, RecordedAt: t0}
	if err := v.Validate(&badLat); err == nil {
		t.Fatal("gecersiz enlem reddedilmeliydi")
	}

	// Ilk gecerli konum (Ankara)
	p1 := proto.UnitPosition{ScenarioID: "sc1", UnitID: "u1", Lat: 39.9334, Lon: 32.8597, SpeedMps: 12, RecordedAt: t0}
	if err := v.Validate(&p1); err != nil {
		t.Fatalf("gecerli ilk konum reddedildi: %v", err)
	}

	// 1 saniyede 100 km isinlanma -> reddedilmeli!
	jump := proto.UnitPosition{ScenarioID: "sc1", UnitID: "u1", Lat: 40.9334, Lon: 32.8597, SpeedMps: 12, RecordedAt: t0.Add(time.Second)}
	if err := v.Validate(&jump); err == nil {
		t.Fatal("imkansiz sicrama reddedilmeliydi")
	}

	// 1 saniyede ~11 m normal hareket -> kabul edilmeli!
	okMove := proto.UnitPosition{ScenarioID: "sc1", UnitID: "u1", Lat: 39.9335, Lon: 32.8597, SpeedMps: 11, RecordedAt: t0.Add(time.Second)}
	if err := v.Validate(&okMove); err != nil {
		t.Fatalf("normal hareket reddedildi: %v", err)
	}
}

func TestPipelineBatchFlushAndBackpressure(t *testing.T) {
	geo := &fakeGeo{}
	sink := &fakeSink{}
	p := NewPipeline(NewValidator(150), geo, sink, 2, 2, 50*time.Millisecond)

	// Worker baslamadan 2 oge kabul edilir, 3. oge geri basinc (429) verir!
	t0 := time.Now().UTC()
	for i, uid := range []string{"u1", "u2"} {
		code, err := p.Enqueue(proto.UnitPosition{ScenarioID: "sc1", UnitID: uid, Lat: 39.93 + float64(i)*0.001, Lon: 32.86, RecordedAt: t0})
		if err != nil || code != 202 {
			t.Fatalf("kabul bekleniyordu: code=%d err=%v", code, err)
		}
	}
	code, err := p.Enqueue(proto.UnitPosition{ScenarioID: "sc1", UnitID: "u3", Lat: 39.94, Lon: 32.86, RecordedAt: t0})
	if err == nil || code != 429 {
		t.Fatalf("429 geri basinc bekleniyordu: code=%d err=%v", code, err)
	}

	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan struct{})
	go func() {
		p.Run(ctx)
		close(done)
	}()

	time.Sleep(80 * time.Millisecond)
	cancel()
	<-done

	if len(geo.saved) != 2 || len(sink.published) != 2 {
		t.Fatalf("2 konumun flush edilmesi bekleniyordu: geo=%d kafka=%d", len(geo.saved), len(sink.published))
	}
}

func TestProtobufWireEncodingMatchesContractTags(t *testing.T) {
	payload := proto.MarshalUnitPositionReported(proto.UnitPosition{
		ScenarioID: "sc-1",
		UnitID:     "u-1",
		Callsign:   "ALP-01",
		UnitType:   "vehicle",
		Lat:        39.9334,
		Lon:        32.8597,
		AltitudeM:  900.0,
		SpeedMps:   14.5,
		RecordedAt: time.Unix(1765280000, 0).UTC(),
	})
	env := proto.MarshalEventEnvelope("evt-1", "units.positions.v1", "telemetry-gateway", "sc-1", time.Unix(1765280000, 0).UTC(), payload)

	// EventEnvelope alan tag'leri (1..8) hatasiz cozulmeli
	seen := map[protowire.Number]bool{}
	rem := env
	for len(rem) > 0 {
		num, typ, n := protowire.ConsumeTag(rem)
		if n < 0 {
			t.Fatalf("bozuk protobuf tag: %d", n)
		}
		rem = rem[n:]
		m := protowire.ConsumeFieldValue(num, typ, rem)
		if m < 0 {
			t.Fatalf("bozuk protobuf deger: %d", m)
		}
		seen[num] = true
		rem = rem[m:]
	}
	for _, req := range []protowire.Number{1, 2, 3, 4, 5, 6, 8} {
		if !seen[req] {
			t.Fatalf("EventEnvelope tag %d eksik", req)
		}
	}
}
