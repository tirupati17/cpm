---
name: appstore-release
description: Use when shipping an iOS app to App Store review (archive, upload, attach the build, write What's New, submit), updating localized descriptions, keywords or promotional text for App Store search, creating screenshot theme experiments or localized custom product pages for campaigns, submitting an existing ready review basket, repricing subscriptions, intro offers or in-app purchases across territories, checking version/build numbers or review status, or troubleshooting rejected uploads.
---

# App Store Connect: archive, upload, submit

## Credentials

`cpm creds setup appstore` asks for each one and says where it lives:

| Name | Where to get it |
|---|---|
| `ASC_BUNDLE_ID` | The app target's bundle id, exactly (capitals matter). Or pass `--bundle-id`. |
| `ASC_KEY_ID` | App Store Connect > Users and Access > Integrations > **Team Keys**. Create one with the **Admin** or **App Manager** role (Developer cannot create versions or submit). |
| `ASC_ISSUER_ID` | Shown above the key list on the same page. One per team. |
| `ASC_KEY_PATH` | The `AuthKey_<id>.p8`. Apple lets you download it **once**, at creation. Lost it: revoke and make a new key. `cpm creds` copies it into `~/.config/cpm/<project>/keys/`. |
| `ASC_TEAM_ID` | Optional. Only asked when the app target has no `DEVELOPMENT_TEAM`. |

Environment variables of the same names win over the store (CI). Needs
`pip3 install 'pyjwt[crypto]' certifi` in the Python that runs `cpm`.

## Commands

```bash
cpm appstore status                           # versions + states, open submissions, recent builds (read-only)
cpm appstore version                          # app target's MARKETING_VERSION (offline)
cpm appstore build-number                     # highest uploaded build + 1
cpm appstore release                          # dry run: checks + plan, changes nothing
cpm appstore release --commit                 # archive, upload, wait, attach, What's New, submit
cpm appstore release --commit --replace-in-review   # cancel what is in review, ship this instead
cpm appstore release --commit --archive <path>.xcarchive   # reuse an archive (after a timeout)
cpm appstore release --commit --skip-upload   # already uploaded: wait, attach, submit
cpm appstore release --commit --no-submit     # stop after attaching; submit by hand
cpm appstore release --commit --testflight    # archive + upload only: a TestFlight build, even while a version is in review
cpm appstore release --platform mac --commit  # Mac Catalyst build + macOS store version (run after iOS)
cpm appstore metadata --spec listing.json    # preview localized description, keywords and promotional text
cpm appstore metadata --spec listing.json --backup before.json --commit
cpm appstore submit --version 1.2.3 --build 42          # inspect an existing ready review basket
cpm appstore submit --version 1.2.3 --build 42 --commit # submit it without rebuilding or replacing assets
cpm appstore experiment --spec round.json [--out result.json] [--commit] # create/resume a draft screenshot test
cpm appstore product-pages --spec pages.json --out result.json [--commit] # localized campaign page drafts
cpm appstore page-artwork --spec artwork.json --out artwork-result.json [--commit] # draft CPP header/search and inherited previews
cpm appstore prices --spec ladder.json [--out ios.json] [--markdown table.md] [--commit]   # reprice from a spec
cpm appstore nominate [--spec nomination.json [--commit [--submit]]]   # featuring nomination: list, draft, submit
cpm appstore accessibility [--spec a11y.json] [--commit [--publish]]   # Accessibility Nutrition Labels per device
```

Discovered, overridable: `--repo` (git toplevel), `--workspace`/`--xcodeproj`
(the only one; not `--project`, which `cpm` reads as the credentials project), `--scheme` (named after the project, or the only shared one),
`--team-id` (the app target's `DEVELOPMENT_TEAM`), `--notes-dir`
(`<repo>/release-notes`), `--build-dir` (`<tmp>/cpm-appstore/<scheme>`).
`--no-em-dash` refuses What's New containing an em dash (house style).

## Order

1. Bump `MARKETING_VERSION` on the app target in Xcode. That is the only place.
2. Write `release-notes/<version>/en-US.txt` (required, the fallback for every
   store locale) plus `<locale>.txt` or `<language>.txt` for others. Max 4000
   characters each; user-facing words, no internals.
3. `cpm appstore release` and read the plan: version, build, scheme, team, which
   store version it will reuse, rename or create.
4. `cpm appstore release --commit`. Processing takes 5 to 45 minutes; it waits.
5. `cpm appstore status` to confirm `WAITING_FOR_REVIEW`.

Never run `--commit` on an agent's own initiative: it builds, uploads and submits.

## Localized listing text and an existing review basket

`metadata` accepts JSON with `bundleId`, `platform`, `version`, and `localizations`.
Each locale key contains any of `description`, `keywords`, `promotionalText`.
It updates only those fields on existing locales, with no fallback translation,
build attachment, image change or automatic submission. The version must be
editable or `READY_FOR_REVIEW`. `--commit` requires a fresh backup path; it saves
the original locale records, checks for concurrent text edits, and reads back
each patch. Keep the reviewed spec in the app repo and backups outside it.

For search, use relevant native-language terms and avoid repeating the app name,
keywords already in the title/subtitle, competitor brands or duplicate terms.
Use plain text descriptions with natural search phrases and accurate features.
Promotional text supports conversion; Apple says it does not affect search ranking.
Validate description at 4,000 characters, promotional text at 170 characters,
and keywords conservatively at 100 UTF-8 bytes, per the
[platform version reference](https://developer.apple.com/help/app-store-connect/reference/app-information/platform-version-information).
Apple's [product page guidance](https://developer.apple.com/app-store/product-page/)
describes keyword selection and promotional text. Do not claim measured search
volume or ranking gains without data.

When the user has already added a version for review, `submit` verifies the
explicit version and valid attached build, finds its ready basket, and refuses
extra/unrelated items. Run its dry run before `--commit`, then check `status`.
It does not create a basket, edit text, attach builds or cancel another review.

## Accessibility Nutrition Labels (`accessibility`)

Per device family, the features people can use for every common task:
voiceover, voice_control, larger_text, dark_interface,
differentiate_without_color, sufficient_contrast, reduced_motion, captions,
audio_descriptions. The spec lists only what is supported; the rest is declared
unsupported, and device families not in the spec are left alone. `--commit`
writes DRAFT declarations and reads them back; `--publish` publishes each one,
which replaces the published declaration (it becomes REPLACED). No review.
Claim nothing you have not walked with that feature on; a wrong claim is worse
than none, and accessibility is one of Apple's featuring factors.

## Screenshot theme tests (`experiment`)

Product Page Optimization supports at most three treatments against the original
page per test. Apple also refuses a second draft while one is in
`PREPARE_FOR_SUBMISSION`. Prepare later rounds locally and create them when the
existing round is finished, with one running at a time.
Keep app captures, captions and ordering identical when testing artwork colours;
an artwork theme does not prove that the pictured app UI uses that theme.

The experiment JSON names `bundleId`, `name`, `platform: "IOS"`,
`trafficProportion` and `treatments`. Each treatment has a unique `name` and
`screenshots: [{"locale":"en-US","display":"APP_IPHONE_67","folder":"shots"}]`.
Folders resolve relative to the JSON. All treatments target the same locales and
display sizes. With three treatments and 75% traffic, each treatment gets 25% and
the original gets 25%.

Run the dry run before `--commit`. The command creates only drafts, requires a
live iOS version, refuses a started/submitted test, and resumes only matching
named drafts whose screenshot order and checksums match a prefix of the local
files. It reads every uploaded file back and requires `COMPLETE`. Apple populates
new treatment localizations with copies of the live screenshot sets. To replace
these, use `--replace-inherited`: it checks that draft and live IDs differ and
that filenames, sizes and checksums match before deleting only those draft
copies. At `UPLOAD_COMPLETE`, Apple may return a null checksum; wait for
`COMPLETE` before comparing hashes rather than uploading the file again.
The live set is read back afterward. The command never changes the app
version, original page or review basket. If a PUT is interrupted, the final asset may remain `AWAITING_UPLOAD`. The
command checks the prior file prefix, name and byte count before resuming that
reservation. Apple may omit transfer URLs on GET; then only that verified empty
reservation is replaced. Uploaded or processing files are never reset. Transfer
PUTs retry transient network failures without creating duplicate reservations.

Start the draft in App Store Connect after its assets pass review. If screenshots
show an upcoming feature, wait until that app version is live. Releasing new
control-page artwork during a test can confound the results. A test may run for
up to 90 days; use Apple's conversion-rate confidence before applying a winner.
See [Apple's test setup](https://developer.apple.com/help/app-store-connect/create-product-page-optimization-tests/create-a-test/).

## Localized custom product pages (`product-pages`)

Use separate pages when campaign links and reporting need separate identities;
a single page can also contain multiple localizations. The visitor's storefront
and language settings select the localization: a campaign page name or `ppid`
does not force a language. Include the app's primary locale as fallback.

Every custom-page locale must already exist on the source app version. Apple
returns 409 if a compound page creation requests a language absent from that
version, even when it is listed among supported App Store languages. This is
an Apple constraint, not just the tool's preflight guard. Add the language to an
editable app-version draft first, then use that version as the page template.
Do not relabel translated screenshots as the primary language to bypass this.
If only some requested pages meet the prerequisite, finish and verify those
with a reduced spec, and retain the other page specs as pending. A report saved
before a later page fails is incomplete; rerun the ready subset for checksum
verification before reporting success.

The JSON specifies `bundleId`, `sourceVersion`, `platform: "IOS"`, and `pages`.
Each page has `name`, `campaignLocale`, and `localizations`; each locale has
`locale`, `promotionalText` (at most 170 characters) and
`screenshots: [{"display":"APP_IPHONE_67","folder":"shots"}]`.
Folders resolve relative to the spec. Existing matching named pages are resumed
only if they have a single `PREPARE_FOR_SUBMISSION` version. No approved page,
app version, review basket or campaign is changed or submitted.

Creating a page requires a compound request: include the new page version and
its localizations using temporary IDs and `included`, even when using
`appStoreVersionTemplate`. Omitting these relationships returns 409. A version
awaiting review can be used as an API template; this does not alter its review.
The copy is checked against local file hashes. Unknown remote files abort;
only distinct, proven inherited copies can be replaced. Matching assets are
reused and screenshot order is explicitly restored after additions. The result
records URLs, IDs, localized text, processing states and checksums. A report
with `allAssetsVerified: false` is pending, not a successful asset verification.

**A black summary thumbnail does not prove the entire page is black.** The
template copies screenshot sets for other device sizes, preview videos, and
header/search creative placements too. `product-pages` replaces only the
explicit screenshot sets in its spec. Inspect every copied set and the locale's
`placements` relationship. The default medium Dynamic Island iPhone tab is
`APP_IPHONE_61` (1206x2622 or 1179x2556); it can display inherited light images
while the large `APP_IPHONE_67` set is black. Replace the medium set and any
inherited 6.5-inch, Duo or iPad sets when making a consistent theme page.

Use `page-artwork` for existing CPP drafts. Its JSON specifies `appId`,
`versionId` (the CPP version), `localeId`, `sourceLocaleId`, and `creatives`:
`[{"placementType":"PRODUCT_PAGE_HEADER_ASSET","file":"header.png"},
{"placementType":"APP_STORE_SEARCH_RESULTS_ASSET","file":"search.png"}]`.
This command accepts 3840x1646 headers and 3840x2560 search PNGs. Set
`removeInheritedPreviews: true` to remove copied videos from this draft.
Run the dry run before `--commit`. It uploads to Asset Library, then replaces
only this draft's proven inherited placements; shared library images and live
placements are retained. It refuses unknown custom artwork, restores an old
placement if replacement fails, verifies image references and reads the source
placements back. A processing timeout is resumable; do not upload duplicates.
Library images have no source checksum field: the report records local SHA-256,
uploaded image IDs and Apple processing state, not a remote checksum claim.

Pages require Apple review before becoming usable destinations. Keep pages
showing an upcoming feature as drafts until that version is live. Creating a
page does not configure an ad network; verify the destination support for the
specific campaign type before using the generated URL. Apple's
[custom page guidance](https://developer.apple.com/help/app-store-connect/create-custom-product-pages/configure-multiple-product-page-versions/)
describes localization, URLs and review.

## Featuring nominations (`nominate`)

Tell Apple's editors about a launch or a big update. The spec (format in
`toolkit/services/appstore/nominate.py`) names the type (`APP_ENHANCEMENTS`,
`APP_LAUNCH`, `NEW_CONTENT`), the date it goes live, a description, notes,
device families, locales (upper case: `EN-US`, `ZH-HANS`, `AR-SA`, `HI`) and
supplemental links. `--commit` saves a DRAFT and reads it back; only `--submit`
sends it to Apple. A submitted nomination is never changed. Drafts are matched
by `name`, so a rerun updates the same draft. One developer account can hold
several apps' nominations: the command reads only those whose `relatedApps`
is this app. Apple asks for two weeks' notice for an update and three months
for a launch; the dry run warns when the date is closer.

## Repricing (`prices`)

The spec (format in `toolkit/services/appstore/_prices.py`) names a base price in
one territory that Apple's equalizations carry everywhere else, hand-set
territories, an optional intro offer (exact prices, or the point nearest a fraction
of the list price, with a discount range to flag), an optional instalment plan, and
in-app purchase schedules. The dry run reads every price point it needs (a full
fraction-of-list run takes about two minutes) and prints the point each territory
gets; `--out` saves them for `cpm play prices --match`.

- **One intro offer per territory.** Apple refuses an overlapping one, so `--commit`
  tries the new offer first and deletes the old one only when the create is refused,
  then creates again at once; a second failure restores the old offer.
- **Existing subscribers.** `preserveCurrentPrice: true` keeps them on their price.
- **Instalment plans.** A yearly can carry a MONTHLY plan type (pay monthly for a
  year). Its prices and intro offers are separate records (`planType`); repricing
  only the up-front plan leaves the instalment one at the old price.
- **IAP schedules.** One POST replaces the whole schedule: name every manual
  price; the rest become automatic from the base territory.

## Traps

- **READY_FOR_REVIEW is not a submitted review.** The user may have clicked Add
  for Review without Submit. Text is still editable. Use `metadata` and then
  `submit` for a metadata-only finish; `release --replace-in-review` would cancel
  the existing basket unnecessarily.
- **GET reviewSubmissionItems/{id} returns 403.** That resource's instance
  route does not support GET. Read `/v1/reviewSubmissions/{id}/items` with
  `include=appStoreVersion` and inspect each item's relationship. Never assume
  a nonempty basket contains the intended version.

- **Upload rejected as a duplicate, after a full archive.** The project pins
  `CURRENT_PROJECT_VERSION` and nothing bumps it; or a local counter or CI run
  number drifted from what Apple accepted. Ask App Store Connect
  (`build-number`); never count. Sort builds numerically: the API's `version`
  is a string, so 9 sorts after 100.
- **Processing fails over an extension's version.** Widgets, watch apps and
  notification extensions drift (app 1.0.96, widget 1.0.7) and Apple requires
  every embedded bundle to match the app. `release` forces `MARKETING_VERSION`
  and the build number onto every target at archive time. When reading the
  version, match the bundle id with its trailing `;`, or `com.x.App` also hits
  `com.x.App.Widget` and returns the stale number.
- **Processing rejected by email, then the next run hangs.** Apple can refuse a
  build while processing it (an "Action needed" ITMS email, e.g. ITMS-90626: an
  App Intent description may not name a device such as "iPhone"). That build is
  never listed by the API, so `release` waits until it times out, and the next
  run picks the same number again. Fix the cause, then pass
  `--build-number <rejected + 1>`.
- **Re-run uploads the same build twice.** A build still processing is invisible
  to the builds API. Apple's "redundant binary" / "already been used" rejection
  means the first upload landed; `release` treats it as success and waits.
- **Store version string drifts from the binary** (store 1.0.70 carrying build
  1.0.106). `release` renames the editable store version to the marketing version.
- **A version already in review blocks the release.** Without
  `--replace-in-review` it stops and says so. With it, the review submission is
  cancelled (the queue position is lost) and the version becomes editable
  asynchronously, so it polls before reusing it.
- **Export-compliance prompt stalls processing.** Set
  `INFOPLIST_KEY_ITSAppUsesNonExemptEncryption = NO` on the app target when the
  app only uses exempt encryption (HTTPS), and it never asks.
- **Codesign fails with odd xattr errors.** Derived data inside an iCloud-synced
  folder picks up file-provider attributes. The build dir defaults to the temp
  dir for that reason; keep it off iCloud.
- **Archive exits 65 with nothing useful.** The SDK is older than the APIs the
  app uses (availability checks do not help when symbols are missing from the
  SDK). The archive log is filtered to `error:` lines; check `xcodebuild -version`.
- **Token rejected.** ES256 JWT, `aud` `appstoreconnect-v1`, header `kid` =
  key id, lifetime at most 20 minutes, clock in sync.
- **CI cannot `pip install`** on macOS runners (PEP 668, Homebrew Python). Use a
  venv, not `--break-system-packages`.
- **The Mac stops shipping and nobody notices.** A Catalyst app has a separate
  macOS store version, builds and review submission; an iOS-only release never
  touches them, and the Mac page quietly ages (one app ran 2.5 months behind).
  After each iOS release run `release --platform mac` and check `status --platform MAC_OS`.
  The Mac build may repeat the iOS number (`--build-number`), checked against Mac builds only.
- **Upload log warns about missing dSYMs** for a prebuilt binary framework. Often
  harmless and not fixable on your side; the build still processes.

- **A checksummed PNG fails only in the built app.** Xcode rewrites loose PNG
  resources during its copy phase. Package integrity-checked bytes with an opaque
  extension and decode by content; verify the asset in the built app and archive.
