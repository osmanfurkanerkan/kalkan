using Confluent.Kafka;
using Kalkan.AlertSvc.Application;
using Microsoft.EntityFrameworkCore;

namespace Kalkan.AlertSvc.Infrastructure;

/// <summary>
/// [ÖĞREN] Outbox Publisher Worker: `outbox` tablosunda `published_at IS NULL` olan
/// kayıtları sırayla okuyup Kafka `alerts.raised.v1` topic'ine yazar ve `published_at` alanını doldurur.
/// </summary>
public sealed class OutboxPublisherWorker(
    IServiceScopeFactory scopeFactory,
    AlertMetrics metrics,
    IConfiguration configuration,
    ILogger<OutboxPublisherWorker> logger) : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        var bootstrap = configuration["KAFKA_BOOTSTRAP_SERVERS"] ?? "localhost:9092";
        var producerConfig = new ProducerConfig
        {
            BootstrapServers = bootstrap,
            Acks = Acks.All,
            EnableIdempotence = true,
            ClientId = "kalkan-alert-svc-outbox",
        };

        using var producer = new ProducerBuilder<string, byte[]>(producerConfig).Build();
        logger.LogInformation("OutboxPublisherWorker baslatildi (bootstrap={Bootstrap})", bootstrap);

        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                using var scope = scopeFactory.CreateScope();
                var db = scope.ServiceProvider.GetRequiredService<AlertDbContext>();

                var pending = await db.OutboxMessages
                    .Where(m => m.PublishedAt == null)
                    .OrderBy(m => m.CreatedAt)
                    .Take(25)
                    .ToListAsync(stoppingToken);

                foreach (var msg in pending)
                {
                    await producer.ProduceAsync(
                        msg.EventType,
                        new Message<string, byte[]> { Key = msg.PartitionKey, Value = msg.Payload },
                        stoppingToken);

                    msg.PublishedAt = DateTimeOffset.UtcNow;
                    metrics.IncOutboxPublished();
                }

                if (pending.Count > 0)
                {
                    await db.SaveChangesAsync(stoppingToken);
                }
            }
            catch (OperationCanceledException)
            {
                break;
            }
            catch (Exception ex)
            {
                logger.LogError(ex, "Outbox yayinlama hatasi (yeniden denenecek)");
            }

            await Task.Delay(500, stoppingToken);
        }

        producer.Flush(TimeSpan.FromSeconds(5));
    }
}
