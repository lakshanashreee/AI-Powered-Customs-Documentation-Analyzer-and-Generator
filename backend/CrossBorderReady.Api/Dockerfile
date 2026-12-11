FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src

COPY CrossBorderReady.Api.csproj ./
RUN dotnet restore

COPY . ./
RUN dotnet publish CrossBorderReady.Api.csproj -c Release -o /app/publish /p:UseAppHost=false

FROM mcr.microsoft.com/dotnet/aspnet:10.0 AS runtime
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /app/data

COPY --from=build /app/publish ./

ENV ASPNETCORE_URLS=http://+:5000 \
    CROSSBORDER_DB_PATH=/app/data/crossborder.db

EXPOSE 5000

ENTRYPOINT ["dotnet", "CrossBorderEngine.dll"]
