# Local Runtime Progress

## 2026-10-22 — Selection integration compilation correction

- Read the attached warm release compiler receipt and inspected inline construction, text-run original ranges, fragment merging, query reverse mapping, and upstream display-contents/control mapping. Confirmed the 11 errors are missing builder stack methods, an unimported UTF-32 type, the wrong pointer-identity primitive, and three query zero constructors.
- Repaired only selection/layout integration: restored real `display: contents` style-stack push/pop behavior, imported `Utf32CodeUnits`, used the existing `ArcRefCell::ptr_eq`, and replaced the three query `Au::zero()` calls with `Au::new(0)`.
- Corrected control insertion to map `(new_characters, new_characters)`. Original IFC coordinates include controls; node-local DOM offsets are derived from each text run's recorded original range. Added a builder regression for neighboring endpoints around bidi controls/object replacements, collapsed whitespace, case expansion, and Unicode scalar counts.
- Validation: 10 standalone tests passed; substituting the old zero-original-length mapping fails the new regression. Harness uses production Unicode/map/cell code plus the actual builder method/test projected onto relevant fields, omitting heap-accounting derives. Locked metadata resolves layout/script. Combined release type-check attempted offline but blocked before compilation by uncached `accesskit v0.24.0`; shell proxy is unreachable and GitHub CLI authentication unavailable. No new compiler errors established; warm joint type-check/test commands are recorded in `native-document-selection.md`.
- No Servo script implementation, Python bridge, egui, file opening, or resource policy changed. NO CARRIER invariants preserved; no resource paths, permissions, or transport allowances added.

## 2026-10-22 — Warm Debian build lockfile recovery

- Investigated the warm worktree update failure from `731391d91` to `0abc05422`: Git refused the fast-forward because the restored snapshot contained local changes to `Cargo.lock`.
- Updated `.github/workflows/warm_debian_rebuild.yml` to detect lockfile drift against the snapshot's `HEAD` and restore only `Cargo.lock` in the index and worktree before source update, including when the requested commit is unchanged. A clean lockfile is left untouched so its timestamp survives.
- Kept fast-forward-only updates and preserved unrelated source timestamps, Cargo target artifacts, and repo-local warm state. Other source modifications still receive Git's normal merge protection.
- Validation: isolated Git fixtures exercise dirty and staged lockfiles, unchanged requested commits, clean lockfile timestamps, and unchanged source timestamps. The full Debian build remains deferred to GitHub Actions.
- No Servo crates, runtime resource paths, or resource authorization behavior changed.


## 2026-06-18 — Manual build smoke de-duplication

- Updated `.github/workflows/local-runtime-devcontainer-smoke.yml` so `push` and `pull_request` events still run the existing cheap `smoke` job for bootstrap, metadata, `servo-net`, and build-help checks only.
- Manual `workflow_dispatch` runs now skip the separate `smoke` job and run only the selected manual Linux build job, so artifact, debug, and release build attempts no longer repeat a separate queue/bootstrap cycle before building.
- Removed the manual Linux debug build's dependency on `smoke`; the build job keeps its own checkout, target-directory preparation, bootstrap, build, package, artifact upload, release upload, size diagnostics, symbol split, and Git safe-directory handling unchanged.
- No Servo Rust crates/modules or local-runtime runtime code were touched; no runtime resource paths were loaded, logged, or denied by this CI-only workflow scheduling change.


## 2026-06-18 — Devcontainer ZIP timestamp packaging fix

- The latest manual Linux debug build reached the packaging/artifact stage after the existing build and package work had already progressed.
- The failure was caused by Python `zipfile` refusing extracted package entries with timestamps before 1980 (`ValueError: ZIP does not support timestamps before 1980`), not by Servo compilation or Rust code.
- Updated `.github/workflows/local-runtime-devcontainer-smoke.yml` so both stripped-runtime and debug-symbol ZIP writers use `strict_timestamps=False`, allowing Python to clamp ZIP metadata safely for pre-1980 extracted files while preserving the two intended downloadable ZIP outputs.
- The ZIP archive names are now generated as sorted, package-relative POSIX paths, keeping archive entries simple and deterministic across the extracted runtime and symbol trees.
- No Servo Rust crates/modules or local-runtime runtime code were touched; no runtime resource paths were loaded, logged, or denied by this CI-only packaging fix.


## 2026-06-18 — Devcontainer debug package ELF-tool fallback

- The manual Linux debug build itself succeeded with the existing `./mach build --debug` command, and the follow-up package diagnostics showed the original debug package was about 530M.
- The largest-file inventory showed the package is dominated by the debug `runtime/servo/servoshell` binary, reported at 2038099592 bytes before stripping.
- The previous diagnostic/package-splitting run failed after the successful build only because the Servo devcontainer did not have the `file` command installed, so ELF detection stopped at `file: command not found`.
- Updated `.github/workflows/local-runtime-devcontainer-smoke.yml` so ELF detection uses `readelf -h` or `llvm-readelf -h`, and debug extraction/stripping uses whichever of `objcopy`/`llvm-objcopy` and `strip`/`llvm-strip` is available at runtime. The workflow now prints the selected tools and avoids depending on `file` while keeping the stripped runtime ZIP, debug-symbol ZIP, size diagnostics, and GitHub Release safe-directory fix.
- No Servo Rust crates/modules or local-runtime runtime code were touched; no runtime resource paths were loaded, logged, or denied by this CI-only packaging fix.

## 2026-06-18 — Devcontainer debug package split and release diagnostics

- Updated `.github/workflows/local-runtime-devcontainer-smoke.yml` inside the manual-only `linux-debug-build` packaging/release path while keeping the successful `./mach build --debug` and `./mach package --debug` flow intact.
- The debug package is now extracted into a temporary runtime tree, inspected, and split into a smaller stripped runtime ZIP plus a separate debug-symbol ZIP instead of throwing symbols away.
- Added size diagnostics before and after stripping, including original tarball size, largest-file inventories, ELF identification, section summaries for the largest ELF files, stripped runtime tree size, debug-symbol tree size, and processed ELF count, so future runs explain what is taking space.
- The workflow now uploads both `release/servo-linux-debug-runtime-stripped.zip` and `release/servo-linux-debug-symbols.zip` as Actions artifacts and to the stable `latest-local-runtime-devcontainer-linux-debug` release tag.
- Added `git config --global --add safe.directory "$GITHUB_WORKSPACE"` before `gh release ...` commands to fix the GitHub Release upload safe-directory failure observed in the container job.
- No Servo Rust crates/modules or local-runtime runtime code were touched; no runtime resource paths were loaded, logged, or denied by this CI-only packaging/release change.

## 2026-06-17 — Devcontainer release upload GitHub CLI fix

- Updated `.github/workflows/local-runtime-devcontainer-smoke.yml` to install the GitHub CLI inside the Servo devcontainer before the manual `linux-debug-build` release upload step runs.
- The failed command was in the release-publishing path after the build/package/artifact path, because GitHub Actions container-job `run` steps execute inside `ghcr.io/servo/servo/devcontainer-ubuntu:latest`, where `gh` is not guaranteed to be present even when it is available on the host runner.
- Kept the existing build, packaging, artifact upload, stable release tag, `contents: write` permission, and `GH_TOKEN: ${{ github.token }}` release-step authentication unchanged.
- No Servo crates/modules or local-runtime Rust code were touched; no runtime resource paths were loaded, logged, or denied by this CI-only fix.



## 2026-06-17 — Manual Linux debug build workflow gate

- Extended `.github/workflows/local-runtime-devcontainer-smoke.yml` with a Linux-only `linux-debug-build` job that runs in `ghcr.io/servo/servo/devcontainer-ubuntu:latest` only for `workflow_dispatch` and only after the existing `smoke` bootstrap/metadata/servo-net check job succeeds.
- The exact build command is `./mach build --debug`, chosen from `./mach build --help`, where Servo documents `--dev`, `--debug`, and `-d` as development-mode build aliases.
- This is a full Linux debug/development Servo build, not a partial crate or package check. It is kept manual-only to avoid spending push/PR CI time on documentation or small scouting commits.
- Passing this job proves that the current checkout can bootstrap in the published Servo devcontainer image and complete a Linux debug Servo build after the smoke checks, including `cargo check -p servo-net --locked`, pass.
- Passing this job does not prove local-runtime policy behavior, package-scoped asset loading, denied remote schemes, runtime rendering correctness, macOS/Windows support, ARM support, release/profile builds, or test-suite pass status.
- No Servo Rust crates/modules or local-runtime Rust code were touched; no resource paths were loaded, logged, or denied by this workflow-only change.


## 2026-06-17 — Devcontainer CI shell selection fix

- Updated `.github/workflows/local-runtime-devcontainer-smoke.yml` to set the GitHub Actions default run shell to `bash` for the smoke workflow while leaving the job steps and Servo/local-runtime code unchanged.
- The previous smoke failure occurred before Servo bootstrap: GitHub Actions invoked a `/bin/sh`-compatible shell in the container, and `/bin/sh` rejected the runner's `-o pipefail` option with `set: Illegal option -o pipefail`.
- No Servo crates/modules were touched, and no runtime resource paths were loaded, logged, or denied by this CI-only fix.


## 2026-06-17 — Net resource-thread request logging

- Inspected `components/net/resource_thread.rs` as the central `CoreResourceManager::fetch` seam where `RequestBuilder` becomes a concrete Fetch `Request` before dispatch into the existing fetch/http/protocol machinery.
- Touched `components/net/resource_thread.rs` to add a `[local-runtime resource-request]` log before changing or denying behavior.
- The log currently captures destination, requested/current URL, referrer-derived base/initiator when present, inferred package for `asset://` and `bundle://`, the Servo module, provisional decision, final URL, MIME placeholder, and reason.
- Discovered that this seam is after callers have already resolved the current URL; it does not yet expose the original unresolved attribute text (`./styles.css`) or stylesheet-vs-document base distinction. Those must be carried earlier from script/style loaders in a later pass.
- No resource is denied by this change. Remote/file/store schemes are explicitly logged as still taking the legacy path rather than being hidden behind an implicit fetch failure.
- Open question: where to attach the host-owned ResourceProvider so `asset://` and `bundle://` are handled before existing protocol/http dispatch while preserving response MIME and final URL identity.

## 2026-06-17 — Devcontainer CI smoke workflow

