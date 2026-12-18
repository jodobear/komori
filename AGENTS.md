# Working on applecider-uzel

Follow Applecider's [incremental delivery](https://github.com/jodobear/rustic-applesauce/blob/master/docs/PRODUCT.md#incremental-delivery) and [review rules](https://github.com/jodobear/rustic-applesauce/blob/master/CONTRIBUTING.md#review). Ship one usable caller behavior per step. Name expected results and cleanup before editing. Preserve behavior during replacements. Review redesign and performance changes separately.

- Keep one writer per checkout and separate Cargo targets. Stagger heavy checks if measurements show contention. Integrate only released commits and rerun affected cases after rebasing.
- Apply the [semantic and lifecycle checks](https://github.com/jodobear/rustic-applesauce/blob/master/docs/TESTING.md#behavior-across-implementations) to relevant changes. Record upstream omissions and intentional differences in the [shared inventory](https://github.com/jodobear/rustic-applesauce/blob/master/docs/NOSTR-FIELD-GUIDE.md#applesauce-capabilities).
- Save deterministic regressions and passing controls. When a failure class recurs, give one owner a preventive test or check. Add a scoped rule only when automation cannot observe it.
- Keep caller expectations independent. Show before and after evidence for removed coverage, changed snapshots, weaker assertions or benchmark baselines. Require independent review for those changes or any check exception.

## First caller checks

Start headless with two grants and distinct relay permissions. Check cached results and diagnostics as well as network requests. Revoke one grant during a request. Verify pending work stops, queued and late callbacks cannot reach a reopened grant and the sibling continues.

Before adding desktop UI, exercise suspend, reconnect and shutdown through public handles. Measure whether timers and cancellation progress during verification bursts. Keep authority in the host.

## SDK changes

When the first executable suite lands, document its commands and join [downstream replay](https://github.com/jodobear/rustic-applesauce/blob/master/docs/TESTING.md#downstream-replay). Run unchanged cases against the pinned and reviewed candidate SDK. If this repo has no SDK dependency, run the candidate client against the same scripts. Verify the revisions and nonzero test counts. Keep private results here.
