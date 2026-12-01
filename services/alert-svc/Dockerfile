# ==============================================================================
# KALKAN — alert-svc (C# / .NET 8 + EF Core + Outbox + Redis Dedup + SignalR)
# ==============================================================================
FROM mcr.microsoft.com/dotnet/sdk:8.0 AS builder
WORKDIR /workspace

COPY contracts/proto ./contracts/proto
COPY services/alert-svc ./services/alert-svc

WORKDIR /workspace/services/alert-svc
RUN dotnet restore AlertSvc.sln
RUN dotnet publish src/AlertSvc/AlertSvc.csproj -c Release -o /app/publish --no-restore

FROM mcr.microsoft.com/dotnet/aspnet:8.0 AS runtime
WORKDIR /app
COPY --from=builder /app/publish .

ENV ASPNETCORE_URLS="http://+:8083"
EXPOSE 8083

ENTRYPOINT ["dotnet", "AlertSvc.dll"]
