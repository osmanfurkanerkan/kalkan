using Microsoft.AspNetCore.SignalR;

namespace Kalkan.AlertSvc.Api;

/// <summary>
/// c2-ui operatör arayüzüne anlık alarm bildirimleri iten SignalR Hub'ı (/hubs/alerts — NFR-02).
/// </summary>
public sealed class AlertHub : Hub;

public interface IAlertNotifier
{
    Task BroadcastAlertRaisedAsync(AlertDto alert, CancellationToken ct = default);
    Task BroadcastAlertUpdatedAsync(AlertDto alert, CancellationToken ct = default);
}

public sealed class SignalRAlertNotifier(IHubContext<AlertHub> hubContext) : IAlertNotifier
{
    public Task BroadcastAlertRaisedAsync(AlertDto alert, CancellationToken ct = default) =>
        hubContext.Clients.All.SendAsync("AlertRaised", alert, ct);

    public Task BroadcastAlertUpdatedAsync(AlertDto alert, CancellationToken ct = default) =>
        hubContext.Clients.All.SendAsync("AlertUpdated", alert, ct);
}

public sealed class NoOpAlertNotifier : IAlertNotifier
{
    public List<(string Kind, AlertDto Alert)> Sent { get; } = [];

    public Task BroadcastAlertRaisedAsync(AlertDto alert, CancellationToken ct = default)
    {
        Sent.Add(("AlertRaised", alert));
        return Task.CompletedTask;
    }

    public Task BroadcastAlertUpdatedAsync(AlertDto alert, CancellationToken ct = default)
    {
        Sent.Add(("AlertUpdated", alert));
        return Task.CompletedTask;
    }
}