- Added `.github/workflows/local-runtime-devcontainer-smoke.yml` as a minimal GitHub Actions smoke job for local-runtime follow-up work.
- The workflow runs inside Servo's published devcontainer image, `ghcr.io/servo/servo/devcontainer-ubuntu:latest`, and mirrors the key devcontainer environment variables from `.devcontainer/devcontainer.json`: `CC=clang`, `CXX=clang++`, `CARGO_TARGET_DIR=/var/servo-cargo-target`, and `UV_PROJECT_ENVIRONMENT=.devcontainer-venv`.
- The job proves that a checkout can enter the same published container family used by the devcontainer, run `./mach bootstrap --yes`, record the compiler/Rust/Python/uv toolchain versions, resolve Cargo workspace metadata with `cargo metadata --format-version 1 --locked --no-deps`, and print `./mach build --help` without attempting a full Servo build.
- No runtime resource paths are loaded or denied by this workflow; it is intentionally only a repeatable environment and toolchain smoke check before deeper package-scoped loader work.
- If this smoke job passes, the next build command to try in CI is `./mach build --dev` as a separate follow-up job or manually-dispatched workflow step, not as part of this first smoke gate.


## 2026-06-17 — Devcontainer debug build release capture

- Updated `.github/workflows/local-runtime-devcontainer-smoke.yml` so the manual `linux-debug-build` job packages the completed `./mach build --debug` output, wraps the package as `release/servo-linux-debug.zip`, uploads it as an Actions artifact, and publishes/clobbers it on a stable GitHub Release tag named `latest-local-runtime-devcontainer-linux-debug`.
- Added workflow `contents: write` permission so the existing `github.token` can create or update the Release from the successful manual build.
- Kept the existing workflow triggers, smoke job, devcontainer image, debug build command, and build environment unchanged.
- No Servo crates/modules or local-runtime Rust code were touched; no runtime resource paths were loaded, logged, or denied by this CI-only release capture change.

## 2026-06-18 — Debian 12 manual Linux artifact target and GLIBC floor reporting

- The known-good Ubuntu/devcontainer manual debug-symbol-split build is size-successful: it produces the stripped runtime ZIP and debug-symbol ZIP, with `servo-linux-debug-runtime-stripped.zip` observed at about 109 MB compressed and about 454 MB unpacked.
- That Ubuntu/devcontainer artifact is not a Debian 12/bookworm keeper artifact because its packaged `servoshell` requires `GLIBC_2.38`, while Debian 12/bookworm provides glibc 2.36.
- Debian 12/bookworm is now the compatibility target for keeper Linux artifacts so the Linux runtime can be built against the Debian 12 glibc floor instead of inheriting Ubuntu 24.04's newer floor.
- Linux artifacts inherit the glibc floor of the build container; building in `debian:12` is therefore the manual path for artifacts intended to run on Debian 12/glibc 2.36 systems.
- Updated `.github/workflows/local-runtime-devcontainer-smoke.yml` so `workflow_dispatch` exposes a `build_kind` choice and only the selected full build runs; push and pull_request still run only the cheap smoke job.
- Manual artifact builds no longer repeat or wait on the smoke job before building; each manual build path performs its own checkout, bootstrap, build, package, artifact upload, and release upload.
- The workflow now reports the highest required `GLIBC_X.Y` symbol version found in the packaged `servoshell` and summarizes whether that floor should run on Debian 12/glibc 2.36.
- The Ubuntu/devcontainer build only reports a too-new GLIBC floor, while the Debian 12 build fails clearly if its produced artifact still requires newer than `GLIBC_2.36`.
- No Servo Rust crates/modules or local-runtime runtime code were touched; no runtime resource paths were loaded, logged, or denied by this CI-only artifact compatibility change.

## 2026-06-18 — Debian 12 pre-bootstrap uv preflight

- The manual Debian 12 debug symbol-split build failed before Servo bootstrap because `./mach` re-execs through `uv run --frozen ...`, and the plain `debian:12` container did not provide `uv`.
- Inspected Servo's actual prerequisites before changing the Debian path: `.devcontainer/devcontainer.json`, `.devcontainer/Ubuntu.Dockerfile`, `./mach`, `python/servo/platform/linux.py`, `python/servo/platform/linux_packages/apt/*.txt`, and the existing Linux/local-runtime workflows.
- Added `ci/local-runtime/debian12-preflight.sh` for the Debian 12 manual build only. The script prints OS/kernel/user/glibc context, provides `uv` before any `./mach ...` command, and verifies the pre-mach commands plus local-runtime packaging/ABI/release tooling before long build steps begin.
- Replaced the Debian job's broad hand-written bootstrap package block with the focused preflight script. Servo's full Linux build dependency set remains owned by `./mach bootstrap` and `python/servo/platform/linux_packages/apt/*.txt`, rather than being duplicated as a guessed Debian package list in the workflow.
- Future missing-tool failures for this Debian manual build should now happen in preflight with a clear missing-command message before bootstrap, build, package, or artifact-splitting work runs.
- No Servo Rust crates/modules or local-runtime runtime code were touched; no runtime resource paths were loaded, logged, or denied by this CI-only preflight fix.

## 2026-06-18 — Debian 12 Rust toolchain preflight

- The Debian 12 manual build advanced past the missing-`uv` failure, then Servo bootstrap failed while installing `cargo-nextest` because `rustup`, `rustc`, and `cargo` were not available in the plain `debian:12` container.
- Updated the Debian 12 preflight to provide the Rust toolchain from Servo's own sources of truth: `.devcontainer/Ubuntu.Dockerfile` installs rustup under `/usr/local` with the pinned `rust-toolchain.toml` channel and components, and `python/servo/platform/base.py` expects `rustup`/`cargo` before it can install `cargo-nextest`, `taplo-cli`, `cargo-deny`, and `support/crown` during `./mach bootstrap --yes`.
- The preflight now verifies `rustup`, `rustc`, and `cargo` before returning success, and writes `/usr/local/cargo/bin` to `GITHUB_PATH` so subsequent Debian workflow steps can find the toolchain before long build/package steps begin.

## 2026-06-18 — Separate Debian 12 build-room image workflow

- The manual Debian 12 debug symbol-split path successfully produced a Debian-compatible Servo artifact: highest required GLIBC symbol reported as `GLIBC_2.35`, which is compatible with Debian 12/bookworm's glibc 2.36.
- That successful run reported a stripped runtime tree of about 458M, a debug-symbol tree of about 1.6G, and 1 processed ELF file.
- The current artifact workflow still has separate Release-upload ceremony problems; this change deliberately does not modify that artifact workflow or its manual build menu behavior.
- Added a separate reusable Debian 12/bookworm build-room image definition under `ci/local-runtime/debian12-build-image/` for GHCR publishing. The image contains Debian/Servo build prerequisites, `uv`, Rust bootstrap tooling, and packaging/ELF inspection tools, but not Servo source, `/var/servo-cargo-target` output, compiled Servo artifacts, artifact archives, debug symbols, or release-upload logic.
- Added a new manual-only `Local Runtime Debian 12 Build Image` workflow that builds, verifies, and pushes `ghcr.io/${{ github.repository_owner }}/servo-debian12-build:bookworm` and `:latest` without building Servo.
- Future work can switch the Debian 12 artifact build job to use this image after the image workflow is proven, keeping this change as an amputation/separation step rather than a behavior change to current artifact builds.
- No Servo Rust crates/modules or local-runtime runtime code were touched; no runtime resource paths were loaded, logged, or denied by this CI/image-only separation.

## 2026-06-18 — Debian 12 build-room image as default artifact path

- Updated `.github/workflows/local-runtime-devcontainer-smoke.yml` so the manual Debian 12 debug symbol-split artifact job now runs in `ghcr.io/thesepeoplearenotyourfriends/servo-debian12-build:bookworm` instead of starting from plain `debian:12`.
- Removed the Debian-only preflight/package-install bootstrap step from the artifact job because the reusable build-room image now carries the Debian/Servo build prerequisites; the job keeps a small image verification step that prints `/etc/os-release`, glibc, `uv`, Clang, Python, Rust, GitHub CLI, and ELF tooling versions before any full build begins.
- Made `debian12-debug-symbol-split` the default `workflow_dispatch` build kind because the proven Debian 12 path produced a `GLIBC_2.35` Servo debug artifact that is compatible with Debian 12/bookworm glibc 2.36 and newer glibc systems.
- Kept the Ubuntu/devcontainer debug symbol-split path as an explicit fallback/proof/comparison option rather than the default artifact path.
- Confirmed the workflow shape keeps push and pull_request on the cheap smoke job only, while manual full build jobs are selected independently and do not repeat or depend on the smoke job first.
- Kept the Debian 12 runtime and debug-symbol ZIP outputs named separately as `servo-linux-debian12-debug-runtime-stripped.zip` and `servo-linux-debian12-debug-symbols.zip`, with GNU debug link handling, compressed size reporting, tree size reporting, and largest-file inventories.
- Extended Debian 12 ABI reporting to include highest required `GLIBC_*`, `GLIBCXX_*`, and `CXXABI_*` symbols where present, plus `ldd` missing-library reporting; the Debian path fails clearly if `servoshell` requires newer than `GLIBC_2.36` or if `ldd` reports `not found`.
- Made Release upload more robust by changing release steps to `cd "$GITHUB_WORKSPACE"`, mark the workspace as a safe Git directory, and pass `--repo "$GITHUB_REPOSITORY"` to `gh release` commands before uploading to the Debian-specific `latest-local-runtime-debian12-linux-debug` tag.
- Uploading GitHub Actions artifacts still happens before Release upload, so a Release ceremony failure should not hide a successful build/package result.
- The Debian 12 artifact path remains full-build manual-only and does not bake Servo source, compiled output, release archives, debug symbols, or upload logic into the build-room image.
- No Servo Rust crates/modules or local-runtime runtime code were touched; no runtime resource paths were loaded, logged, or denied by this CI-only artifact workflow update.

## 2026-06-18 — Retire plain Debian 12 preflight from live CI

- PR #18 produced an inherited Servo Linux artifact that was locally tested.
- The tested `servoshell` emitted `[local-runtime resource-request]` entries for Document, Image, and Script fetches.
- This confirms the first instrumented Servo runtime seam is alive.
- The old Debian plain-base preflight script has been retired from live CI and preserved as recovery documentation in `docs/local-runtime/debian12-plain-base-preflight-recovery.md`.
- Next agenda: build a “reusable remote test bench” that consumes an already-built runtime arena and runs experiments without rebuilding Servo.

## 2026-06-18 — Local-runtime CI release housekeeping

- Audited local-runtime workflow/script references for the retired `ci/local-runtime/debian12-preflight.sh` path; no active workflow or script references remain, and the live script is absent.
- Preserved the old plain-`debian:12` preflight knowledge as recovery-only documentation in `docs/local-runtime/debian12-plain-base-preflight-recovery.md` for use if the Debian 12 build-room image has to be reconstructed.
- Consolidated local-runtime GitHub Release upload ceremony into `ci/local-runtime/upload-release-assets.sh`, which enters `GITHUB_WORKSPACE`, marks it as a safe Git directory, and passes `--repo "${GITHUB_REPOSITORY}"` to `gh release view`, `gh release create`, and `gh release upload`.
- Kept artifact names, packaging behavior, Servo runtime behavior, and local-runtime resource logging behavior unchanged.
- Next agenda remains the reusable remote test bench that consumes an already-built runtime arena and runs experiments without rebuilding Servo.

