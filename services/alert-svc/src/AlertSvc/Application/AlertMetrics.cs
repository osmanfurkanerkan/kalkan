using System.Text;

namespace Kalkan.AlertSvc.Application;

/// <summary>
/// Ek bağımlılık gerektirmeden Prometheus text formatında metrik üreten hafif sayaç sınıfı (NFR-10).
/// </summary>
public sealed class AlertMetrics
{
    private long _alertsRaised;
    private long _alertsDeduped;
    private long _alertsAcknowledged;
    private long _alertsResolved;
    private long _outboxPublished;
    private long _eventsFailed;

    public void IncRaised() => Interlocked.Increment(ref _alertsRaised);
    public void IncDeduped() => Interlocked.Increment(ref _alertsDeduped);
    public void IncAcknowledged() => Interlocked.Increment(ref _alertsAcknowledged);
    public void IncResolved() => Interlocked.Increment(ref _alertsResolved);
    public void IncOutboxPublished() => Interlocked.Increment(ref _outboxPublished);
    public void IncFailed() => Interlocked.Increment(ref _eventsFailed);

    public string RenderPrometheus()
    {
        var sb = new StringBuilder();
        sb.AppendLine("# HELP kalkan_alert_raised_total Olusturulan toplam alarm sayisi");
        sb.AppendLine("# TYPE kalkan_alert_raised_total counter");
        sb.AppendLine($"kalkan_alert_raised_total {Interlocked.Read(ref _alertsRaised)}");
        sb.AppendLine("# HELP kalkan_alert_deduped_total Redis dedup ile engellenen tekrarli olay sayisi");
        sb.AppendLine("# TYPE kalkan_alert_deduped_total counter");
        sb.AppendLine($"kalkan_alert_deduped_total {Interlocked.Read(ref _alertsDeduped)}");
        sb.AppendLine("# HELP kalkan_alert_acknowledged_total Operator tarafindan onaylanan (ACK) alarm sayisi");
        sb.AppendLine("# TYPE kalkan_alert_acknowledged_total counter");
        sb.AppendLine($"kalkan_alert_acknowledged_total {Interlocked.Read(ref _alertsAcknowledged)}");
        sb.AppendLine("# HELP kalkan_alert_resolved_total Kapatilan (RESOLVED) alarm sayisi");
        sb.AppendLine("# TYPE kalkan_alert_resolved_total counter");
        sb.AppendLine($"kalkan_alert_resolved_total {Interlocked.Read(ref _alertsResolved)}");
        sb.AppendLine("# HELP kalkan_alert_outbox_published_total Outbox worker ile Kafka'ya basilan olay sayisi");
        sb.AppendLine("# TYPE kalkan_alert_outbox_published_total counter");
        sb.AppendLine($"kalkan_alert_outbox_published_total {Interlocked.Read(ref _outboxPublished)}");
        sb.AppendLine("# HELP kalkan_alert_errors_total Hata alan olay sayisi");
        sb.AppendLine("# TYPE kalkan_alert_errors_total counter");
        sb.AppendLine($"kalkan_alert_errors_total {Interlocked.Read(ref _eventsFailed)}");
        return sb.ToString();
    }
}
