// Package proto encodes KALKAN EventEnvelope + UnitPositionReported in exact Protobuf wire format
// matching contracts/proto/kalkan/common/v1/envelope.proto and kalkan/telemetry/v1/telemetry.proto.
package proto

import (
	"math"
	"time"

	"google.golang.org/protobuf/encoding/protowire"
)

type UnitPosition struct {
	ScenarioID string    `json:"scenarioId"`
	UnitID     string    `json:"unitId"`
	Callsign   string    `json:"callsign"`
	UnitType   string    `json:"unitType"`
	Lat        float64   `json:"lat"`
	Lon        float64   `json:"lon"`
	AltitudeM  float64   `json:"altitudeM"`
	SpeedMps   float64   `json:"speedMps"`
	RecordedAt time.Time `json:"recordedAt"`
}

func appendString(b []byte, num protowire.Number, s string) []byte {
	if s == "" {
		return b
	}
	b = protowire.AppendTag(b, num, protowire.BytesType)
	return protowire.AppendString(b, s)
}

func appendBytes(b []byte, num protowire.Number, v []byte) []byte {
	if len(v) == 0 {
		return b
	}
	b = protowire.AppendTag(b, num, protowire.BytesType)
	return protowire.AppendBytes(b, v)
}

func appendDouble(b []byte, num protowire.Number, v float64) []byte {
	if v == 0 {
		return b
	}
	b = protowire.AppendTag(b, num, protowire.Fixed64Type)
	return protowire.AppendFixed64(b, math.Float64bits(v))
}

func appendVarint(b []byte, num protowire.Number, v uint64) []byte {
	if v == 0 {
		return b
	}
	b = protowire.AppendTag(b, num, protowire.VarintType)
	return protowire.AppendVarint(b, v)
}

func encodeTimestamp(t time.Time) []byte {
	if t.IsZero() {
		t = time.Now().UTC()
	}
	var ts []byte
	ts = appendVarint(ts, 1, uint64(t.Unix()))
	ts = appendVarint(ts, 2, uint64(t.Nanosecond()))
	return ts
}

// MarshalUnitPositionReported encodes kalkan.telemetry.v1.UnitPositionReported.
func MarshalUnitPositionReported(p UnitPosition) []byte {
	var b []byte
	b = appendString(b, 1, p.ScenarioID)
	b = appendString(b, 2, p.UnitID)
	b = appendString(b, 3, p.Callsign)
	b = appendString(b, 4, p.UnitType)
	b = appendDouble(b, 5, p.Lat)
	b = appendDouble(b, 6, p.Lon)
	b = appendDouble(b, 7, p.AltitudeM)
	b = appendDouble(b, 8, p.SpeedMps)
	b = appendBytes(b, 9, encodeTimestamp(p.RecordedAt))
	return b
}

// MarshalEventEnvelope wraps a payload inside kalkan.common.v1.EventEnvelope.
func MarshalEventEnvelope(eventID, eventType, producer, correlationID string, occurredAt time.Time, payload []byte) []byte {
	var b []byte
	b = appendString(b, 1, eventID)
	b = appendString(b, 2, eventType)
	b = appendVarint(b, 3, 1) // schema_version = 1
	b = appendBytes(b, 4, encodeTimestamp(occurredAt))
	b = appendString(b, 5, producer)
	b = appendString(b, 6, correlationID)
	b = appendBytes(b, 8, payload)
	return b
}