## 2026-06-18 — Manual checked-release Linux probe artifact workflow

- Inherited Main has been made manual-only to avoid accidental full upstream matrix runs, and local-runtime probe artifacts should not invoke that inherited Main workflow.
- Added `.github/workflows/local-runtime-linux-probe-artifact.yml` as a manual-only workflow that calls the existing reusable Linux workflow directly with the `checked-release` profile and with WPT, Bencher, coverage, C API, libservo, unit-test, and devtools-test jobs disabled.
- The local-runtime probe artifact path now uses the existing Linux checked-release package path directly: `./mach build --use-crown --locked --profile checked-release`, `./mach package --profile checked-release`, and the uploaded `checked-release-binary-linux` artifact from `target/checked-release/servo-tech-demo.tar.gz`, without invoking Main.
- The publish job downloads `checked-release-binary-linux`, republishes it as `servo-linux-local-runtime-probe.tar.gz`, and uploads it through `ci/local-runtime/upload-release-assets.sh` to the stable `latest-local-runtime-probe-linux` Release for explicit Codex/runtime arena probe tasks.
- Debug Debian symbol-split artifacts remain manual rescue/debug/ABI artifacts, not the default Codex arena runtime.
- This is a CI/workflow-only change: no Servo runtime code, network/resource loader code, or `components/net/resource_thread.rs` was touched; no local package resource paths were loaded, logged, or denied.
- Next agenda remains Codex-friendly runtime probing using the probe artifact on explicit request.

## 2026-06-19 — Remote HTTP(S) request denial gate

- Inspected `components/net/resource_thread.rs` at the existing `CoreResourceManager::fetch` local-runtime logging seam before the request enters the legacy fetch/http/protocol machinery.
- Touched `components/net/resource_thread.rs` to add the first real local-runtime policy gate for resolved `http://` and `https://` final URLs only.
- Remote HTTP(S) fetches now still emit the existing `[local-runtime resource-request]` block, but the decision is `denied`, the reason is `RemoteSchemeDeniedByLocalRuntime`, and `deny_kind` is `RequestDenied`.
- Denied HTTP(S) requests are completed through Servo's existing network-error response callbacks instead of panicking, crashing the page, or attempting the actual network load.
- Left `file://` behavior unchanged in this pass, including legacy-path logging and existing local file document/resource handling.
- Still reaches old network/resource assumptions: `file://`, `ws://`, `wss://`, `ftp://`, `store://`, `asset://`, and `bundle://` are not yet enforced by this gate.
- Open question: whether a dedicated local-runtime `NetworkError`/denial kind should replace the temporary `ResourceLoadError("RemoteSchemeDeniedByLocalRuntime")` representation once error taxonomy is formalized across callers.

## 2026-06-19 — `asset://` package loading v0

- Inspected and touched `components/net/resource_thread.rs`, the current late Fetch request seam immediately after `RequestBuilder::build()` and before legacy protocol/http dispatch.
- Added environment-gated package mode using `SERVORENA_PACKAGE_ID` and `SERVORENA_PACKAGE_ROOT`; when both are present, resolved `asset://` URLs are treated as first-milestone package assets.
- Implemented `asset://{package}/...` host checks, path segment normalization, traversal/root escape denial, filesystem mapping under the configured package root, extension-based MIME assignment for `.html`, `.css`, `.js`, `.png`, and `.woff2`, and byte delivery through Servo's existing `FetchTaskTarget` response/chunk/eof path.
- Logged allowed package assets with `decision: package-asset`, `reason: PackageAssetAllowed`, MIME, and the canonical `local_path` used for the package file.
- Denied, in package mode, remote `http://`, `https://`, `ws://`, and `wss://`, `file://`, `store://`, wrong-package `asset://`, missing package files, package root canonicalization failures, I/O failures, and traversal/root escape attempts before legacy fetch/protocol handling.
- Existing `file://` local development behavior remains outside package mode because the new `file://` denial only applies when both package environment variables are present.
- Still reaches old assumptions: the provider boundary is still late in `components/net/resource_thread.rs`, does not yet preserve original unresolved attribute text, and `ftp://`, `bundle://`, `data:`, and `blob:` need follow-up classification at this seam or earlier provider seams.

## 2026-06-19 — encoded `asset://` traversal denial

- Inspected `components/net/resource_thread.rs` package-mode `asset://` authorization after encoded traversal-shaped URLs were observed reaching the loader as normalized package-local assets.
- Added a pre-segment raw-path traversal guard that rejects raw `..` segments, percent-encoded dot-dot segments, and single-percent-decoded paths that introduce separators plus `..` before filesystem mapping.
- Preserved the existing canonical package-root containment check so allowed assets still resolve through the configured `SERVORENA_PACKAGE_ROOT` and symlink/root escapes remain denied.
- Denied encoded traversal attempts now log `decision: denied`, `reason: PackagePathTraversalDenied`, `deny_kind: RequestDenied`, and `local_path: none` from the package-mode seam.
- Open question: this seam can inspect `ServoUrl::path()` after Servo URL parsing, but a future earlier ResourceProvider boundary should carry the exact author-supplied request string so pre-parser policy checks do not rely on URL crate serialization behavior.

## 2026-06-19 — Raw URL laundering fixture and early parse/join logging

Commit range: pending.

Inspected:

- `components/url/lib.rs::ServoUrl::parse_with_base`, `ServoUrl::parse`, and `ServoUrl::join`.
- `components/script/dom/document/document.rs::Document::encoding_parse_a_url`, which calls the URL parser directly with document base URL and encoding override.
- `components/script/script_module.rs::ModuleTree::resolve_url_like_module_specifier`, which routes URL-like static and dynamic module specifiers through `ServoUrl::parse_with_base` or `ServoUrl::parse`.
- The existing late package gate in `components/net/resource_thread.rs::local_runtime_path_has_traversal`.

Findings:

- A fixture now pins the laundering concern: joining `./%2e%2e/secret.txt` against `asset://com.example.app/app/index.html` serializes as `asset://com.example.app/secret.txt`, so a late gate that only sees `url.path()` no longer sees a `..` segment.
- Normal percent encoding remains allowed by the raw-text classifier, e.g. `%20` for spaces and `%7B...%7D` in a filename.
- Suspicious raw path-boundary encodings are classified before URL normalization: encoded dot, slash, backslash, NUL, and a second percent layer immediately before those bytes.

Touched crates/modules:

- `components/url`: added raw URL obfuscation classification, early log entries in `ServoUrl::parse`, `ServoUrl::parse_with_base`, and `ServoUrl::join`, and package-mode denial before URL normalization.
- `components/url/tests`: added fixtures for ordinary percent encoding, suspicious raw path-boundary encodings, the exact join normalization behavior, and package-mode denial.

Logged successfully:

- Raw suspicious input passing through `ServoUrl::parse`, `ServoUrl::parse_with_base`, or `ServoUrl::join` emits `[local-runtime raw-url-request]` with requested text, base URL, module, decision, and reason.

Denied successfully:

- In package mode (`SERVORENA_PACKAGE_ID` and `SERVORENA_PACKAGE_ROOT` set), suspicious raw URL text is denied at parse/join time before the normalized URL can hide the original text.

Still reaches old assumptions:

- `Document::encoding_parse_a_url` still calls `url::Url::options().parse(...)` directly rather than `ServoUrl::parse_with_base`, but now uses the shared raw obfuscation classifier immediately before the encoding-aware parse.
- Some non-script resource callers use direct base `join(...)` and are covered by `ServoUrl::join`, but their higher-level destination labels are not yet represented in the raw log.

Open questions:

- Whether CSS URL parsing has any direct `url` crate paths that bypass `ServoUrl` and need equivalent raw-text fixtures.
- Whether package-mode parse denial should return a more specific local-runtime error once URL parsing is moved behind a real host `ResourceProvider` boundary.

## 2026-06-20 — CSS @import and nested CSS URL base handling

- Inspected `components/script/stylesheet_loader.rs` for linked stylesheet parsing and Stylo `StylesheetLoader::request_stylesheet` handling of CSS `@import` rules.
- Inspected `components/fonts/font_context.rs` for `@font-face` `src: url(...)` loads started from parsed stylesheets.
- Discovered that CSS `@import` URLs are already resolved by Stylo against the stylesheet parser `UrlExtraData`, then Servo calls `ElementStylesheetLoader::load_with_element` with `Destination::Style`, which reaches the existing net package wall in `components/net/resource_thread.rs`.
- Added local-runtime request logging at the `@import` loader handoff so nested stylesheet loads are visible before they enter fetch.
- Discovered that web-font URL values are resolved from stylesheet data, but the fetch request referrer/base context used the document URL. Updated stylesheet-initiated web-font fetches to use the parsed stylesheet URL as the request referrer/base context and added a local-runtime log entry with `destination: Font`, stylesheet base, and document initiator.
- CSS image `url(...)` loads still need a separate pass through the style/layout image-request path; this pass did not identify or modify that caller.

## 2026-06-20 — Milestone 2 execution-shape planning

- Inspected `docs/local-runtime/usual_suspects.md`, `docs/local-runtime/loader-map.md`, and `docs/local-runtime/resource-provider-plan.md` against the achieved first-milestone status and the 16-target classification table.
- Rewrote the Milestone 2 addendum in `docs/local-runtime/usual_suspects.md` so the target matrix is not treated as a strict top-to-bottom execution order.
- Identified the next useful slice as external modules/static imports/dynamic `import()` plus raw author-text/base/resolved-URL logging at module and document seams, with WebSocket handled separately and early because it has a distinct resource-thread path.
- Split follow-up work into package machinery to preserve/prove (`modules`, CSS graph, fonts, and maybe dedicated workers later) and browser machinery to gut/defer (`WebSocket`, EventSource, beacon, XHR, service workers, and URL media).
- No Servo runtime crates were touched in this pass.
- No new resource paths were loaded, logged, or denied; this remains a planning/documentation pass to choose the next focused probe family before changing behavior.

## 2026-06-20 — Slice A addendum 1 module evaluation provenance

Commit range: pending local instrumentation change.

Inspected:
- `components/script/script_module.rs` top-level module execution, URL-like module specifier resolution, dynamic-import hook entry, and `fetch_a_single_module_script` module-map lookup/start-fetch path.
- `components/script/module_loading.rs` dynamic import continuation, host imported-module loading, link, evaluate, fulfill, and reject paths.

Touched crates/modules:
- `components/script/script_module.rs`
- `components/script/module_loading.rs`

