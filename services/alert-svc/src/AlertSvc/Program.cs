using Kalkan.AlertSvc.Api;
using Kalkan.AlertSvc.Application;
using Kalkan.AlertSvc.Domain;
using Kalkan.AlertSvc.Infrastructure;
using Microsoft.EntityFrameworkCore;
using StackExchange.Redis;

var builder = WebApplication.CreateBuilder(args);

var pgHost = builder.Configuration["POSTGRES_HOST"] ?? "localhost";
var pgPort = builder.Configuration["POSTGRES_PORT"] ?? "5432";
var pgDb = builder.Configuration["ALERT_DB_NAME"] ?? "alert_db";
var pgUser = builder.Configuration["ALERT_DB_USER"] ?? "alert_user";
var pgPass = builder.Configuration["ALERT_DB_PASS"] ?? "alert_local_dev";
var connStr = $"Host={pgHost};Port={pgPort};Database={pgDb};Username={pgUser};Password={pgPass}";

builder.Services.AddDbContext<AlertDbContext>(opt => opt.UseNpgsql(connStr));

var redisConn = builder.Configuration["REDIS_CONNECTION"] ?? "localhost:6379";
builder.Services.AddSingleton<IConnectionMultiplexer>(_ => ConnectionMultiplexer.Connect(redisConn));
builder.Services.AddSingleton<IDedupStore, RedisDedupStore>();
builder.Services.AddSingleton<AlertMetrics>();
builder.Services.AddSingleton<IAlertNotifier, SignalRAlertNotifier>();
builder.Services.AddScoped<AlertEngine>();

builder.Services.AddSignalR();
builder.Services.AddCors(opt => opt.AddDefaultPolicy(p =>
    p.SetIsOriginAllowed(_ => true).AllowAnyHeader().AllowAnyMethod().AllowCredentials()));

if (!string.Equals(builder.Configuration["DISABLE_WORKERS"], "true", StringComparison.OrdinalIgnoreCase))
{
    builder.Services.AddHostedService<KafkaAlertConsumer>();
    builder.Services.AddHostedService<OutboxPublisherWorker>();
}

var app = builder.Build();
app.UseCors();

// Başlangıçta alert_db şemasını ve varsayılan jamming kurallarını oluştur
using (var scope = app.Services.CreateScope())
{
    var db = scope.ServiceProvider.GetRequiredService<AlertDbContext>();
    await AlertDbContext.EnsureSchemaAndSeedAsync(db);
}

app.MapGet("/health", () => Results.Ok(new { status = "ok", service = "alert-svc" }));
app.MapGet("/ready", async (AlertDbContext db) =>
{
    var canConnect = await db.Database.CanConnectAsync();
    return canConnect
        ? Results.Ok(new { status = "ready" })
        : Results.StatusCode(503);
});
app.MapGet("/metrics", (AlertMetrics metrics) =>
    Results.Text(metrics.RenderPrometheus(), "text/plain; version=0.0.4; charset=utf-8"));

app.MapGet("/api/rules", async (AlertDbContext db) =>
{
    var rules = await db.AlertRules.OrderByDescending(r => r.MinScore).ToListAsync();
    return Results.Ok(rules);
});

app.MapGet("/api/alerts", async (AlertDbContext db, string? status, int? limit) =>
{
    var query = db.Alerts
        .Include(a => a.Rule)
        .Include(a => a.Transitions)
        .AsQueryable();

    if (!string.IsNullOrWhiteSpace(status))
    {
        query = query.Where(a => a.Status == status.ToLowerInvariant());
    }

    var rows = await query
        .OrderByDescending(a => a.CreatedAt)
        .Take(Math.Clamp(limit ?? 50, 1, 200))
        .ToListAsync();

    return Results.Ok(rows.Select(AlertDto.FromEntity));
});

app.MapPost("/api/alerts/{id:guid}/ack", async (Guid id, AlertActionRequest? req, AlertEngine engine, CancellationToken ct) =>
{
    try
    {
        var updated = await engine.TransitionAlertAsync(
            id, AlertStatuses.Acknowledged, req?.Actor ?? "operator", req?.Note ?? "Operator onayi", ct);
        return updated is null ? Results.NotFound() : Results.Ok(updated);
    }
    catch (InvalidOperationException ex)
    {
        return Results.Conflict(new { error = ex.Message });
    }
});

app.MapPost("/api/alerts/{id:guid}/resolve", async (Guid id, AlertActionRequest? req, AlertEngine engine, CancellationToken ct) =>
{
    try
    {
        var updated = await engine.TransitionAlertAsync(
            id, AlertStatuses.Resolved, req?.Actor ?? "operator", req?.Note ?? "Operator tarafindan kapatildi", ct);
        return updated is null ? Results.NotFound() : Results.Ok(updated);
    }
    catch (InvalidOperationException ex)
    {
        return Results.Conflict(new { error = ex.Message });
    }
});

app.MapHub<AlertHub>("/hubs/alerts");

app.Run();
