using AjBoilerplate.Api.Configuration;
using AjBoilerplate.Api.Identity;
using AjBoilerplate.Contracts.Versioning;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.Extensions.Options;

namespace AjBoilerplate.Api.Controllers;

/// <summary>
/// Which release of the API is answering. It needs a signed-in caller: telling anonymous callers the exact build is a
/// gift to someone matching it against known defects. Deployment tooling reads the image digest instead.
/// </summary>
[ApiController]
[Authorize(Policy = Policies.ReadAccess)]
[Route("api/v1/version")]
[Produces("application/json")]
public sealed class VersionController : ControllerBase
{
    private readonly ReleaseOptions _release;

    public VersionController(IOptions<ReleaseOptions> release) => _release = release.Value;

    /// <summary>The version, build number and commit this API was built from.</summary>
    [HttpGet]
    [ProducesResponseType(typeof(ReleaseInfoResponse), StatusCodes.Status200OK)]
    [ProducesResponseType(StatusCodes.Status401Unauthorized)]
    public IActionResult Get() => Ok(new ReleaseInfoResponse(_release.Version, _release.Build, _release.Commit));
}
