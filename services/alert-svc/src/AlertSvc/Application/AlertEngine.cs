using System.Text.Json;
using Google.Protobuf;
using Google.Protobuf.WellKnownTypes;
using Kalkan.Alert.V1;
using Kalkan.AlertSvc.Api;
using Kalkan.AlertSvc.Domain;
using AlertEntity = Kalkan.AlertSvc.Domain.Alert;
using Kalkan.AlertSvc.Infrastructure;
using Kalkan.Common.V1;
using Kalkan.Ew.V1;
using Microsoft.EntityFrameworkCore;

namespace Kalkan.AlertSvc.Application;

/// <summary>
/// Kural değerlendirme, Redis tekrar engelleme (dedup), Transactional Outbox ve
/// SignalR canlı bildirim orkestrasyonunu yürütür (Bölüm 7.1.8).
/// </summary>
public sealed class AlertEngine(
    AlertDbContext db,
    IDedupStore dedupStore,
    IAlertNotifier notifier,
    AlertMetrics metrics,
    ILogger<AlertEngine> logger)
{
    public async Task<AlertDto?> ProcessEnvelopeBytesAsync(byte[] rawBytes, CancellationToken ct = default)
    {
        var envelope = EventEnvelope.Parser.ParseFrom(rawBytes);
        return envelope.EventType switch
        {
            "ew.jamming.detected.v1" => await HandleJammingDetectedAsync(envelope, ct),
            "ew.jamming.cleared.v1" => await HandleJammingClearedAsync(envelope, ct),
            _ => null,
        };
    }

    public async Task<AlertDto?> HandleJammingDetectedAsync(EventEnvelope envelope, CancellationToken ct = default)
    {
        var sourceEventId = ParseUuidOrDeterministic(envelope.EventId);
        var jamming = JammingDetected.Parser.ParseFrom(envelope.Payload);

        // Idempotency: aynı source_event_id zaten işlendiyse atla
        if (await db.Alerts.AnyAsync(a => a.SourceEventId == sourceEventId, ct))
        {
            metrics.IncDeduped();
            return null;
        }

        // Kural seçimi: en yüksek MinScore eşleşen aktif kural (critical > warning)
        var rule = await db.AlertRules
            .Where(r => r.Enabled && r.EventType == "ew.jamming.detected.v1" && jamming.Score >= r.MinScore)
            .OrderByDescending(r => r.MinScore)
            .FirstOrDefaultAsync(ct);

        if (rule is null)
        {
            return null;
        }

        var centerMHz = ((jamming.FLowHz + jamming.FHighHz) / 2.0) / 1_000_000.0;
        var bandKey = Math.Round(centerMHz, 1).ToString("0.0", System.Globalization.CultureInfo.InvariantCulture);
        var dedupKey = $"alert:dedup:{jamming.SensorId}:{bandKey}:{rule.Severity}";

        var acquired = await dedupStore.TryAcquireAsync(dedupKey, TimeSpan.FromSeconds(rule.DedupWindowSec), ct);
        if (!acquired)
        {
            metrics.IncDeduped();
            logger.LogInformation("Tekrarli jamming alarmi Redis dedup ile atlandi: {DedupKey}", dedupKey);
            return null;
        }

        var alertId = Guid.NewGuid();
        var now = DateTimeOffset.UtcNow;
        var title = $"[{rule.Severity.ToUpperInvariant()}] {jamming.SensorId} sensöründe {centerMHz:0.00} MHz bandında karıştırma şüphesi (skor {jamming.Score:0.00})";

        var alert = new AlertEntity
        {
            Id = alertId,
            RuleId = rule.Id,
            Rule = rule,
            SourceEventId = sourceEventId,
            SensorId = jamming.SensorId,
            AnomalyId = jamming.AnomalyId,
            DedupKey = dedupKey,
            Severity = rule.Severity,
            Status = AlertStatuses.Open,
            Title = title,
            FLowHz = jamming.FLowHz,
            FHighHz = jamming.FHighHz,
            Score = jamming.Score,
            DetailsJson = JsonSerializer.Serialize(new
            {
                jamming.ExcessPowerDb,
                jamming.DetectorModelVersion,
                EvidenceCount = jamming.EvidenceDetectionIds.Count,
                CorrelationId = envelope.CorrelationId,
            }),
            CreatedAt = now,
        };

        alert.Transitions.Add(new AlertTransition
        {
            Id = Guid.NewGuid(),
            AlertId = alertId,
            FromStatus = "none",
            ToStatus = AlertStatuses.Open,
            Actor = "system",
            Note = $"Kural eslesmesi: {rule.Name}",
            At = now,
        });

        var outboxEnvelope = BuildAlertRaisedEnvelope(alert, rule.Name, envelope.CorrelationId, envelope.EventId);
        var outboxRow = new OutboxMessage
        {
            Id = Guid.NewGuid(),
            AggregateType = "alert",
            AggregateId = alertId,
            EventType = "alerts.raised.v1",
            PartitionKey = jamming.SensorId,
            Payload = outboxEnvelope.ToByteArray(),
            CreatedAt = now,
            PublishedAt = null,
        };

        // [DİKKAT] Transactional Outbox garantisi: Alert + AlertTransition + OutboxMessage
        // aynı SaveChangesAsync (tek DB transaction) içinde atomik olarak kaydedilir!
        db.Alerts.Add(alert);
        db.OutboxMessages.Add(outboxRow);
        await db.SaveChangesAsync(ct);

        metrics.IncRaised();
        var dto = AlertDto.FromEntity(alert);
        await notifier.BroadcastAlertRaisedAsync(dto, ct);

        logger.LogWarning("Yeni alarm olusturuldu: alertId={AlertId} sensor={Sensor} severity={Severity}",
            alertId, alert.SensorId, alert.Severity);
        return dto;
    }

    public async Task<AlertDto?> HandleJammingClearedAsync(EventEnvelope envelope, CancellationToken ct = default)
    {
        var cleared = JammingCleared.Parser.ParseFrom(envelope.Payload);
        var matching = await db.Alerts
            .Include(a => a.Rule)
            .Include(a => a.Transitions)
            .Where(a => a.AnomalyId == cleared.AnomalyId && a.Status != AlertStatuses.Resolved)
            .ToListAsync(ct);

        var openAlert = matching
            .OrderByDescending(a => a.CreatedAt)
            .FirstOrDefault();

        if (openAlert is null)
        {
            return null;
        }

        var transition = openAlert.TransitionTo(
            AlertStatuses.Resolved,
            actor: "system",
            note: $"Jamming temizlendi (sure: {cleared.DurationSec} sn)");
        db.AlertTransitions.Add(transition);

        var outboxEnvelope = BuildAlertRaisedEnvelope(
            openAlert,
            openAlert.Rule?.Name ?? "auto_clear",
            envelope.CorrelationId,
            envelope.EventId);

        db.OutboxMessages.Add(new OutboxMessage
        {
            Id = Guid.NewGuid(),
            AggregateType = "alert",
            AggregateId = openAlert.Id,
            EventType = "alerts.raised.v1",
            PartitionKey = openAlert.SensorId,
            Payload = outboxEnvelope.ToByteArray(),
            CreatedAt = DateTimeOffset.UtcNow,
        });

        await db.SaveChangesAsync(ct);
        metrics.IncResolved();

        var dto = AlertDto.FromEntity(openAlert);
        await notifier.BroadcastAlertUpdatedAsync(dto, ct);
        return dto;
    }

    public async Task<AlertDto?> TransitionAlertAsync(
        Guid alertId,
        string targetStatus,
        string actor,
        string? note,
        CancellationToken ct = default)
    {
        var alert = await db.Alerts
            .Include(a => a.Rule)
            .Include(a => a.Transitions)
            .FirstOrDefaultAsync(a => a.Id == alertId, ct);

        if (alert is null)
        {
            return null;
        }

        var transition = alert.TransitionTo(targetStatus, actor, note);
        db.AlertTransitions.Add(transition);

        var outboxEnvelope = BuildAlertRaisedEnvelope(
            alert,
            alert.Rule?.Name ?? "operator_action",
            correlationId: alert.Id.ToString(),
            causationId: transition.Id.ToString());

        db.OutboxMessages.Add(new OutboxMessage
        {
            Id = Guid.NewGuid(),
            AggregateType = "alert",
            AggregateId = alert.Id,
            EventType = "alerts.raised.v1",
            PartitionKey = alert.SensorId,
            Payload = outboxEnvelope.ToByteArray(),
            CreatedAt = DateTimeOffset.UtcNow,
        });

        await db.SaveChangesAsync(ct);

        if (targetStatus == AlertStatuses.Acknowledged) metrics.IncAcknowledged();
        if (targetStatus == AlertStatuses.Resolved) metrics.IncResolved();

        var dto = AlertDto.FromEntity(alert);
        await notifier.BroadcastAlertUpdatedAsync(dto, ct);
        return dto;
    }

    private static EventEnvelope BuildAlertRaisedEnvelope(
        AlertEntity alert,
        string ruleName,
        string correlationId,
        string causationId)
    {
        var payload = new AlertRaised
        {
            AlertId = alert.Id.ToString(),
            RuleName = ruleName,
            SourceEventId = alert.SourceEventId.ToString(),
            SensorId = alert.SensorId,
            Severity = alert.Severity,
            Status = alert.Status,
            Title = alert.Title,
            FLowHz = alert.FLowHz,
            FHighHz = alert.FHighHz,
            Score = alert.Score,
            CreatedAt = Timestamp.FromDateTimeOffset(alert.CreatedAt),
        };

        return new EventEnvelope
        {
            EventId = Guid.NewGuid().ToString(),
            EventType = "alerts.raised.v1",
            SchemaVersion = 1,
            OccurredAt = Timestamp.FromDateTimeOffset(DateTimeOffset.UtcNow),
            Producer = "alert-svc",
            CorrelationId = string.IsNullOrWhiteSpace(correlationId) ? alert.Id.ToString() : correlationId,
            CausationId = causationId,
            Payload = payload.ToByteString(),
        };
    }

    private static Guid ParseUuidOrDeterministic(string raw)
    {
        if (Guid.TryParse(raw, out var parsed)) return parsed;
        var hash = System.Security.Cryptography.MD5.HashData(System.Text.Encoding.UTF8.GetBytes(raw));
        return new Guid(hash);
    }
}
