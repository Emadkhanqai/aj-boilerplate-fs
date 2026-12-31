namespace AjBoilerplate.Contracts.Versioning;

/// <summary>The release this API was built from.</summary>
/// <param name="Version"><c>MAJOR.MINOR.PATCH</c> from the repository's <c>VERSION</c> file, or <c>dev</c> for a build
/// that is not a release build.</param>
/// <param name="Build">The CI run number that built the image; 0 for a build that is not a release build.</param>
/// <param name="Commit">The first 7 characters of the commit; <c>unknown</c> for a build that is not a release build.</param>
public sealed record ReleaseInfoResponse(string Version, int Build, string Commit);