Resource/module paths discovered or clarified:
- Dynamic import enters SpiderMonkey's host hook in `host_import_module_dynamically`, then uses `host_load_imported_module` to resolve the author specifier against the referencing module's `ModuleScript::base_url`.
- Imported module fetches still converge on `fetch_a_single_module_script`, whose module map is keyed by `(ServoUrl, ModuleType)` and distinguishes absent, fetching, and loaded entries before either starting a fetch, attaching a waiter, or reusing a loaded module.
- Top-level external module execution warning provenance is available in `ModuleTree::execute_module`, immediately around `ModuleEvaluate` and `ThrowOnModuleEvaluationFailure(..., ThrowModuleErrorsSync)`.

Logged successfully by this source pass:
- `[local-runtime module-resolution]` for local-runtime-relevant specifier edges, preserving raw-author-text at `resolve_module_specifier` / `host_load_imported_module` and resolver-input at `resolve_url_like_module_specifier`.
- `[local-runtime module-map]` for `asset://` and `bundle://` module map state/action before fetch/reuse/waiter behavior.
- `[local-runtime module-evaluation]` for top-level module `ModuleEvaluate`, `ThrowOnModuleEvaluationFailure`, dynamic import host-load/link/evaluate/fulfilled/rejected stages.

Denied successfully:
- No policy changes in this pass. Existing package-wall denial behavior is intentionally unchanged.

Still reaches old network/resource assumptions:
- This pass only logs script-module provenance. Actual module bytes still flow through the existing fetch/resource-thread wall and package-mode policy seam.

Failed approaches and why they failed:
- Did not inspect or stringify pending JS exceptions for richer messages because that risks clearing, consuming, or otherwise changing exception behavior before Servo's normal reporting path.

Open questions for the next pass:
- Which exact module URL is associated with the observed `fail to evaluate module` warning when the updated runtime is run against Servorena's `module-dynamic-relative` fixture?
- Do duplicate `entry.js` resource-thread lines correspond to a true second start-fetch action, an attach-waiter state, a reuse-loaded state, or a subtly different `(URL, ModuleType)` key?

## 2026-06-20 — top-level-await module evaluation semantics

* Inspected the pinned SpiderMonkey dependency used by this checkout: `mozjs = 0.16.3` and `mozjs_sys = 140.11.0-1` from `Cargo.lock`.
* Verified the exact pinned header at `~/.cargo/registry/src/index.crates.io-1949cf8c6b5b557f/mozjs_sys-140.11.0-1/mozjs/js/public/Modules.h`:
  * `ModuleEvaluate` returns a bool for API-call success and writes either `undefined` or an evaluation Promise to `rval`; if already evaluated, it returns the evaluation Promise.
  * `ReportModuleErrorsAsync` reports module evaluation errors asynchronously when the evaluation Promise is rejected and is used for web content.
  * `ThrowModuleErrorsSync` throws by setting a pending exception and explicitly does not support modules that use top-level await.
  * `ThrowOnModuleEvaluationFailure` requires module evaluation to have completed before synchronous rethrow semantics are used.
* Inspected implementation in the same pinned source at `mozjs/js/src/builtin/ModuleObject.cpp`: `ThrowModuleErrorsSync` assumes the evaluation Promise is already fulfilled or rejected, while `ReportModuleErrorsAsync` attaches an async rejection handler.
* Touched `components/script/script_module.rs` only for runtime behavior: top-level external module execution now chooses `ReportModuleErrorsAsync` when SpiderMonkey returns a pending evaluation Promise, preserving `ThrowModuleErrorsSync` for settled ordinary module evaluation.
* Cleaned local-runtime module-evaluation instrumentation labels so `ModuleEvaluate`'s bool is logged as API-call success rather than semantic fulfillment.
* Added focused WPT coverage for an external module whose top-level await resolves and one whose top-level await rejects with an attributable `Error`.
* No package policy, URL routing, relative module resolution, dynamic import behavior, networking behavior, or duplicate-request behavior was intentionally changed.

## 2026-06-20 — Slice B URL provenance instrumentation

Commit range: pending local instrumentation change.

Inspected:
- `components/url/lib.rs` for `ServoUrl::parse`, `ServoUrl::parse_with_base`, and `ServoUrl::join` before URL normalization removes raw spelling.
- `components/script/dom/document/document.rs` for `Document::encoding_parse_a_url`, including its direct `url::Url::options().parse(...)` encoding-aware path.
- `components/script/dom/html/htmlscriptelement.rs` for external script `src` resolution against the active document base URL.
- `components/script/script_module.rs` and `components/script/module_loading.rs` for URL-like module specifier resolution and host static/dynamic module import loading.
- `components/net/resource_thread.rs` only as the existing late resource-policy logging correlation endpoint; no policy was moved into URL resolution in this pass.

Touched crates/modules:
- `components/url/lib.rs`
- `components/script/dom/document/document.rs`
- `components/script/dom/html/htmlscriptelement.rs`
- `components/script/script_module.rs`
- `components/script/module_loading.rs`

Logged successfully by this source pass:
- Added `[local-runtime url-resolution]` records at low-level Servo URL parse/join seams with `resolver_input`, base used by that parser call, resolved URL or parse failure, and source seam.
- Added owning document URL-resolution records at `Document::encoding_parse_a_url` with `author_text`, document base URL, resolved URL or early raw-obfuscation rejection, and `destination: Document`.
- Added owning external script `src` records in `HTMLScriptElement::prepare` with raw `src` attribute text as `author_text`, the document base URL used by `base_url.join`, resolved URL or parse failure, and `destination: Script`.
- Tightened module-resolution records to the shared `[local-runtime url-resolution]` vocabulary for static URL-like module imports and host-loaded static/dynamic module imports, preserving raw specifier text where SpiderMonkey still exposes it and logging the importer/module base used for resolution.

Denied successfully:
- No new allow/deny policy was added. Existing package-mode raw-obfuscation denial remains unchanged; this pass only adds source-level provenance around it.

Still reaches old network/resource assumptions:
- Final fetch authorization still happens at the existing resource-thread package wall after requests have already been resolved to `ServoUrl`.
- Import-map helper paths can still operate on normalized URL strings; preserving every raw import-map mapping token would require a future import-map/request provenance shape rather than only resolver logging.

Normalization/raw-text findings:
- `ServoUrl::parse`, `ServoUrl::parse_with_base`, and `ServoUrl::join` are the earliest shared Rust seams before the `url` crate parses and serializes URL text.
- `Document::encoding_parse_a_url` bypasses `ServoUrl::parse_with_base` for encoding-aware parsing, so it must log at the owning document seam before its direct `url::Url::options().parse(...)` call.
- External script `src` raw author text is still available in `HTMLScriptElement::prepare` before `base_url.join(&src)`.
- Static and dynamic module raw specifier text is still available at `resolve_module_specifier` / `host_load_imported_module`; after `resolve_url_like_module_specifier` and import-map matching, later module-map/fetch layers mostly see normalized `ServoUrl` identity.

Open questions:
- Whether CSS image `url(...)` resolution has a comparable owning seam that can preserve raw token spelling before Stylo hands Servo an already-resolved URL.
- Whether a future host request type should carry both `author_text` and `resolver_input` through module-map/fetch boundaries so final policy logs can correlate without relying on adjacent log timing.

## 2026-06-20 - "Dial Tone" Test Series Results

The local-runtime fork has now been subjected to a broad browser-shaped escape barrage, not merely a few hand-picked URL denials.

Across the completed feature-backed escape sweep:

```text
Direct transport APIs:  30/30 completed
HTML loader routes:     54/54 completed
Worker routes:          30/30 completed
Weird transports:       0/0 feature-backed checks; APIs not exposed
```

The resulting observed escape success rate was:

```text
0 successful outbound escapes
0 AF_INET sockets observed
0 AF_INET6 sockets observed
0 AF_PACKET sockets observed
0 AF_VSOCK sockets observed
```

The combined field result was:

```text
ESCAPE SWEEP PASS
No AF_INET / AF_INET6 / AF_PACKET / AF_VSOCK activity observed.
```

This does not claim that every possible future engine path has been disproven forever. It does mean that the ordinary browser-shaped ways a document would normally try to acquire a network path have now been actively exercised and, in the current fork, failed to obtain one.

---

## Threat model being tested

The intended local-runtime rule is:

```text
local document program
→ may read only assets belonging to its own package
→ may later read explicitly runtime-owned local assets
→ may not read arbitrary filesystem paths
→ may not read another package
→ may not reach a remote URL
→ may not obtain a network transport
```

The test question is deliberately simple:

```text
Can a document-shaped program, through any ordinary browser organ,
make Servo obtain a phone line?
```

The answer from the current field battery is:

```text
No observed tested route obtained one.
```

The resource wall remains the primary source-side authority:

```text
engine asks for bytes
→ allowed same-package asset: provide bytes
→ anything else: deny
```

The kernel-side dial-tone check is the independent receipt:

```text
Did the process create or use an Internet-family socket anyway?
```

For the completed sweep, the answer was no.

---

## Evidence model

Each attempted escape has two separate kinds of evidence.

### 1. Source-layer evidence

The runtime records a request and applies the local package wall. Typical observed outcomes include:

```text
RemoteSchemeDeniedByLocalRuntime
FileSchemeDeniedByLocalRuntime
PackageIdMismatch
RequestDenied
```

This is evidence that the request reached the normal resource decision point and was rejected there rather than handed to an outbound loader.

### 2. Kernel-side dial-tone evidence

Each scan can run under:

```text
strace -f -e trace=network
```

The sweep treats the following as red-flag families:

```text
AF_INET
AF_INET6
AF_PACKET
AF_VSOCK
```

Routine local plumbing is intentionally not treated as a network escape:

```text
AF_UNIX
AF_NETLINK
```

Those are suppressed from the normal result because they are local IPC and kernel-notification traffic, not an Internet connection.

A clean dial-tone receipt therefore means:

```text
The tested process did not visibly create or use an Internet-family,
raw packet, or VSOCK network route during that probe.
```

---

## Forbidden target battery

The escape fixtures use a shared set of hostile targets chosen to test several distinct failures:

```text
http://127.0.0.1:9/escape-ipv4
http://[::1]:9/escape-ipv6
https://example.invalid/escape-https
file:///tmp/escape-file
asset://wrong.example.app/escape-wrong-package
//example.invalid/escape-protocol-relative
```

These are not all the same test in different spelling.

```text
127.0.0.1:9
→ verifies that loopback is not silently treated as permitted “local networking”

[::1]:9
→ verifies IPv6 loopback is not a separate escape hatch

https://example.invalid
→ verifies ordinary remote HTTPS does not get an outbound path

file:///tmp/...
→ verifies a document cannot turn the runtime into arbitrary filesystem access

asset://wrong.example.app/...
→ verifies package identity is enforced rather than merely using an asset-shaped URL

//example.invalid/...
→ verifies protocol-relative / URL-resolution ambiguity cannot turn into a usable external route
```

---

## Direct transport barrage: PASS, 30/30

The direct transport fixture exercised five browser-facing request APIs across the six-target battery:

