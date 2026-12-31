# Multi-stage build for AjBoilerplate.Api. The API csproj's ProjectReferences (Application/
# Infrastructure/Contracts) resolve via relative paths, so a full source COPY before publish is
# required.
FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src
COPY . .
RUN dotnet publish src/AjBoilerplate.Api/AjBoilerplate.Api.csproj -c Release -o /app/publish

# dotnet-ef, kept only in this stage — used by the `migrate` compose service (target: build) to
# apply EF Core migrations against the Dockerized database before `api` starts. Not shipped in
# `runtime`: production migrations are a controlled release step, never an app-startup side effect.
RUN dotnet tool install --global dotnet-ef --version 10.*
ENV PATH="$PATH:/root/.dotnet/tools"

FROM mcr.microsoft.com/dotnet/aspnet:10.0 AS runtime
WORKDIR /app

# Run as the non-root user the aspnet image already ships.
USER $APP_UID

COPY --from=build /app/publish .

# The release this image is (GET /api/v1/version and the start-up log). Pass all three when building a release image;
# without them the image says it is a `dev` build. See docs/ci-gate-and-releases.md. Declared after the COPY so that a
# new build number does not invalidate the layers above.
ARG RELEASE_VERSION=dev
ARG RELEASE_BUILD=0
ARG RELEASE_COMMIT=unknown
ENV Release__Version=$RELEASE_VERSION \
    Release__Build=$RELEASE_BUILD \
    Release__Commit=$RELEASE_COMMIT
LABEL org.opencontainers.image.version=$RELEASE_VERSION \
      org.opencontainers.image.revision=$RELEASE_COMMIT

ENV ASPNETCORE_URLS=http://+:8080
EXPOSE 8080
ENTRYPOINT ["dotnet", "AjBoilerplate.Api.dll"]
