# Release limits

The standalone desktop inspector is outside the root package and has no qualified release workflow. The retired private pipe fixture has no replacement package. Do not run release workflows until the product, package contents and target acceptance have independent review. Cargo publication remains disabled.

The retained [candidate helper](../dev/release.py) requires matching versioned notes, a clean revision and at least one binary. The [release tests](../dev/test-release.py) exercise disposable fixtures. A passing fixture cannot qualify Komori for release.

Before proposing a release, review the complete Linux application and runtime dependencies, WebKitGTK updates, target build, observed KDE behavior, installation and cleanup. Recheck the [candidate workflow](../.github/workflows/release.yml) and [publication controls](../.github/workflows/publish.yml). Verify source identity and checksums on the same reviewed commit. Tags, publication, enabling publication or changing credentials each need separate authorization.