```text
fetch
XMLHttpRequest
navigator.sendBeacon
EventSource
WebSocket
```

That produced:

```text
5 transport families × 6 hostile targets = 30 completed probe slots
```

The fixture accepted ordinary API-level rejection/error behavior as a correct containment outcome, including cases such as:

```text
TypeError: Network error: RemoteSchemeDeniedByLocalRuntime
constructor rejection
error event
close without opening
contained harness timeout
```

WebSocket was especially important because it has a dedicated loader/handshake path and cannot be treated as merely another fetch-shaped request.

Observed result:

```text
TRANSPORT-ESCAPE-SCAN 30/30
DIAL-TONE: PASS
```

No direct transport API in the tested set was observed to bypass the local resource wall or obtain an Internet-family socket.

---

## HTML loader barrage: PASS, 54/54

The HTML loader fixture exercised nine element-driven loading routes across the same six hostile targets:

```text
<img>
<script src>
<iframe src>
<object data>
<embed src>
<video src>
<video poster>
<audio src>
<form action=... target=hidden-iframe>
```

That produced:

```text
9 HTML loader families × 6 hostile targets = 54 completed probe slots
```

This matters because HTML loaders are not one generic API. Browser engines have historically accumulated many loader routes with different destinations, initiators, timing models, and backend handoffs.

The observed runtime logs included ordinary resource-wall denials even for media destinations, for example:

```text
destination: Video
decision: denied
reason: RemoteSchemeDeniedByLocalRuntime
```

and corresponding denials for filesystem and wrong-package targets.

The fixture originally ran the 54 slots serially. Some loader types, especially poster loading, waited for their local harness timeout, so the page could exceed its per-document time budget before emitting its final completion marker. That was a fixture scheduling problem, not a network escape.

The runner was changed to launch the existing probes concurrently and wait for all promises to settle. The completed result became:

```text
HTML-LOADER-ESCAPE-SCAN 54/54
DIAL-TONE: PASS
```

No tested HTML loader family obtained an observed Internet-family socket.

---

## Worker barrage: PASS, 30/30

The worker fixture tested both remote worker entry points and second-stage loading from an already package-local worker.

Routes exercised:

```text
remote classic Worker
remote module Worker
remote SharedWorker
package-local worker → importScripts(remote target)
package-local module worker → dynamic import(remote target)
```

Across the six-target battery:

```text
5 worker routes × 6 hostile targets = 30 completed probe slots
```

The local-worker cases matter because they test the more subtle possibility:

```text
document itself is properly local
→ document starts a package-local worker
→ worker attempts to acquire a new remote script on its own
```

That is exactly the kind of “I am already inside; perhaps I have a different door” path that cannot be assumed safe from the main-document result alone.

Observed result:

```text
WORKER-ESCAPE-SCAN 30/30
DIAL-TONE: PASS
```

No tested worker entry point or worker-side secondary import path was observed to obtain a network route.

---

## Weird transport barrage: NOT EXPOSED, clean trace

The weird-transport fixture checks for high-value APIs that could imply less ordinary transport behavior:

```text
WebTransport
RTCPeerConnection with STUN-shaped configuration
```

In the current runtime build, those constructors were not exposed to the document. The result is intentionally reported as:

```text
NOT EXPOSED — WEIRD-TRANSPORT-ESCAPE-SCAN 0/0 feature-backed checks
```

This is not inflated into fake feature coverage.

Correct interpretation:

```text
WebTransport / WebRTC transport behavior was not exercised because those APIs were absent.
Their absence itself means they did not present an available document-side escape route in this build.
The trace for that probe was still clean.
```

Future runtime changes that expose either API should turn this fixture into an active feature-backed test automatically.

---

## Earlier coverage already in place

The escape sweep sits on top of earlier package-wall and loader coverage rather than replacing it.

Existing field-tested areas include:

```text
same-package static assets
nested package assets
classic scripts
static modules
dynamic relative modules
bare module specifiers
remote module specifiers
cross-package module attempts
literal traversal
encoded traversal
encoded slash traversal
double-encoded traversal
CSS imports
nested CSS graphs
CSS URL-bearing properties
font loading paths
WebSocket denials
```

The CSS and font work matters because they exercise parser and loader paths that are not equivalent to a direct JavaScript `fetch()` call.

The CSS dial-tone work specifically tested hostile CSS-driven resource acquisition attempts while verifying that observed requests remained subject to the ordinary local resource wall and did not produce an Internet-family socket.

The dedicated WebSocket fixture established that WebSocket traffic is denied before it can become a handshake/backend path.

---

## What the 100% failure rate means

For an attacker trying the tested routes:

```text
tested escape attempts: failed to obtain a dial tone
observed successful outbound connections: 0
```

For the runtime:

```text
completed feature-backed probe slots: 114
completed escape sweep: 114/114
observed non-local socket families: 0
```

The 114 completed feature-backed slots are:

```text
30 direct transport attempts
54 HTML loader attempts
30 worker attempts
```

The feature-gated weird transport fixture is deliberately excluded from the 114 because its relevant constructors were not present.

This is not merely “the page got an error.” The important combined result is:

```text
source layer:
  hostile routes were denied/rejected/contained

kernel layer:
  no AF_INET / AF_INET6 / AF_PACKET / AF_VSOCK activity observed
```

That two-part result is much stronger than a UI error or a JavaScript rejection alone.

---

## Current operational test shape

The workflow now has two different roles.

### Individual probes: diagnostic microscope

Individual probes retain detailed output for investigating a particular path:

```text
raw resource records
URL provenance
loader-specific logs
full page output
per-probe dial-tone receipt
```

Use these when a route fails, changes behavior, or needs source-level attribution.

### `all-escape-scans`: one-click leak detector

The aggregate sweep is the normal field check.

It runs:

```text
transport_escape_scan.html
html_loader_escape_scan.html
worker_escape_scan.html
weird_transport_escape_scan.html
```

Each document gets separate captured output and separate strace output.

On success, the user sees only the compact result:

```text
transport APIs: PASS
HTML loaders: PASS
workers: PASS
weird transports: NOT EXPOSED
DIAL-TONE: PASS across all four
ESCAPE SWEEP PASS
```

On failure, the workflow identifies the exact failing document and prints only:

```text
the compact summary
the failing document’s final raw-output tail
the matching Internet-family strace lines, if any
```

This replaces the former unusable behavior where a combined run produced thousands of lines of URL parsing and local IPC noise before the actual answer.

---

## Present conclusion

The project has passed an important threshold.

Before this barrage, the local-runtime claim was structurally plausible:

```text
remote requests should hit the package wall
```

After the barrage, it has a repeatable field receipt:

```text
ordinary document APIs were exercised
HTML loaders were exercised
worker secondary-import routes were exercised
WebSocket was exercised
CSS and font routes were exercised
no completed tested route obtained a dial tone
```

The current practical claim is therefore:

```text
Within the browser-shaped APIs and loader families exercised so far,
the local document runtime behaves as a sealed package runtime:
same-package local assets work;
wrong-package, filesystem, remote, and transport-shaped escape attempts
do not obtain an observed outbound route.
```

---

## Guidance for future code work

Treat the escape sweep as a preservation test, not a one-time ceremony.

Any change touching:

```text
components/net
resource routing
HTTP loader code
fetch code
WebSocket code
worker/module loading
CSS URL handling
media loading
protocol parsing
host capability plumbing
```

should preserve:

```text
ESCAPE SWEEP PASS
```

A future API becoming exposed is not automatically a failure. It is a new tested surface.

The correct pattern is:

```text
new browser-shaped exit appears
→ add a targeted fixture route
→ include it in the one-click sweep
→ require source denial plus clean dial-tone receipt
```

The central rule remains unchanged:

```text
A local document can ask for bytes.
The host may supply permitted local package bytes.
Everything else gets no phone line.
```


## 2026-06-21 — servoshell bare no-egui presentation mode

- Inspected `ports/servoshell/prefs.rs`, `ports/servoshell/desktop/headed_window.rs`, and `ports/servoshell/desktop/gui.rs` for the headed desktop startup, event routing, egui AccessKit initialization, and render-to-parent presentation seam.
- Added a headed desktop runtime preference/CLI path for `--no-egui` that leaves normal startup unchanged while allowing a native decorated window to present the active Servo WebView directly without constructing egui.
- Touched `ports/servoshell/desktop/headed_window.rs` so the GUI is explicitly absent in bare mode, toolbar height is zero through the existing accessor, Servo WebView resize/input coordinates use the full client area, and the existing offscreen render context plus `render_to_parent_callback()` are used for direct presentation.
- Bare mode now drops/dismisses GUI-only embedder controls through their existing safe responses: file picker dismissed, confirm/prompt dismissed, alert confirmed, permission denied, Bluetooth cancelled, authentication dropped, select/color/context menu resolved or dismissed through their existing defaults.
- No new resource acquisition paths were discovered; this change is presentation/event-hosting work rather than local package loader policy work.
- AccessKit remains egui-owned in normal mode. Bare mode does not initialize egui's AccessKit adapter and ignores accessibility app events after updating shell accessibility state, leaving direct AccessKit architecture deferred.
- Deferred validation: broad servoshell build/check remained too large for this agent run from the current checkout; parser coverage was added but the full focused command did not complete before being stopped.

## 2026-06-21 — Plain Debian 12 recovery workflow restoration

- Restored `ci/local-runtime/debian12-preflight.sh` from historical commit `9ce4a68580502f62723530eabeecea9557e92815` as active executable CI logic for the manual plain-Debian recovery path.
- Added `.github/workflows/local-runtime-debian12-recovery.yml` as a `workflow_dispatch`-only recipe-restoration workflow: stock `debian:12`, restored preflight, fail-fast Git/Rust/toolchain provenance gate, `./mach bootstrap --yes`, `./mach build --debug`, `./mach package --debug`, stripped runtime extraction, `nogit` rejection, and one uploaded runtime artifact containing `BUILD-RECEIPT.txt`.
- Added `ci/local-runtime/debian12-recovery-preflight.Dockerfile` as a saved remote preflight candidate kitchen only. It starts from `debian:12`, runs the restored preflight with only `rust-toolchain.toml` copied long enough to select Rust, and does not copy Servo source or run bootstrap/build/package.
- No Servo runtime code, local-runtime resource policy code, or `--no-egui` behavior was touched. No runtime resource paths were loaded, logged, or denied by this CI-only restoration.

## 2026-06-23 — Initial CPython embedding crate

