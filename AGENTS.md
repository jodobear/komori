# Working on applecider-uzel

Use shared [contribution, API and review rules](https://github.com/jodobear/rustic-applesauce/blob/master/CONTRIBUTING.md#review), [checks](https://github.com/jodobear/rustic-applesauce/blob/master/CONTRIBUTING.md#checks) and [incremental delivery](https://github.com/jodobear/rustic-applesauce/blob/master/docs/PRODUCT.md#incremental-delivery). Keep local caller priorities below.

Apply shared [parallel-work safety](https://github.com/jodobear/rustic-applesauce/blob/master/AGENTS.md#parallel-development): one writer per checkout, separate Cargo targets, integrate only released commits, rerun affected checks after integration. Apply shared [recurring-failure prevention](https://github.com/jodobear/rustic-applesauce/blob/master/AGENTS.md#while-working): assign one prevention owner per recurring failure. These links import only these safety rules; use this repo's commands and local trust guidance.

## Executable acceptance

Before features, define permanent independent [executable acceptance](https://github.com/jodobear/rustic-applesauce/blob/master/docs/TESTING.md#executable-behavior). Use local cases below. Keep unsupported behavior visible; preserve app priorities and architecture choices within observable acceptance.

## First caller checks

Start headless with two grants and distinct relay permissions. Check cached results and diagnostics as well as network requests. Revoke one grant during a request. Verify pending work stops, queued and late callbacks cannot reach a reopened grant and the sibling continues.

Before adding desktop UI, exercise suspend, reconnect and shutdown through public handles. Measure whether timers and cancellation progress during verification bursts. Keep authority in the host.

## SDK changes

First scripted host slice uses pinned public SDK. See [host replay](docs/host-replay.md) for commands and remaining gates. Define first future scenario in [grant acceptance](docs/grant-acceptance.md). Examples specify intent; checker controls cannot establish implementation coverage. Once app execution exists, document commands and join [downstream replay](https://github.com/jodobear/rustic-applesauce/blob/master/docs/TESTING.md#downstream-replay). Run unchanged cases against the pinned and reviewed candidate SDK. If this repo has no SDK dependency, run the candidate client against the same scripts. Verify the revisions and nonzero test counts. Keep private results here.
