# Packages

Put one `.deb` per package version here, named
`<Package>_<Version>_<Architecture>.deb`, and push.

Each package's control file needs these fields:

```debcontrol
Package: com.iiAXun.tweak
Name: Example Tweak
Version: 1.0.0
Architecture: iphoneos-arm64
Description: A short description.
Maintainer: iiAXun <iiAXun5026@users.noreply.github.com>
Author: iiAXun
Section: Tweaks
```

`Section` is the package's category (Tweaks, Applications, Utilities,
Themes…); the index refuses a package without it. `Depiction`,
`SileoDepiction` and `Icon` may point into `depictions/<package id>/`.
Rootless packages are `iphoneos-arm64`, roothide ones `iphoneos-arm64e`.
