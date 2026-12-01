using AlertEntity = Kalkan.AlertSvc.Domain.Alert;

namespace Kalkan.AlertSvc.Api;

public sealed record AlertTransitionDto(
    Guid Id,
    string FromStatus,
    string ToStatus,
    string Actor,
    string Note,
    DateTimeOffset At);

public sealed record AlertDto(
    Guid Id,
    string RuleName,
    Guid SourceEventId,
    string SensorId,
    string AnomalyId,
    string Severity,
    string Status,
    string Title,
    double FLowHz,
    double FHighHz,
    double Score,
    DateTimeOffset CreatedAt,
    IReadOnlyList<AlertTransitionDto> Transitions)
{
    public static AlertDto FromEntity(AlertEntity alert) => new(
        alert.Id,
        alert.Rule?.Name ?? "unknown",
        alert.SourceEventId,
        alert.SensorId,
        alert.AnomalyId,
        alert.Severity,
        alert.Status,
        alert.Title,
        alert.FLowHz,
        alert.FHighHz,
        alert.Score,
        alert.CreatedAt,
        alert.Transitions
            .OrderBy(t => t.At)
            .Select(t => new AlertTransitionDto(t.Id, t.FromStatus, t.ToStatus, t.Actor, t.Note, t.At))
            .ToList());
}

public sealed record AlertActionRequest(string? Actor, string? Note);
