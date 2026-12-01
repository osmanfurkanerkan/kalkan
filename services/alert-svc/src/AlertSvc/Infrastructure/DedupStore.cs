using System.Collections.Concurrent;
using StackExchange.Redis;

namespace Kalkan.AlertSvc.Infrastructure;

public interface IDedupStore
{
    /// <summary>
    /// Anahtar daha önce yoksa kaydeder ve true döner; pencere içinde zaten varsa false döner (tekrar engelleme).
    /// </summary>
    Task<bool> TryAcquireAsync(string key, TimeSpan ttl, CancellationToken ct = default);
}

public sealed class RedisDedupStore(IConnectionMultiplexer mux) : IDedupStore
{
    public async Task<bool> TryAcquireAsync(string key, TimeSpan ttl, CancellationToken ct = default)
    {
        var db = mux.GetDatabase();
        // [ÖĞREN] SET NX EX atomik bir Redis komutudur: aynı anda iki iş parçacığı gelse bile
        // yalnızca biri true alır; böylece yarış durumu (race condition) oluşmaz.
        return await db.StringSetAsync(key, "1", ttl, When.NotExists);
    }
}

public sealed class InMemoryDedupStore : IDedupStore
{
    private readonly ConcurrentDictionary<string, DateTimeOffset> _entries = new();

    public Task<bool> TryAcquireAsync(string key, TimeSpan ttl, CancellationToken ct = default)
    {
        var now = DateTimeOffset.UtcNow;
        if (_entries.TryGetValue(key, out var expiresAt) && expiresAt > now)
        {
            return Task.FromResult(false);
        }
        _entries[key] = now.Add(ttl);
        return Task.FromResult(true);
    }
}
