using System.Net;
using AjBoilerplate.Application.Identity;
using AjBoilerplate.Contracts.Versioning;
using AjBoilerplate.IntegrationTests.Support;

namespace AjBoilerplate.IntegrationTests.Api;

/// <summary>
/// <c>GET /api/v1/version</c>. The configuration keys set here are the ones <c>src/backend/Dockerfile</c> bakes in as
/// environment variables, so a renamed key fails here instead of making every deployed API report itself as "dev".
/// </summary>
[Collection(DatabaseCollection.Name)]
public sealed class VersionApiTests
{
    private readonly ApiFactory _factory;

    public VersionApiTests(SqlServerFixture fixture) => _factory = fixture.Api;

    [Fact]
    public async Task An_anonymous_caller_is_refused()
    {
        var response = await _factory.CreateClient().GetAsync("/api/v1/version", CancellationToken.None);

        Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
    }

    [Fact]
    public async Task A_signed_in_caller_reads_the_release_baked_into_the_image()
    {
        using var released = _factory.WithWebHostBuilder(b => b
            .UseSetting("Release:Version", "1.4.2")
            .UseSetting("Release:Build", "418")
            .UseSetting("Release:Commit", "abc1234"));

        var response = await released.CreateClientAsRole(ApplicationRoles.Viewer, "oid-version")
            .GetAsync("/api/v1/version", CancellationToken.None);

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Equal(new ReleaseInfoResponse("1.4.2", 418, "abc1234"), await response.Content.ReadEnvelopeAsync<ReleaseInfoResponse>());
    }

    [Fact]
    public async Task A_build_nobody_released_says_so()
    {
        var response = await _factory.CreateClientAs(ApplicationRoles.Viewer, "oid-version")
            .GetAsync("/api/v1/version", CancellationToken.None);

        Assert.Equal(new ReleaseInfoResponse("dev", 0, "unknown"), await response.Content.ReadEnvelopeAsync<ReleaseInfoResponse>());
    }
}