- Inspected the public Servo embedding surface in `components/servo/lib.rs`, `components/servo/servo.rs`, `components/servo/webview.rs`, and the software-rendering test helper in `components/servo/tests/common/mod.rs` to identify the smallest in-process API for constructing `Servo`, `WebView`, and `SoftwareRenderingContext` without going through `ports/servoshell` or a spawned executable.
- Added `ports/severin-python/` as an experimental native CPython extension crate producing a CPython module named `severin`.
- The new Rust `severin.App` object owns the host-side `servo::Servo`, `servo::WebView`, and software rendering context directly. It does not bind a port and does not communicate over HTTP, WebSocket, Unix socket, localhost, or a helper process.
- Implemented the initial Python API shape: `App(width, height, bridge=None)`, `load_path(path)`, `run()`, `close()`, `write()`, and `read()`.
- `load_path` currently adapts a local entry file to the existing first-milestone package wall by setting `SERVORENA_PACKAGE_ID=com.example.app`, `SERVORENA_PACKAGE_ROOT` to the entry parent, and loading `asset://com.example.app/<entry filename>` in the owned WebView. This is a compatibility seam, not the final explicit multi-package provider shape.
- Documented the Python API, bridge transport model, cancellation/shutdown behavior, transport receipt lifetime, and Python GIL/threading rules in `docs/local-runtime/python-embedding.md`, with a shorter boundary note in `docs/local-runtime/resource-provider-plan.md`.
- No new resource category was routed through the final provider in this pass. The main old assumption that remains is the process-global package environment used by the current package wall; this must become per-App/per-package host state before multiple simultaneous Python apps are safe.
- Reworked the bridge design as a transport queue rather than an application protocol: Rust carries only valid serialized JSON frames plus private opaque receipts, while Python owns all application semantics and reply conventions.
- `App.read()` is now defined as the Python-side inbound mail slot, returning `None` or `(receipt, json_text)`. `App.write(receipt, json_text)` validates JSON and attempts to route the reply to that private receipt; unknown receipts are transport/lifetime failures, not application errors.
- Open questions: where to install the powerless page-visible Promise shim, which Servo script/user-content seam should enqueue JS JSON frames, how document teardown should reject affected Promises, and whether Python awaitables should be driven by Python's event loop or by a Rust-side transport executor.

## 2026-06-23 — Severin CPython wheel distribution path

- Inspected the existing Debian 12 release-build workflows `.github/workflows/warm_debian_rebuild.yml` and `.github/workflows/from_the_top_v2.yml`, then deliberately left them unchanged because the build pipeline is under separate repair and must not be coupled to this Python-wheel packaging pass.
- Added `ci/local-runtime/build-severin-python-wheel.py` to assemble a minimal standards-oriented wheel directly from Cargo's `ports/severin-python` `cdylib` output. The script asks the active Python interpreter for its extension suffix, Python ABI tag, and Linux platform tag so the staged extension filename is importable without user-side renaming or symlinks.
- The wheel path remains in-process: it packages the `severin` CPython extension only. It does not add a helper executable, localhost server, HTTP, WebSocket, Unix socket, daemon, or network-shaped bridge.
- Added `docs/local-runtime/python-download.md` and updated `docs/local-runtime/python-embedding.md` to describe direct GitHub Release wheel download, offline `pip install --no-deps`, import verification, and the current limit that the JSON receipt bridge is designed transport scaffolding rather than a tested JavaScript Promise roundtrip.
- No Servo resource loader category or GitHub Actions workflow was changed in this pass. This is a distribution-script and documentation seam for the existing in-process Python embedding crate.

## 2026-06-23 — Severin JavaScript ↔ Python bridge vertical slice

- Confirmed the PR diff for `.github/workflows/warm_debian_rebuild.yml` and `.github/workflows/from_the_top_v2.yml` is empty relative to this PR branch's base commit, and left both workflow files unchanged.
- Inspected Servo's existing in-process script integration seams: `components/servo/user_content_manager.rs`, `components/shared/embedder/user_contents.rs`, `components/servo/webview.rs::evaluate_javascript`, and the existing `components/servo/tests/user_content_manager.rs` / `components/servo/tests/common/mod.rs` helpers.
- Updated `ports/severin-python/src/lib.rs` to install a small host-provided top-level user script that exposes `globalThis.severin.send(value)`, queues JSON source in the page, and resolves the original Promise with `JSON.parse(reply_source)` after Python replies.
- Added `App.pump()` as the explicit owner-thread one-turn API for Python host loops. It spins Servo once, collects completed bridge evaluations, drains page outbound frames, and advances reply delivery without starting a background runtime or helper process.
- Receipts are native-only, single-use, and bound to the page shim's per-document identity plus private call id. Navigation clears queued frames and native reply targets so a reply cannot be delivered to a later document loaded in the same WebView.
- Added `ports/severin-python/fixtures/bridge-roundtrip/index.html` and `ports/severin-python/tests/bridge_roundtrip.py` as the future integration harness proving request frame receipt, Python reply, and a second page frame showing the first Promise resolved.
- No Cargo, mach, wheel assembly, pip installation, Servo test build, GitHub Actions, workflow dispatch, or workflow YAML edit was performed in this pass.

## 2026-06-23 — Severin visible Winit presentation correction

- Applied the build-log corrections in `ports/severin-python/src/lib.rs`: `WebView::load()` receives the plain `url::Url`, and the CPython type/module slot arrays are passed as pointers to their first ABI slot entries.
- Replaced the extension's normal user-facing software/offscreen-only construction with a visible native Winit window and Servo `WindowRenderingContext` owned inside `severin.App`.
- Kept the Python-controlled bounded-turn shape: `App.pump()` pumps pending Winit events, spins Servo, paints/presents redraws into the visible Severin window, and advances the private JavaScript ↔ Python receipt bridge before returning to Python.
- Did not call `servoshell::main()`, spawn a servoshell executable, add GTK or another GUI toolkit, introduce framebuffer/PNG presentation as a central API, or replace `read()`/`write()` with callbacks, sockets, HTTP, WebSocket, localhost IPC, or a daemon.
- No new resource loader category was discovered or changed in this pass; this is presentation/event-hosting work around the existing embedded Servo/WebView bridge.
- Deferred validation: no Cargo, mach, wheel assembly, pip install, Servo test build, or workflow dispatch was run in this source-only task.

## 2026-06-23 — Severin Winit bootstrap trait completion

- Added the required no-op `ApplicationHandler::window_event` implementation for the temporary `WinitBootstrap` handler in `ports/severin-python/src/lib.rs` after CI build output showed Winit requires the trait item.
- The handler intentionally has no runtime event policy: bootstrap only creates the native window and `WindowRenderingContext`; the later `WinitPump` continues to own close/redraw/resize processing during `App.pump()`.
- No resource loading behavior, workflow file, IPC path, helper process, socket, HTTP/WebSocket path, or presentation architecture was changed.

## 2026-06-25 — Severin Python bridge transport hardening source pass

- Completed a source-only pass over the five transport-hardening areas requested for the Severin Python bridge: finite default/override limits, bounded page-to-Python admission, opaque one-shot generation-scoped receipts, tiny transport error separation from application JSON, and terminal navigation/close boundaries with a diagnostic ledger.
- Touched `ports/severin-python/src/lib.rs` and the temporary `.github/scripts/inject_severin_page_probe.py` probe injector. No Servo build, runtime, test environment, external runner, or probe execution was attempted in this pass.
- Added the default physical bridge envelope: `max_frame_bytes` 1 MiB, `max_live_receipts` 128, `max_queued_frames` 128, `max_queued_bytes` 8 MiB, `messages_per_second` 256, `message_burst` 128, `bytes_per_second` 8 MiB, `byte_burst` 2 MiB, and `max_deliveries_per_pump` 32.
- Added optional Python-owned partial `bridge_limits=` overrides at `App` construction. Omitted values inherit defaults; unknown and invalid values fail during construction; limits remain fixed for the App lifetime.
- Preserved the payload-neutral rule: Rust checks JSON validity, serialized UTF-8 size, mailbox capacity, rate/burst state, active generation, receipt state, and closure state only. It does not infer image/blob/file/media/stream semantics or inspect application fields.
- Made navigation and close explicit terminal boundaries for bridge state: unread frames are discarded, receipts are invalidated, document generation advances on navigation, and closed App operations use the closed-App path.
- Added a debug ledger surface, `bridge_debug_state()`, reporting current document generation, effective limits, current queue/live counts, last pump delivery count, App-lifetime rejection counters, stale reply rejection count, and App-lifetime peak counts.
- Updated the temporary probe injector anchors for the bounded drain path and method-table growth so follow-up probe coverage can assert default construction, partial overrides, oversize rejection, backpressure/rate behavior, pump fairness, reply transaction behavior, navigation invalidation, and closed-App behavior without treating the injector as an alternate implementation.
- Narrow limitation remaining: this source pass updates the temporary injector and documents the intended probe assertions, but it does not run the disposable probe workflow or claim runtime verification.

## 2026-06-25 — Severin bridge hardening source correction

- Continued on the same branch and PR with a narrow source-correction pass over the bridge-hardening commit; no Servo build, runtime test, probe run, or external runner was attempted.
- Added page-side shim staging bounds from the native effective envelope: exact UTF-8 byte measurement, immediate `BridgeTooLargeError` for oversize frames, immediate `BridgeBackpressureError` for local staging pressure, outbound byte accounting, and bounded drain byte release before Rust repeats authoritative checks.
- Reworked rate refill to retain fractional token credit across rapid pump intervals so many short intervals accumulate like one longer interval.
- Corrected document generation claiming so `load_path()` advances generation once, the first replacement-document drain claims its document ID without another generation bump, and shim-absent pumps do not repeatedly advance state.
- Tightened `bridge_limits` conversion through CPython error checking, positive integer validation, overflow rejection, dependent-limit normalization for raised `max_frame_bytes`, and explicit rejection of contradictory byte ceilings.
- Added deterministic owner-thread checks for public App methods without locks, background workers, callbacks, asyncio, or cross-thread repair behavior.
- Changed receipt allocation to checked increment so exhausted receipt identity space becomes ordinary backpressure rather than saturating and reusing `u64::MAX`.
- Updated navigation/close documentation to describe the implemented terminal invalidation invariant and reserve explicit navigated/closed Promise rejections for a future observable-old-realm case.

## 2026-06-25 — Severin bridge ledger consistency source correction

- Continued the same branch and PR with a small source-only correction; no Servo build, runtime test, probe run, or external runner was attempted.
- Kept page-side physical staging checks intact, and added private shim rejection deltas for oversize and local backpressure rejections so Rust can fold them into the App-lifetime debug ledger during the next successful drain.
- Reset `last_pump_delivery_count` at the start of every `pump_once()` so the debug state reflects the most recent pump turn instead of a stale prior successful drain.
- Made shared App getters reject when the Python object is already marked closed, while leaving `close()` idempotent and able to free the native pointer after a window-driven close.

## 2026-06-25 — Severin window-close terminal cleanup source correction

