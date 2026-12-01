using Kalkan.AlertSvc.Domain;
using AlertEntity = Kalkan.AlertSvc.Domain.Alert;
using Microsoft.EntityFrameworkCore;

namespace Kalkan.AlertSvc.Infrastructure;

public sealed class AlertDbContext(DbContextOptions<AlertDbContext> options) : DbContext(options)
{
    public DbSet<AlertRule> AlertRules => Set<AlertRule>();
    public DbSet<AlertEntity> Alerts => Set<AlertEntity>();
    public DbSet<AlertTransition> AlertTransitions => Set<AlertTransition>();
    public DbSet<OutboxMessage> OutboxMessages => Set<OutboxMessage>();

    public static readonly Guid CriticalJammingRuleId = Guid.Parse("11111111-1111-1111-1111-111111111101");
    public static readonly Guid WarningJammingRuleId = Guid.Parse("11111111-1111-1111-1111-111111111102");

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        modelBuilder.Entity<AlertRule>(e =>
        {
            e.ToTable("alert_rule");
            e.HasKey(x => x.Id);
            e.Property(x => x.Id).HasColumnName("id").ValueGeneratedNever();
            e.Property(x => x.Name).HasColumnName("name").IsRequired();
            e.Property(x => x.EventType).HasColumnName("event_type").IsRequired();
            e.Property(x => x.MinScore).HasColumnName("min_score");
            e.Property(x => x.Severity).HasColumnName("severity").IsRequired();
            e.Property(x => x.DedupWindowSec).HasColumnName("dedup_window_sec");
            e.Property(x => x.Enabled).HasColumnName("enabled");
            e.HasIndex(x => x.Name).IsUnique();
        });

        modelBuilder.Entity<AlertEntity>(e =>
        {
            e.ToTable("alert");
            e.HasKey(x => x.Id);
            e.Property(x => x.Id).HasColumnName("id").ValueGeneratedNever();
            e.Property(x => x.RuleId).HasColumnName("rule_id");
            e.Property(x => x.SourceEventId).HasColumnName("source_event_id");
            e.Property(x => x.SensorId).HasColumnName("sensor_id").IsRequired();
            e.Property(x => x.AnomalyId).HasColumnName("anomaly_id").IsRequired();
            e.Property(x => x.DedupKey).HasColumnName("dedup_key").IsRequired();
            e.Property(x => x.Severity).HasColumnName("severity").IsRequired();
            e.Property(x => x.Status).HasColumnName("status").IsRequired();
            e.Property(x => x.Title).HasColumnName("title").IsRequired();
            e.Property(x => x.FLowHz).HasColumnName("f_low_hz");
            e.Property(x => x.FHighHz).HasColumnName("f_high_hz");
            e.Property(x => x.Score).HasColumnName("score");
            e.Property(x => x.DetailsJson).HasColumnName("details").IsRequired();
            e.Property(x => x.CreatedAt).HasColumnName("created_at");

            e.HasIndex(x => x.SourceEventId).IsUnique();
            e.HasIndex(x => new { x.Status, x.CreatedAt });
            e.HasOne(x => x.Rule).WithMany().HasForeignKey(x => x.RuleId);
            e.HasMany(x => x.Transitions).WithOne().HasForeignKey(t => t.AlertId).OnDelete(DeleteBehavior.Cascade);
        });

        modelBuilder.Entity<AlertTransition>(e =>
        {
            e.ToTable("alert_transition");
            e.HasKey(x => x.Id);
            e.Property(x => x.Id).HasColumnName("id").ValueGeneratedNever();
            e.Property(x => x.AlertId).HasColumnName("alert_id");
            e.Property(x => x.FromStatus).HasColumnName("from_status").IsRequired();
            e.Property(x => x.ToStatus).HasColumnName("to_status").IsRequired();
            e.Property(x => x.Actor).HasColumnName("actor").IsRequired();
            e.Property(x => x.Note).HasColumnName("note").IsRequired();
            e.Property(x => x.At).HasColumnName("at");
        });

        modelBuilder.Entity<OutboxMessage>(e =>
        {
            e.ToTable("outbox");
            e.HasKey(x => x.Id);
            e.Property(x => x.Id).HasColumnName("id").ValueGeneratedNever();
            e.Property(x => x.AggregateType).HasColumnName("aggregate_type").IsRequired();
            e.Property(x => x.AggregateId).HasColumnName("aggregate_id");
            e.Property(x => x.EventType).HasColumnName("event_type").IsRequired();
            e.Property(x => x.PartitionKey).HasColumnName("partition_key").IsRequired();
            e.Property(x => x.Payload).HasColumnName("payload").IsRequired();
            e.Property(x => x.CreatedAt).HasColumnName("created_at");
            e.Property(x => x.PublishedAt).HasColumnName("published_at");
            e.HasIndex(x => x.PublishedAt);
        });
    }

    public static async Task EnsureSchemaAndSeedAsync(AlertDbContext db, CancellationToken ct = default)
    {
        await db.Database.EnsureCreatedAsync(ct);

        if (!await db.AlertRules.AnyAsync(ct))
        {
            db.AlertRules.AddRange(
                new AlertRule
                {
                    Id = CriticalJammingRuleId,
                    Name = "jamming_critical_high_score",
                    EventType = "ew.jamming.detected.v1",
                    MinScore = 0.70,
                    Severity = "critical",
                    DedupWindowSec = 20,
                    Enabled = true,
                },
                new AlertRule
                {
                    Id = WarningJammingRuleId,
                    Name = "jamming_warning_medium_score",
                    EventType = "ew.jamming.detected.v1",
                    MinScore = 0.45,
                    Severity = "warning",
                    DedupWindowSec = 30,
                    Enabled = true,
                });
            await db.SaveChangesAsync(ct);
        }
    }
}
