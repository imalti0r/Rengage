# Engage timing probes and the experimental high-refresh cap

Status: experimental, opt-in, not a release feature. Nothing here changes a default run,
and no claim about gameplay timing at 90 or 120 fps is made — see "What is missing"
before treating any number below as evidence.

## What the shipped runtime does

Engage keeps Unity's own clock. The port's frame-rate patch table
(`recomp/patches-engage-v200.txt`, set `fps60`) only makes Unity store a vsync count of
1, so the game's `GameTime.VsyncFixedCount` readers advance one 60 Hz tick per frame.
The host never writes a frame step for Engage unless the fixed step below is on:
`frame_step_init` in `runtime/frame_rate.c` returns before the patch-page step, and
`frame_step_realtime` is 0 for Engage unless the experimental cap below is on.

So on Engage the host controls one thing only: the pacer in `runtime/nvn_api_obj.c`
(`present_period`), which decides when the presented image is scheduled relative to the
previous one. With the real-time step off it holds each frame to `interval / 60 s`.

That is why the normal selection is 30 or 60 and nothing else: the guest's clock and the
pacer have to agree, and only the 30/60 patch pair is guarded by build ID and expected
instruction bytes.

## ENGAGE_TIMING_TRACE=1

Set the environment variable to `1` and the port logs one line per 120 presents, on the
presenting guest thread, from `timing_report` in `runtime/frame_rate.c`:

```
engage timing: measured 120 presents in 1.012 s (117.6 fps), host spacing mean 8.50 ms
<8/8-12/12-18/18-25/25+ 0/118/0/0/1, pacer scheduled 0.992 s; estimated guest step
2.000 s (1.977 s per wall s) from present interval 1
```

With the fixed step on the same line says `scheduled guest step 1.333 s (1.008 s per wall
s) from scheduled steps, last 0` instead.

The boundary is `frame_step_present`, called from `nvnQueuePresentTexture` with the
display time the pacer scheduled and the window's present interval. That is a real
observed boundary: it runs once per present, on the guest thread, with both values
already computed by code that ships in a normal run.

Measured (host facts, usable as evidence):

- presents counted at that boundary;
- host time (`kern_now_ns`) at the first and last present of the window, and the spacing
  between consecutive presents, bucketed at 8/12/18/25 ms;
- the pacer's own scheduled span between the window's first and last display time;
- with the fixed step on, the step the host scheduled for each frame — the line then says
  `scheduled guest step` and `from scheduled steps, last N`.

Estimated (not evidence):

- "guest step" — with the fixed step off, the sum of the present intervals divided by 60.
  It is what the shipped controller asks for, not what Unity's clock actually advanced. It
  is labelled `estimated` in the line and it must not be quoted as measured game speed.
  With the fixed step on the same field is a scheduled count instead, and the separate
  `engage fixed step` line reports what the guest answered (see below).

The window counts its first present and reuses the closing present as the next window's
first, so no present is counted twice or dropped. A display time or host time that goes
backwards restarts the window instead of producing a negative interval. Nothing is
allocated and the switch is read once, so a run without the variable pays one cached
integer test per present.

## ENGAGE_EXPERIMENTAL_FPS=90 or 120

Environment-only, Engage-only, startup-only. `engage_experimental_hz` in
`runtime/frame_rate.c` reads it with `getenv` (never `engage.ini`), and
`frame_limit_live` raises the pacer cap from 60 to the switch's value:

| Selection (`TOTK_FPS_LIMIT` / menu) | `ENGAGE_EXPERIMENTAL_FPS` | Cap |
| --- | --- | --- |
| 30 | anything | 30, unchanged, no set change |
| 60, unset, `display`, out of range | unset or empty | 60, unchanged |
| 60, unset, `display`, out of range | `90` | 90 |
| 60, unset, `display`, out of range | `120` | 120 |
| any | any other value | 60, with a log line |

The value must be digits only, so ` 90`, `90 `, `+90` and `120.0` are rejected and logged rather than
quietly accepted. An explicit 30 keeps the shipped whole-vsync pacing, so the switch cannot turn a 30 fps
session into a paced one. The set `fps60` stays on for every rate of 60 or above, which
is the existing rule. `engage_experimental_hz` (declared in `runtime/host.h`) returns the
cap in effect — 90 or 120 — and 0 when the switch is off, invalid, or the session is
TotK's; TotK never reads the variable.