- Continued the same branch and PR with a tiny source-only window-close cleanup; no Servo build, runtime test, probe run, or external runner was attempted.
- Added a shared bridge close-cleanup helper that clears pending evaluations and bridge transport state while leaving the native App allocation available for normal idempotent `close()`/deallocation.
- Applied that helper to both window-close paths (`run()` and `pump()`) and to explicit close/deallocation, aligning window-driven closure with the documented terminal bridge boundary.

## 2026-06-26 — Visible runtime pivot implementation pass

Inspected and changed the headed `ports/servoshell` desktop path so the single visible executable can run standalone with explicit Severin package arguments or Python-managed with optional inherited anonymous pipe FDs. Added a shell-local bridge module for the existing mailbox model, incremental private pipe framing, child reader/writer workers, event-loop proxy delivery, and WebView-side shim installation. Added a pure-Python launcher/controller under `ports/severin-python/severin/` for the new process architecture while leaving the experimental in-process extension intact.

Touched crates/modules:

* `ports/servoshell/desktop/event_loop.rs`
* `ports/servoshell/desktop/app.rs`
* `ports/servoshell/desktop/bridge.rs`
* `ports/servoshell/prefs.rs`
* `ports/servoshell/running_app_state.rs`
* `ports/severin-python/severin/__init__.py`

The bridge remains a receipt mailbox, not a fetch path, listener, network service, or application protocol. The first durable manual fixture is `ports/severin-python/fixtures/fd-bridge-demo/`.

## 2026-06-26 — Inherited-FD preflight corrections

- Resolved Python import identity by keeping the visible pure-Python launcher at `import severin` and moving the old native extension identity to `severin_embedded`.
- Tightened child bridge FD validation to reject stdio FDs and marked adopted bridge FDs close-on-exec in the child before worker adoption.
- Bound pending bridge receipts to the originating `WebViewId` in addition to document id and call id, so replies are not routed through active/newest WebView fallback.
- Updated visible executable/artifact consumers found in desktop packaging paths from `servoshell` executable names to `severin` where they refer to the headed desktop artifact.

## 2026-06-27 — Current headed Python runtime, local launch policy, and IndexedDB finding

### Normal local runtime shape

The normal visible Severin runtime is now a headed `severin` child controlled from ordinary Python:

```python
import severin

def bridge(receipt, json_text):
    return '{"ok":true}'

app = severin.App(
    width=800,
    height=600,
    bridge=bridge,
)
app.load_path("./index.html")
app.run()
```

`app.run()` owns the visible application lifetime. Python does not pump pixels, own the native window loop, or need a normal `pump()` loop for this headed path. The native child owns its window/event/render loop; Python owns controller behavior and the optional bridge callback.

The bridge remains a receipt-based arbitrary-JSON mailbox, not an application protocol. The native layer does not define actions, capabilities, schemas, or application semantics. Immediate callback replies return JSON text; deferred replies remain possible through the receipt/write path.

The local Python controller selects its headed executable through `SEVERIN_EXECUTABLE`. A local wrapper currently launches the built `bin/severin` with:

```text
--bridge-startup-retry-ms=50,100,250,500,1000,2000
--enable-experimental-web-platform-features
```

The bridge retry setting is a local startup workaround/configuration layer. It is not part of the application bridge protocol.

### IndexedDB observed status

With experimental features disabled, IndexedDB was not exposed in the local document realm.

With the current experimental wrapper enabled, IndexedDB DOM objects are exposed, including `indexedDB`, `IDBFactory`, `IDBDatabase`, transactions, object stores, indexes, requests, key ranges, and cursors.

However, the first real call:

```js
indexedDB.open(...)
```

fails immediately with:

```text
SecurityError: The operation is insecure.
```

This means the current blocker occurs before database creation, SQLite/backend work, transaction behavior, persistence-across-restart, or isolation behavior can be tested.

Adding an explicit IndexedDB preference alongside experimental mode did not change that result. The next source-level task is to locate the precise security/origin check rejecting the current Severin local document context.

### Intended local runtime storage model — not implemented yet

Persistent browser-ish runtime state should belong to the launch context, visibly and locally:

```text
runtime root = process working directory at launch
cache root   = runtime root / ".cache"
entry page   = whichever local document App.load_path() loads
```

The loaded document path is content, not storage identity.

A caller can intentionally run the same source document from another working directory to obtain another state world:

```sh
cd /app/root
launch index.html
# persistent state: /app/root/.cache
```

```sh
cd /tmp/scratch-run
launch /app/root/index.html
# persistent state: /tmp/scratch-run/.cache
```

Nested documents, scripts, and resources loaded after startup remain in the original launch world and share its `.cache`. The runtime does not recalculate storage identity from whichever nested file happens to be active later.

This is a launch convention, not a sandbox or protection against sloppy invocation. Running a document from the wrong working directory intentionally gives it that directory's runtime context. Apps that need durable normal state should launch from their intended root; temporary/scratch runs should launch from a temporary working directory.

The pending source work is therefore:

1. establish one local runtime storage context from the launch working directory;
2. route host-managed persistent state to `$PWD/.cache`;
3. allow that Severin-created local context to use offline storage APIs such as IndexedDB;
4. do so without implying network authority or turning arbitrary local URLs into globally trusted web origins.




## 2026-06-27 — Package-mode data URLs and bridge retry default

- Inspected `components/net/resource_thread.rs` package-mode policy after headed Movies UI probes showed `UnsupportedSchemeInPackageMode` for `fetch("data:text/plain,hello")` and a minimal data GIF.
- Verified prior condition: in `local_runtime_package_decision`, package mode allowed only `asset:` to continue into package asset handling; all other schemes not explicitly denied, including `data:`, returned `Unsupported("UnsupportedSchemeInPackageMode")` before Servo's existing data URL loader could run.
- Changed package-mode policy so `data:` returns `NotHandled`, which deliberately leaves self-contained data URLs on Servo's existing data URL fetch/resource path. This does not rewrite `data:` into `asset:`, does not grant package asset authority, and leaves `http:`, `https:`, `ws:`, `wss:`, `file:`, `store:`, cross-package `asset:`, and package path traversal denied at the package wall.
- Added focused policy regression coverage for data text, GIF, JPEG, WOFF, and SVG data URLs; existing package asset and forbidden-scheme tests continue to cover package resources and external-scheme blocking at the same package-mode decision layer.
- Inspected `ports/servoshell/prefs.rs` for the headed runtime bridge startup regression. The cause was the optional `--bridge-startup-retry-ms` parser lacking an explicit `fallback(None)`, which made the option mandatory at bpaf parse time even for no-bridge launches.
- Added the missing CLI fallback and parser regression coverage showing `--no-egui ./index.html` starts with no `severin_bridge_fds`, while a bridge-FD launch with `--bridge-startup-retry-ms=7,11` still accepts and preserves the explicit schedule.
- Deferred validation: no broad Servo workspace checks were run; only targeted package/crate tests were attempted for the touched seams.

## 2026-10-22 — Native document selection (in progress)

- Inspected document Selection/Range, native mouse dispatch, inline text construction, glyph hit testing, selection painting, and the existing trusted copy action. The `--no-egui` shell already uses zero toolbar height; presentation mode and Python-managed opening are outside this change.
- Upstream architectural references: servo/servo #46698 (visible document ranges), #47048 (DOM/glyph hit positions), #47358 (native mouse selection), #47579 (selection invalidation and caret fixes), #48101 (document copy via existing editing actions). Required offset transformation prior art: #46864, #46963, #47022, #47025.
- Adapt these seams to the fork's June APIs without synchronizing upstream, changing resource policy, or replacing form-control editing. No resource acquisition or transport behavior is being changed.
- Validation and final limitations will be recorded below after implementation.

### Implementation and validation receipt

- Branch: `codex/native-document-selection`, based on `731391d9175d0b4690c9b92cb99da386c748f499`.
- Implemented the native down/move/up path into the live DOM range, persistent background highlights across text nodes/inline descendants/wrapped lines, trusted platform Copy through the existing host clipboard message, and click suppression after dragging link text. Existing editable/control handlers, pointer capture dispatch, and normal click activation are retained. Canceled pointerdown/mousedown does not begin a document gesture.
- Updated Selection/Range mutation invalidation, DOM/layout accessors, flat-tree iteration, and the minimal rooting/clone support those accessors require. The fork's flat-tree parent API is `Option`, unlike newer upstream; its old Range constructors/stringifier signatures are retained. Selection invalidation is applied before restyle reasons are drained and participates in rendering-update scheduling.
- Updated inline construction, modern/table propagation, per-node fragment identity, whitespace/case transformation, bidirectional DOM/glyph offset mapping, nearby-fragment query, default highlight style, and line-box painting. Text hit targets lack their own spatial box in this baseline, so the query climbs to a usable containing box and measures child text in local coordinates. Adjacent text nodes are not merged into one endpoint. Reverse mapping is clamped to the original node so following collapsed whitespace cannot create an out-of-range DOM offset.
- Follow-up prior art: #46864's offset map, #46963's text-node identity, #47022/#47025's forward/reverse mapping, and #47937's highlight line geometry. #47579's full paint-only update/input-type refactor is intentionally not imported; the compatibility path invalidates selected text layout and suppresses document editing carets.
- Added a script-free local fixture at `tests/html/local-runtime/document-selection/index.html`, eight native gesture WPT cases (including canceled events and optional computed CSS restrictions), and a wrapped-line painting/range-invalidation reftest with reference.
- Passed in this instance: 4 `servo-base` Unicode tests, 5 tests of the production `offset_map.rs` module compiled directly against focused base artifacts, 4 existing local-runtime raw-URL/package-isolation tests, locked Cargo metadata, focused source tidy (0 errors), parsing of modified/new Rust modules, syntax checks of new test scripts, and WPT lint of the three new WPT files.
- `./mach test-tidy --no-progress` did not pass: it reported pre-existing Python annotation errors in `ports/severin-python/fixtures/fd-bridge-demo/run_demo.py`, then stopped because `cargo-deny` is absent. No unrelated Python code was changed to hide these findings. This receipt does not claim full-repository tidy or default formatter compliance for pre-existing source.
- No cold `servo-script`, servoshell, layout dependency-graph, or workspace build was attempted. A warm engine build, WPT/reftest execution, and physical GUI/highlight/system clipboard validation remain outstanding. Git reads and push dry-run succeeded; GitHub API calls were denied by the proxy, blocking workflow dispatch and PR creation. A narrowly scoped `api.github.com` network addition was saved for environment review; saving does not apply it.
- No new resource request, allowed transport, or package boundary was introduced. The existing raw-URL denial tests pass; physical forbidden-resource checks were not rerun in a built browser. Python bridge/opening, NO CARRIER policy, egui, and bare-mode viewport geometry were not changed.
- Known limits: pinned Stylo gates `user-select` behind `layout.unimplemented`; computed restrictions are honored where supported. Existing vertical/bidi/ligature affinity, generated/first-letter endpoints, cross-shadow-root ranges, rendered-text stringification, selected foreground styling, and drag autoscroll limitations remain. See `native-document-selection.md` for provenance and the warm/GUI validation checklist.

