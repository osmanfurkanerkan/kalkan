using Confluent.Kafka;
using Kalkan.AlertSvc.Application;

namespace Kalkan.AlertSvc.Infrastructure;

/// <summary>
/// ew.jamming.detected.v1 ve ew.jamming.cleared.v1 topic'lerini manuel offset commit ile dinler.
/// </summary>
public sealed class KafkaAlertConsumer(
    IServiceScopeFactory scopeFactory,
    AlertMetrics metrics,
    IConfiguration configuration,
    ILogger<KafkaAlertConsumer> logger) : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        var bootstrap = configuration["KAFKA_BOOTSTRAP_SERVERS"] ?? "localhost:9092";
        var groupId = configuration["KAFKA_GROUP_ID"] ?? "alert-svc-v1";

        var config = new ConsumerConfig
        {
            BootstrapServers = bootstrap,
            GroupId = groupId,
            AutoOffsetReset = AutoOffsetReset.Earliest,
            EnableAutoCommit = false,
        };

        using var consumer = new ConsumerBuilder<string, byte[]>(config).Build();
        consumer.Subscribe(["ew.jamming.detected.v1", "ew.jamming.cleared.v1"]);
        logger.LogInformation("KafkaAlertConsumer baslatildi (bootstrap={Bootstrap})", bootstrap);

        await Task.Yield();
        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                var cr = consumer.Consume(TimeSpan.FromMilliseconds(400));
                if (cr?.Message?.Value is null) continue;

                using var scope = scopeFactory.CreateScope();
                var engine = scope.ServiceProvider.GetRequiredService<AlertEngine>();
                await engine.ProcessEnvelopeBytesAsync(cr.Message.Value, stoppingToken);
                consumer.Commit(cr);
            }
            catch (OperationCanceledException)
            {
                break;
            }
            catch (Exception ex)
            {
                metrics.IncFailed();
                logger.LogError(ex, "Kafka alarm tuketici hatasi");
                await Task.Delay(500, stoppingToken);
            }
        }

        consumer.Close();
    }
}
