# Working on applecider-uzel

Use shared [contribution, API and review rules](https://github.com/jodobear/rustic-applesauce/blob/master/CONTRIBUTING.md#review), [checks](https://github.com/jodobear/rustic-applesauce/blob/master/CONTRIBUTING.md#checks) and [incremental delivery](https://github.com/jodobear/rustic-applesauce/blob/master/docs/PRODUCT.md#incremental-delivery). Keep local caller priorities below.

## Executable acceptance

Before features, define permanent independent [executable acceptance](https://github.com/jodobear/rustic-applesauce/blob/master/docs/TESTING.md#executable-behavior). Use local cases below. Keep unsupported behavior visible; preserve app priorities and architecture choices within observable acceptance.

## First caller checks

Start headless with two grants and distinct relay permissions. Check cached results and diagnostics as well as network requests. Revoke one grant during a request. Verify pending work stops, queued and late callbacks cannot reach a reopened grant and the sibling continues.

Before adding desktop UI, exercise suspend, reconnect and shutdown through public handles. Measure whether timers and cancellation progress during verification bursts. Keep authority in the host.

## SDK changes

Planning only. No runtime, SDK dependency or app suite yet. Define first future scenario in [grant acceptance](docs/grant-acceptance.md). Examples specify intent; checker controls cannot establish implementation coverage. Once app execution exists, document commands and join [downstream replay](https://github.com/jodobear/rustic-applesauce/blob/master/docs/TESTING.md#downstream-replay). Run unchanged cases against the pinned and reviewed candidate SDK. If this repo has no SDK dependency, run the candidate client against the same scripts. Verify the revisions and nonzero test counts. Keep private results here.
