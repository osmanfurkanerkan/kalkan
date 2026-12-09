package telemetry

import (
	"fmt"
	"math"
	"sync"
	"time"

	"github.com/osmanfurkanerkan/kalkan/services/telemetry-gateway/internal/proto"
)

const earthRadiusM = 6_371_000.0

// HaversineMeters calculates great-circle distance in meters between two WGS84 points.
// [FORMÜL] d = 2 * R * asin(sqrt(sin²(Δlat/2) + cos(lat1)*cos(lat2)*sin²(Δlon/2)))
func HaversineMeters(lat1, lon1, lat2, lon2 float64) float64 {
	rad := math.Pi / 180.0
	dLat := (lat2 - lat1) * rad
	dLon := (lon2 - lon1) * rad
	a := math.Sin(dLat/2)*math.Sin(dLat/2) +
		math.Cos(lat1*rad)*math.Cos(lat2*rad)*math.Sin(dLon/2)*math.Sin(dLon/2)
	return 2 * earthRadiusM * math.Asin(math.Min(1.0, math.Sqrt(a)))
}

type lastFix struct {
	lat float64
	lon float64
	at  time.Time
}

// Validator checks coordinate bounds and rejects physically impossible teleportation jumps.
type Validator struct {
	maxSpeedMps float64
	mu          sync.Mutex
	lastByUnit  map[string]lastFix
}

func NewValidator(maxSpeedMps float64) *Validator {
	if maxSpeedMps <= 0 {
		maxSpeedMps = 150.0 // ~540 km/h ust sinir (kara + taktik IHA)
	}
	return &Validator{
		maxSpeedMps: maxSpeedMps,
		lastByUnit:  make(map[string]lastFix),
	}
}

func (v *Validator) Validate(p *proto.UnitPosition) error {
	if p.ScenarioID == "" || p.UnitID == "" {
		return fmt.Errorf("scenarioId ve unitId zorunludur")
	}
	if p.Lat < -90 || p.Lat > 90 || p.Lon < -180 || p.Lon > 180 || math.IsNaN(p.Lat) || math.IsNaN(p.Lon) {
		return fmt.Errorf("gecersiz WGS84 koordinati: lat=%v lon=%v", p.Lat, p.Lon)
	}
	if p.SpeedMps < 0 || p.SpeedMps > v.maxSpeedMps {
		return fmt.Errorf("gecersiz hiz degeri: %.2f m/s (max %.2f)", p.SpeedMps, v.maxSpeedMps)
	}
	if p.RecordedAt.IsZero() {
		p.RecordedAt = time.Now().UTC()
	}

	v.mu.Lock()
	defer v.mu.Unlock()
	key := p.ScenarioID + ":" + p.UnitID
	if prev, ok := v.lastByUnit[key]; ok {
		dt := p.RecordedAt.Sub(prev.at).Seconds()
		if dt > 0.05 {
			distM := HaversineMeters(prev.lat, prev.lon, p.Lat, p.Lon)
			impliedSpeed := distM / dt
			if impliedSpeed > v.maxSpeedMps {
				return fmt.Errorf("imkansiz konum sicramasi: %.1f m / %.2f s = %.1f m/s", distM, dt, impliedSpeed)
			}
		}
	}
	v.lastByUnit[key] = lastFix{lat: p.Lat, lon: p.Lon, at: p.RecordedAt}
	return nil
}