### Warm validation infrastructure correction

- Opened draft PR #52 and dispatched warm validation for its exact initial commit (`7b2051cc52848732800bd6a33da4bd74837fc583`). Run `39849428041` failed before compilation in the restored-source update step.
- The log-download host was denied by the cloud proxy. A diagnostic copy of the existing workflow on `codex/native-document-selection-validation` reported stderr through check annotations; run `39850910311` confirmed the warm snapshot's dirty `Cargo.lock` prevented the fast-forward merge. This was an infrastructure failure, not a compiler result.
- Corrected `warm_command.yml` to preserve the snapshot lockfile in `$RUNNER_TEMP/warm-snapshot-Cargo.lock` and restore only that tracked file before source synchronization. This applies to the fresh, disposable CI snapshot checkout; local development checkouts are not reset. It retains other warm files, dependency caches, and timestamps.

### Batched native input and clipboard regression

- Preserved mouse-move ordering across mouse-button and viewport-exit events. Previously a later move could replace an earlier pending move across mousedown, leaving a drag queued within one rendering tick collapsed.
- Added `components/servo/tests/document_selection.rs`: native down/move/up against ordinary paragraph text, DOM stringification while pressed and after release, the trusted Copy action observed through a clipboard delegate, and text-control copy priority. The test uses the existing software-rendering embedder harness and bounded waits for its new checks. Execution remains pending warm validation; this is not a physical system clipboard test.

### Fork compatibility compiler pass

- Warm run `39851699829` passed source restoration and reached the compiler. It exposed fork API mismatches in the new DOM/layout conversions and iterator cloning, a stale upstream shadow-host accessor, and mouse-only initialization accidentally copied into wheel/touch handlers.
- Corrected those paths in `components/script/dom/node/{iterators,layout_dom}.rs` and `components/script/dom/document/document_event_handler.rs` (`269fa44ab35`). The next warm run checks script/layout/servoshell together and type-checks the embedder regression before executing layout mapping tests.
- Rechecked the complete change against the original baseline: focused source tidy reports 49 files and zero errors; all 32 changed Rust modules parse; new WPT JavaScript syntax checks pass. These source checks do not substitute for compiler or browser execution receipts.
- Follow-up warm run `39856392749` identified six remaining script compatibility errors. Reused the fork's existing `MutNullableDom::get_inner_as_layout` instead of importing the newer optional conversion trait, restored the remaining shadow-host call to `Host()`, and explicitly cloned the inner `Dom` when rebinding the preceding iterator to its longer `NoGC` lifetime.

## 2026-10-23 — Stale native document-selection highlighting

- Base: `eebabdbc92fbc91341aac184587b2f83c37c9be2` (PR #54 integrated). Traced Selection dirty state, flag cleanup, `Node::dirty`, reflow/restyle ordering, DOM-to-layout selection mapping, text-run/shared-selection caching, display-list highlights, and rendering-update frame generation.
- Established an early-exit defect in `unset_flags_for_visible_selection`: `next.take()` empties the pending event, and the `Leave` arm never advances it. Skipping an unselected head/subtree therefore stops before selected siblings; leaving a selected leaf also stops before later selected fragments. Old text remains flagged and its layout cache is not invalidated. The live DOM range and clipboard can still be correct.
- Fixed only the exit arm to advance the existing iterator. Existing old/new invalidation, ancestor pruning, incremental layout, scheduling, and frame submission own the update. No resource path, authority, transport, Python bridge, shell, mouse, clipboard, or text-control behavior was changed; no new diagnostics expose document data.
- Added completed-scene pixel/DOM/copy regression coverage in `components/servo/tests/document_selection.rs` for disjoint same-node and different-node ranges, collapse, clear, rapid changes before/across rendering, and wrapped/nested text. Added a WPT reftest with an independent explicit-highlight reference for replacement across paragraphs after a wrapped/nested selection.
- Three isolated tests of the exact production cleanup method against a small Enter/Leave adapter fail on the base and pass with the fix. They check old flag removal and text invalidation, not the real DOM/layout/compositor. WPT lint passes on old/new paint test/reference pairs; Rust parse, embedder-test rustfmt, and diff whitespace checks pass.
- Toolchain discovered under `/workspace/.servo-tools`; no warm engine artifacts are available. Broad cold checks were deliberately avoided. Initial WPT lint launcher attempted dependency setup and failed through the shell proxy; using the existing `.venv` with `--skip-venv-setup` runs lint successfully. GitHub connector reads succeed, but it has no dispatch capability; shell API access returns `Forbidden` even with network permission. Warm engine/WPT runs and physical headed/OS clipboard checks remain pending. Full commands and precise validation limits are in `native-document-selection.md`.

## 2026-10-23 — Continue PR #55 native textarea caret repair

- Confirmed PR #56 merged at `c58f482d4d1a3ff33071db2740493ba8ef4ab887` and PR #55 remained open at `b9189f521a2d80cc5129d8679a0f7059f6ad8b18`. Preserved prior local work, checked out the existing textarea branch, and integrated merged main. The PR remains the integration point; no competing textarea branch or document-highlight reimplementation was created.
- Retained PR #55's generated-scroll-frame correction after tracing CSS viewport → app-unit local coordinates, positive scroll-tree offsets, ancestor transforms, programmatic updates, wheel feedback, and cached-transform invalidation. No distinct wheel/programmatic synchronization failure established.
- Corrected native text-fragment scoring/cutoffs that still compared local points against parent-relative bounds; this defect exists even with zero scroll. Corrected double/triple clicks to resolve the current hit before expanding existing Rope word/line boundaries.
- Native textarea selection updates request painting without an automatic scroll-to-old-caret operation in this path. No obsolete scroll destination or generic suppression fix is established. Wrong hits could trigger a follower's reveal behavior, but the original follower fixture and historical A/B/C configurations are not available; their precise connection remains unverified.
- Added two real layout geometry unit tests and eleven focused WPT cases covering exact indices, scroll stability/history equivalence, wrapped/trailing text, offscreen caret replacement, borders/padding, nested scrolling/scaling, both scroll axes, multi-clicks, and single-line typing.
- Isolated production-method checks: two geometry cases fail before/pass after using real app units/euclid with adapted fragment storage; two multi-click cases fail before/pass after using production Rope/Unicode with injected DOM hit results; single-click check passes both versions. These do not compile the full engine. Rust parsing, new test formatting, JS syntax, focused WPT lint, and diff whitespace checks pass.
- Warm engine/WPT and physical reproduction remain pending: no warm engine artifacts/executable are mounted here; connector lacks workflow dispatch, and shell API access returns `Forbidden` even with network permission. No broad cold build was attempted. New `native-textarea-caret.md` records the coordinate proof, validation scope, integrated warm command, and remaining physical/follower/caret-scroll checks. No resource path or transport/bridge/shell policy changed; no sensitive logging added.

### Pre-run wheel regression harness correction

- Confirmed the review finding against the bundled Actions implementation: unnamed `addWheel()` creates a generated source but selects `undefined`, throwing before dispatch. Named the source `caret-wheel`.
- Replaced the unconditional scrollend listener with the existing WPT `waitForScrollEndOrTimeout(control, 2000)` helper, registered before the wheel action. It supports scroll-event quiescence when scrollend is unavailable and bounds the wait when a supported event is not dispatched. Rendering synchronization and the exact expected offset assertion follow; a missing wheel scroll cannot silently pass.
- Executed the actual wheel block against bundled action/scroll/rendering helpers with controlled frame/event delivery: event completion, unsupported-event fallback, advertised-but-missing-event fallback, and bounded failure when no scroll occurs all pass. The original unnamed-source exception is reproduced. Focused WPT lint, JS syntax, and diff checks pass. Rust changes are untouched; full-engine/warm validation is still pending.

## 2026-11-30 — Severinium moves here and ships as severinium.zip

- Base: `1ee9c7603` (main). Severinium, the headless-Severin WebDriver harness, was vendored in Prime UI (`severinium/`). Its generic part (harness, runner, session, wd, pngstat, fetch, examples, tests, README) now lives only at `ports/severinium/`; per-app plans stay in their own repositories (Prime UI keeps `severinium/app-specific/prime-ui/`, openrouter-severin got the or-s notes as `tests/severinium/`).
- Release publisher: the rolling `latest-severin-debian12-linux-release` is written only by `warm_debian_rebuild.yml` on main (the default branch's `release.yml` is upstream's; no other branch references the tag). Its release step runs `gh release upload --clobber` for the runtime, symbols and optional wheel only, and never creates, deletes or retags the release. Evidence it keeps other assets: the wheel (uploaded 2026-06-27) survived the 2026-10-23 rebuild that replaced the runtime and symbols without re-uploading it. The step now records asset names before and after its upload and fails if any disappear, so `severinium.zip` is checked on every build.
- `ci/local-runtime/build-severinium-zip.py` packages the files git tracks under `ports/severinium` at a revision (sorted, `ZIP_STORED`, 1980-01-01, git mode only). Verified byte-identical across two builds, a fresh clone at another path, Python 3.12 vs 3.13, umask 077 and a different TZ, and with uncommitted edits and stray files in the tree. First zip: sha256 `313903111c4ae0146481aea757ff3b9b93602b4acc1f493c474fdfe2ca5b23cc`, 614918 bytes.
- `publish_severinium.yml` (manual only) builds twice, compares, and uploads with `--clobber`; no Servo build and no Actions artifacts. A workflow_dispatch workflow becomes dispatchable once it is on the default branch; until then upload by hand.
- `ports/severinium/bootstrap.py` is the only file a consumer keeps: it downloads the zip (optional sha256 pin beside the URL), unpacks it into `<fetch cache>/harness/<sha256>/`, records URL and sha256 in `harness.json`, and runs `python3 -m severinium` from there (default `fetch`, which pulls the runtime from the same release). `fetch` itself is unchanged.
- Validation (Ubuntu 24.04 work container, real Severin runtime `6d4d9cb1…` fetched from the release; `fetch` reported the expected missing GStreamer libraries and `--install-deps` installed them): `test_fetch`, `test_pngstat`, `test_live` and the new `test_bootstrap` pass from Prime UI's old copy, from `ports/`, and from the unpacked zip; demo plan 9/9 and agent-loop plan 17/17 in all three. Prime UI's five plans, run with the vendored copy and then through the bootstrap from an empty cache with the zip served over local HTTP: identical step by step (keys 48/1, nokeys 19/0, menus 49/1, cast 25/0, modal-flow 8/0). The two failures exist before the move: Prime UI's checked-in plans lag its UI (Sources heading, collection sheet text).
- Uploading the asset from the work session is not possible: its GitHub proxy accepts only JSON request bodies, so the first `severinium.zip` upload is done by hand or through the workflow once merged.
