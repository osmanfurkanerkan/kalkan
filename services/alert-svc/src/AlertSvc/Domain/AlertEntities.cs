namespace Kalkan.AlertSvc.Domain;

/// <summary>
/// Alarm kuralı (alert_rule tablosu — Bölüm 9.4.3).
/// </summary>
public sealed class AlertRule
{
    public Guid Id { get; set; }
    public string Name { get; set; } = string.Empty;
    public string EventType { get; set; } = "ew.jamming.detected.v1";
    public double MinScore { get; set; } = 0.55;
    public string Severity { get; set; } = "critical";
    public int DedupWindowSec { get; set; } = 30;
    public bool Enabled { get; set; } = true;
}

/// <summary>
/// Alarm varlığı ve yaşam döngüsü durum makinesi (OPEN -> ACKNOWLEDGED -> RESOLVED).
/// </summary>
public sealed class Alert
{
    public Guid Id { get; set; }
    public Guid RuleId { get; set; }
    public AlertRule? Rule { get; set; }
    public Guid SourceEventId { get; set; }
    public string SensorId { get; set; } = string.Empty;
    public string AnomalyId { get; set; } = string.Empty;
    public string DedupKey { get; set; } = string.Empty;
    public string Severity { get; set; } = "critical";
    public string Status { get; set; } = AlertStatuses.Open;
    public string Title { get; set; } = string.Empty;
    public double FLowHz { get; set; }
    public double FHighHz { get; set; }
    public double Score { get; set; }
    public string DetailsJson { get; set; } = "{}";
    public DateTimeOffset CreatedAt { get; set; } = DateTimeOffset.UtcNow;

    public List<AlertTransition> Transitions { get; set; } = [];

    /// <summary>
    /// [ÖĞREN] Durum makinesi (State Machine): yalnızca izinli geçişlere izin verir,
    /// geçersiz geçişlerde InvalidOperationException fırlatır ve denetim izi üretir.
    /// </summary>
    public AlertTransition TransitionTo(string targetStatus, string actor, string? note = null)
    {
        if (!AlertStatuses.IsValidTransition(Status, targetStatus))
        {
            throw new InvalidOperationException(
                $"Gecersiz alarm durum gecisi: '{Status}' -> '{targetStatus}'");
        }

        var transition = new AlertTransition
        {
            Id = Guid.NewGuid(),
            AlertId = Id,
            FromStatus = Status,
            ToStatus = targetStatus,
            Actor = string.IsNullOrWhiteSpace(actor) ? "operator" : actor,
            Note = note ?? string.Empty,
            At = DateTimeOffset.UtcNow,
        };

        Status = targetStatus;
        Transitions.Add(transition);
        return transition;
    }
}

public static class AlertStatuses
{
    public const string Open = "open";
    public const string Acknowledged = "acknowledged";
    public const string Resolved = "resolved";

    public static bool IsValidTransition(string from, string to) => (from, to) switch
    {
        (Open, Acknowledged) => true,
        (Open, Resolved) => true,
        (Acknowledged, Resolved) => true,
        _ => false,
    };
}

/// <summary>
/// Alarm durum değişikliği denetim izi (audit trail — alert_transition tablosu).
/// </summary>
public sealed class AlertTransition
{
    public Guid Id { get; set; }
    public Guid AlertId { get; set; }
    public string FromStatus { get; set; } = string.Empty;
    public string ToStatus { get; set; } = string.Empty;
    public string Actor { get; set; } = "system";
    public string Note { get; set; } = string.Empty;
    public DateTimeOffset At { get; set; } = DateTimeOffset.UtcNow;
}

/// <summary>
/// [ÖĞREN] Transactional Outbox satırı: DB kaydı ve Kafka yayını aynı ACID
/// transaction'ında garanti edilir; PublishedAt NULL olanlar worker tarafından basılır.
/// </summary>
public sealed class OutboxMessage
{
    public Guid Id { get; set; }
    public string AggregateType { get; set; } = "alert";
    public Guid AggregateId { get; set; }
    public string EventType { get; set; } = "alerts.raised.v1";
    public string PartitionKey { get; set; } = string.Empty;
    public byte[] Payload { get; set; } = [];
    public DateTimeOffset CreatedAt { get; set; } = DateTimeOffset.UtcNow;
    public DateTimeOffset? PublishedAt { get; set; }
}
