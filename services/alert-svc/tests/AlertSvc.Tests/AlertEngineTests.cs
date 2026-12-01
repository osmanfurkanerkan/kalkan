using Google.Protobuf;
using Google.Protobuf.WellKnownTypes;
using Kalkan.Alert.V1;
using Kalkan.AlertSvc.Api;
using Kalkan.AlertSvc.Application;
using Kalkan.AlertSvc.Domain;
using Kalkan.AlertSvc.Infrastructure;
using Kalkan.Common.V1;
using Kalkan.Ew.V1;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Logging.Abstractions;
using Xunit;

namespace Kalkan.AlertSvc.Tests;

public sealed class AlertEngineTests : IDisposable
{
    private readonly SqliteConnection _conn;
    private readonly AlertDbContext _db;

    public AlertEngineTests()
    {
        _conn = new SqliteConnection("DataSource=:memory:");
        _conn.Open();
        var opts = new DbContextOptionsBuilder<AlertDbContext>()
            .UseSqlite(_conn)
            .Options;
        _db = new AlertDbContext(opts);
        AlertDbContext.EnsureSchemaAndSeedAsync(_db).GetAwaiter().GetResult();
    }

    public void Dispose()
    {
        _db.Dispose();
        _conn.Dispose();
    }

    private static byte[] MakeJammingDetectedEnvelope(
        string eventId,
        string sensorId,
        string anomalyId,
        double score,
        double fLow = 432_950_000,
        double fHigh = 433_050_000)
    {
        var payload = new JammingDetected
        {
            AnomalyId = anomalyId,
            SensorId = sensorId,
            FLowHz = fLow,
            FHighHz = fHigh,
            Score = score,
            ExcessPowerDb = 16.5,
            FirstSeen = Timestamp.FromDateTimeOffset(DateTimeOffset.UtcNow),
            DetectorModelVersion = "yolo11n-v1",
        };
        payload.EvidenceDetectionIds.Add("det-1");

        var env = new EventEnvelope
        {
            EventId = eventId,
            EventType = "ew.jamming.detected.v1",
            SchemaVersion = 1,
            OccurredAt = Timestamp.FromDateTimeOffset(DateTimeOffset.UtcNow),
            Producer = "anomaly-svc",
            CorrelationId = "corr-test",
            Payload = payload.ToByteString(),
        };
        return env.ToByteArray();
    }

    private static byte[] MakeJammingClearedEnvelope(string eventId, string sensorId, string anomalyId, ulong durationSec)
    {
        var payload = new JammingCleared
        {
            AnomalyId = anomalyId,
            SensorId = sensorId,
            ClearedAt = Timestamp.FromDateTimeOffset(DateTimeOffset.UtcNow),
            DurationSec = durationSec,
        };
        var env = new EventEnvelope
        {
            EventId = eventId,
            EventType = "ew.jamming.cleared.v1",
            SchemaVersion = 1,
            OccurredAt = Timestamp.FromDateTimeOffset(DateTimeOffset.UtcNow),
            Producer = "anomaly-svc",
            CorrelationId = "corr-test",
            Payload = payload.ToByteString(),
        };
        return env.ToByteArray();
    }

    [Fact]
    public async Task JammingDetected_CreatesAlert_Transition_OutboxAtomically_AndBroadcastsSignalR()
    {
        var dedup = new InMemoryDedupStore();
        var notifier = new NoOpAlertNotifier();
        var metrics = new AlertMetrics();
        var engine = new AlertEngine(_db, dedup, notifier, metrics, NullLogger<AlertEngine>.Instance);

        var raw = MakeJammingDetectedEnvelope(Guid.NewGuid().ToString(), "S1", "anom-1", score: 0.85);
        var dto = await engine.ProcessEnvelopeBytesAsync(raw);

        Assert.NotNull(dto);
        Assert.Equal("critical", dto.Severity);
        Assert.Equal("open", dto.Status);
        Assert.Equal("S1", dto.SensorId);
        Assert.Single(dto.Transitions);

        // Outbox tablosuna ayni transaction'da 1 Protobuf zarfi yazilmis olmali
        var outboxRows = await _db.OutboxMessages.ToListAsync();
        Assert.Single(outboxRows);
        Assert.Equal("alerts.raised.v1", outboxRows[0].EventType);
        Assert.Null(outboxRows[0].PublishedAt);

        var outEnv = EventEnvelope.Parser.ParseFrom(outboxRows[0].Payload);
        var raised = AlertRaised.Parser.ParseFrom(outEnv.Payload);
        Assert.Equal(dto.Id.ToString(), raised.AlertId);
        Assert.Equal("critical", raised.Severity);

        // SignalR bildirim kontrolu
        Assert.Single(notifier.Sent);
        Assert.Equal("AlertRaised", notifier.Sent[0].Kind);
    }