The reason for startup-only is in the code already: Engage caches Unity's vsync count in
scene logic, so changing timing mid-session would leave the guest's clock and the pacer on
different periods. A change made after the first frame is therefore ignored, and the log
says "restart to change".

At 90 or 120 the pacer stops following the guest's interval (`present_period` returns
`frame_step_cap_ns`), so the frame rate is whatever the guest can produce up to that cap.
The guest's own clock is untouched by this switch alone: this is a pacer experiment, not
a timing patch, and it does not make Engage run at game speed 90 or 120. The fixed step
below is the separate switch that does.

## The Engage fixed step (`engage_fixed`)

At 90 or 120 presents per second the guest must still advance 60 ticks per second of
frames, so a count of one tick per frame would run the game 1.5 or 2 times too fast. The
patch set `engage_fixed` replaces the getter that reports the fixed count, and
`runtime/frame_rate.c` decides the value it returns, once per present.

Page layout (the contract between the two halves; bytes 0..83 stay as the other sets left
them):

| Offset | Size | Writer | Meaning |
| --- | --- | --- | --- |
| +84 | uint32 | host, per present | the step the next frame consumes: 0 or 1 60 Hz ticks |
| +88 | uint32 | guest getter | the value it returned; the host resets it to `0xffffffff` per present |

The decision is a rational accumulator: each present adds 60 and a step is due when the
sum reaches the requested rate. The first frame starts with one tick of credit, so the
pattern is `1,1,0` at 90 Hz and `1,0` at 120 Hz — exactly 60 ticks per second of presents,
never two in one frame. It runs once per present in `frame_step_present`, never in the
getter, so a getter that runs several times in one frame sees the same number every time.

`ENGAGE_TIMING_TRACE=1` also logs, per 120 presents, the frames the guest answered on:

```
engage fixed step: 120 presents at 90 Hz, 80 steps scheduled (expected 80);
guest consumed 1 on 80 and 0 on 40 frames, 0 unread
```

`scheduled` is host fact. `consumed` is the guest's own readback at +88, so it is the one
number here that shows the guest really ran the patched getter. `unread` counts frames the
getter did not answer on (a missing site, or a frame that never reached the getter); those
frames say nothing either way and are never folded into the zeros.

### When it is on

All of the following, decided once in `frame_step_init` before the first frame:

1. the build is Engage and its patch table has the `engage_fixed` set;
2. the environment sets `ENGAGE_VSYNC_TEST=1`;
3. `ENGAGE_EXPERIMENTAL_FPS` raised the pacer to 90 or 120;
4. `ENGAGE_FIXED_TEST` is not `0`.

Anything else switches the set off, which leaves the game's own getter code running: a
normal 30/60 run, a TotK run, a table without the set, and an A/B run with
`ENGAGE_FIXED_TEST=0` are all unchanged. `ENGAGE_FIXED_TEST=0` exists because the
comparison against the shipped one-tick-per-frame path is the only way to tell a timing
fix from a coincidence.

The generic Unity `fps60` path is untouched: `engage_fixed` is a separate set with its own
site, so the 30/60 pair keeps the code and the coefficients it shipped with. Scripted input
follows the schedule too: with the set on, `frame_step_ticks` and the world clock advance
by the scheduled step, not by the present interval, which still says 1 at those rates.

### What is still missing

The set needs its getter site — a build-ID and instruction-guarded entry in
`recomp/patches-engage-v200.txt` written by whoever owns that file. Until it is there the
set is absent, the runtime logs that and leaves the shipped getter alone. Even with it,
this fixes the fixed count only: `HubUtil`'s per-update speed, acceleration and turn rate
(the `fps60` coefficients) are derived for 60 Hz and are still wrong at 90 or 120, so
exploration movement, animation normalization and combat pacing need their own guarded
coefficients before any gameplay claim. Nothing here has been observed in a game run.

## What is missing before this can be released

The probes above are all the host can observe without touching the guest. Every item
below needs a real, verified guest hook — a build-ID-guarded site with expected
instruction bytes, in the same form as the `fps60` sites — and none of them exists yet:

1. **Unity's frame delta.** Nothing in `runtime/` reads Unity's clock; there is no
   `Time.deltaTime` or `GameTime` site in the Engage patch table. The fixed step above
   covers the fixed count only, so the "guest step" figure of the trace stays an estimate
   unless the fixed set is on.
2. **The frame-counted gameplay paths at a rate other than 30/60.** The `fps60` set halves
   speed and turn rate and quarters acceleration for
   `HubPlayerController.Tick`/`Persistent`. Those divisors are derived for exactly 60 Hz.
   At 90 or 120 they are wrong by construction, so exploration movement, animation speed
   normalization and anything else counted per update would need their own guarded
   coefficients. This is the main reason the cap is experimental.
3. **A guard for the rate itself.** The switch accepts only 90 and 120 to keep it out of
   the normal 30/60 pair, but there is no instruction-level check that Unity's internal
   tick length still matches the pacer at those rates. A verified site would make the
   claim testable instead of inferred.
4. **Combat and cutscene timing.** Even the 60 fps work has only an exploration-movement
   measurement behind it. Attack cutscenes, battle flow and movies have not been timed at
   any rate, and a pacer change is exactly the kind of change that would expose them.
5. **Long-session stability.** No run at 90 or 120 fps has been observed for more than a
   few seconds of game clock, so allocation, GC and audio interaction at those rates are
   unmeasured.

Until 1–3 are satisfied by verified guest hooks, treat `ENGAGE_EXPERIMENTAL_FPS` as a
measurement tool for finding those hooks, not as a setting to hand to players.

## Verification performed

Compiled and run on this checkout with the local clang:

- `runtime/frame_rate.c` compiles clean at `-O2 -Wall -Wextra` against `runtime/host.h`.
- `tests/engage_framerate_test.py` passes all 5 tests, including the standalone native
  startup test that links `runtime/frame_rate.c` on its own. That test covers
  `30/60/144/display/unset/invalid` and the 30↔60 restart behaviour, so the new switch is
  proven not to disturb any of them.
- A throwaway harness (outside the repository) covered the new paths with the Engage and
  TotK identities: `ENGAGE_EXPERIMENTAL_FPS` unset, empty, `90`, `120`, `61`, `abc`, `0`,
  ` 90`, `90 `, `090`, `+90`, `-90` and `120.0` against a 30, 60, unset, `display` and
  out-of-range selection, the exported `engage_experimental_hz` value, the pacer cap and
  the set `fps60` state; TotK with the switch set still ignores it and keeps its own
  limit; and `ENGAGE_TIMING_TRACE=1` printed a line at present 120 with measured presents,
  spacing histogram, pacer span and the estimate, including one deliberately late host
  frame.

Not performed: no game run. There is no extracted Engage content in this checkout, so
nothing here is an in-game observation, and no frame rate above 60 has been seen on
screen.

## Verification of the fixed step

`tests/engage_schedule_test.py` compiles the real `runtime/frame_rate.c` against stubs for
the settings reader, the patch sets, the patch page and the host clock, and simulates the
guest in the order the port sees it: the getter reads +84, then `frame_step_present`
collects the +88 readback and publishes the next frame. Twelve checks:

1. 90 Hz gives `110110110…`, 80 steps over 120 presents, and `frame_step_ticks` 80.
2. 120 Hz gives `10101010…`, 60 steps over 120 presents.
3. 1200 presents schedule exactly 800 ticks at 90 Hz and 600 at 120 Hz — no drift.
4. A getter that runs three times in one frame sees one number, and the pattern is
   identical to the single-read run: one decision per present.
5. `ENGAGE_VSYNC_TEST` unset, `0`, `yes` or `1 ` leaves the set off and logs why.
6. `ENGAGE_FIXED_TEST=0` leaves the set off.
7. 30 and 60 selections (including a 90 switch with an explicit 30 limit) leave it off.
8. The world clock advances by the scheduled steps.
9. `ENGAGE_TIMING_TRACE=1` prints the scheduled total, the expected total, and the frames
   the guest answered 1 and 0 on.
10. No trace line without the switch.
11. A build whose table has no `engage_fixed` set stays off.
12. TotK ignores all three switches.

What a pass means: the host publishes the right sequence and reads the guest's answer.
What it cannot mean: that the guest's getter site exists, that Unity's own clock follows
it, or that gameplay is correct at 90 or 120 — none of that is exercised here.
