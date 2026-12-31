namespace AjBoilerplate.Api.Configuration;

/// <summary>
/// The release baked into the image: the Dockerfile's build arguments become <c>Release__Version</c>,
/// <c>Release__Build</c> and <c>Release__Commit</c>. The defaults describe a build nobody released (a developer's
/// machine, a test host), so such a build can never be mistaken for a version.
/// </summary>
public sealed class ReleaseOptions
{
    public const string SectionName = "Release";

    public string Version { get; init; } = "dev";

    public int Build { get; init; }

    public string Commit { get; init; } = "unknown";
}