    [Fact]
    public async Task DedupStore_SuppressesDuplicateJammingInSameBandWindow()
    {
        var dedup = new InMemoryDedupStore();
        var notifier = new NoOpAlertNotifier();
        var metrics = new AlertMetrics();
        var engine = new AlertEngine(_db, dedup, notifier, metrics, NullLogger<AlertEngine>.Instance);

        var first = await engine.ProcessEnvelopeBytesAsync(
            MakeJammingDetectedEnvelope(Guid.NewGuid().ToString(), "S1", "anom-1", score: 0.82));
        var second = await engine.ProcessEnvelopeBytesAsync(
            MakeJammingDetectedEnvelope(Guid.NewGuid().ToString(), "S1", "anom-2", score: 0.84));

        Assert.NotNull(first);
        Assert.Null(second);
        Assert.Equal(1, await _db.Alerts.CountAsync());
        Assert.Contains("kalkan_alert_deduped_total 1", metrics.RenderPrometheus());
    }

    [Fact]
    public async Task StateMachine_EnforcesValidTransitions_AndRejectsInvalidOnes()
    {
        var dedup = new InMemoryDedupStore();
        var notifier = new NoOpAlertNotifier();
        var metrics = new AlertMetrics();
        var engine = new AlertEngine(_db, dedup, notifier, metrics, NullLogger<AlertEngine>.Instance);

        var created = await engine.ProcessEnvelopeBytesAsync(
            MakeJammingDetectedEnvelope(Guid.NewGuid().ToString(), "S3", "anom-3", score: 0.60));
        Assert.NotNull(created);
        Assert.Equal("warning", created.Severity);

        // OPEN -> ACKNOWLEDGED
        var acked = await engine.TransitionAlertAsync(created.Id, AlertStatuses.Acknowledged, "osman", "Inceleniyor");
        Assert.NotNull(acked);
        Assert.Equal("acknowledged", acked.Status);
        Assert.Equal(2, acked.Transitions.Count);

        // ACKNOWLEDGED -> RESOLVED
        var resolved = await engine.TransitionAlertAsync(created.Id, AlertStatuses.Resolved, "osman", "Giderildi");
        Assert.NotNull(resolved);
        Assert.Equal("resolved", resolved.Status);
        Assert.Equal(3, resolved.Transitions.Count);

        // RESOLVED -> ACKNOWLEDGED (gecersiz gecis -> reddedilmeli!)
        await Assert.ThrowsAsync<InvalidOperationException>(() =>
            engine.TransitionAlertAsync(created.Id, AlertStatuses.Acknowledged, "osman", "Geri alma"));
    }

    [Fact]
    public async Task JammingCleared_AutoResolvesMatchingOpenAlert()
    {
        var dedup = new InMemoryDedupStore();
        var notifier = new NoOpAlertNotifier();
        var metrics = new AlertMetrics();
        var engine = new AlertEngine(_db, dedup, notifier, metrics, NullLogger<AlertEngine>.Instance);

        var created = await engine.ProcessEnvelopeBytesAsync(
            MakeJammingDetectedEnvelope(Guid.NewGuid().ToString(), "S1", "anom-99", score: 0.90));
        Assert.NotNull(created);

        var cleared = await engine.ProcessEnvelopeBytesAsync(
            MakeJammingClearedEnvelope(Guid.NewGuid().ToString(), "S1", "anom-99", durationSec: 12));
        Assert.NotNull(cleared);
        Assert.Equal("resolved", cleared.Status);
        Assert.Equal(2, notifier.Sent.Count);
        Assert.Equal("AlertUpdated", notifier.Sent[1].Kind);
    }
}
