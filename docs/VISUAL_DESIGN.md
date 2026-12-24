# Aurora Black

See [design principles](DESIGN.md) for the intended experience.
Open [the study](design-study.html) locally in a browser. Three drawings
represent separate napplet windows. Orbit shows a feed, Atlas maps
relays and Wave plays a track. All data, requests and playback are simulated.
No network, persistence or desktop changes.
See the [design principles](DESIGN.md) for which controls exist in the inspector.

**Try the panel first.** Switch Floating to Static, then Collapse. Hover or
click the handle, or press F6 inside the study. The panel opens over the tiles.
Try the layout icon, activity trace, bell and rightmost drawer. Customize changes
height, widgets, gaps and title bars. The controls below the scene belong to
the study only.

## Keyboard navigation

Press **F6** in the study, or click **Keys** if the browser reserves F6.
A strip names the selected window. Try Right, Down, Enter on the initial wide
layout to reach Wave. Press F6 again, then O, type Orbit and press Enter.

| While the strip is visible | Action |
|---|---|
| Arrows or H J K L | Select left, down, up or right. Stop at the edge. |
| Shift + Arrow | Swap with a neighboring tile. Selection follows the napplet. |
| Ctrl + Arrow | Move the vertical or horizontal split on wide tiled layouts. |
| 1, 2, 3 | Select a workspace. |
| T, V, F | Tile, float or toggle Focus. |
| O, W | Search napplets or list running windows. |
| S, P | Open the session drawer or requests. Review remains a separate step. |
| ? | Show or hide the key guide. |
| Tab | Move into the panel. Continue with Tab or Shift+Tab. |
| Enter or F6 | Switch to the selection. |
| Escape | Return to the starting selection. Keep any swaps or resizes. |

In search, use Up and Down to browse matches. Enter in the field opens the
first match. Escape closes search. The strip has no timeout. Its single-key
commands stop when focus leaves it. No desktop shortcuts change.

## What the videos changed

These examples informed the layout. Shortcuts, reveal behavior and timing are
choices for this study.

| Reference | Visible detail | Komori choice |
|---|---|---|
| [Hyprland setup, 0:11](https://www.youtube.com/watch?v=BcumvCJYtIA&t=11s) | 0:11 has separated clusters. At 0:13 menu and desktops sit left, tasks and narrow readouts right. Picker at 0:15. At 0:17 a short title sits alone in the middle. At 0:21 one thin bottom strip spans the screen. | Group related controls. Allow empty space between groups. Keep layout, visibility and colors independent. |
| [First rice, 0:05 to 0:14](https://www.youtube.com/shorts/XQML01w-NIM) | Top line stays small through floating and four-pane views. A visualizer and clock each occupy a pane. At 240 × 426 only composition is reliable. | Give substantial tools their own window. Show a compact status in the bar. |
| [Famfam, 0:28](https://www.youtube.com/watch?v=j_eCc8s1v3M&t=28s) | Full-screen player at 0:28. At 0:30 and 0:32 the open drawer covers the right edge. Quick switches precede player, sliders and notifications. Workspace marker remains visible. | Put frequent actions above the window list. Keep secondary settings behind one command. Opening a temporary drawer preserves tile sizes. |
| [Monasm, 0:48](https://www.youtube.com/watch?v=9nTUgR4GP_o&t=48s) | Network menu at 0:48, shorter at 0:50. At 0:52 the same corner holds a much taller status panel. At 1:08.5 the panel overlaps only part of the large right tile. | A widget opens its own small popover. The drawer gathers cross-window actions. Neither rearranges the desktop. |

The [creator-linked copy](https://github.com/ViegPhunt/Arch-Hyprland#videos)
provided the Famfam reference. Artwork in the study is original.

## Panel behavior

| Study preset | Resting state | On interaction |
|---|---|---|
| Floating | Three inset groups, 30 px high. Center stays on the screen midpoint. | Popovers open below their group. Width pressure hides optional modules first. |
| Static | Continuous edge, 24 px high. Same commands and order. | Tiles use the remaining work area. No gap between panel and screen edge. |
| Collapse | Center handle with pending marker. More working height. | Hover, click or F6 reveals the floating controls. Keep open through focus or popover use. Escape closes the current layer. Temporary reveal never resizes tiles. |

Values use logical pixels. Study remembers 24 to 40 px height per preset until
reset. Allow extra room for text scaling and touch targets.

| Slot | What belongs there | Action |
|---|---|---|
| Left | Launcher, occupied and selected workspaces, layout, optional running icons and focused name | Open or show a napplet, switch group, promote by swapping, close a specific instance. |
| Center | Clock and optional date | Secondary time details. Hide date first. Drop clock when essential controls need room. |
| Right | Optional activity, scratchpad, relay status and audio. Always retain requests, settings and session entry. | Small popover for one tool. Bell goes to review. No approval buttons in the panel. |
| Drawer | Layout shortcuts, running instances with workspace, Open, requests, scratchpad, panel settings | Overlays the session. Closing drawer leaves napplets alone. |
| Native request | Requester, verified build, exact action, lifetime, Deny and Allow once | Default focus Deny. Dismiss leaves pending. Closing requester withdraws it. No approval by focus, timeout or layout change. |

The narrow study hides optional controls first. Never shrink tap targets to squeeze
in telemetry. A dot indicates attention. Provide count and name to assistive
technology. Keep requests reachable even with every optional module off.

## Windows and type

One active 1 px mint edge. Quiet inactive boundaries. Hide repeated title bars
in the study. Offer 26 px compact and 36 px full strips. The session list
keeps Show and Close available with title bars hidden.

Drag either split on wide layouts or focus it and use arrow keys. Float lets
the user drag the top content row. Exit Focus with Escape or select Focus
again to return to the previous tiled or floating arrangement.
The narrow study stacks three windows. Layout transitions take 155 ms.
Reduced motion makes them immediate.

Use system sans at normal weight. Reserve semibold for selected text and primary
names. Study uses 12 px panel labels, 13 to 14 px content, tabular digits for
timers. No display type, letter-spaced headings or decorative terminal copy.
Honor desktop text scale. Keep status legible without color.

## One palette now

| Role | Value | Use |
|---|---|---|
| Window / panel | `#080A11` / `#090C15` | Opaque near-black surfaces |
| Text / secondary | `#F3F6FF` / `#98A4B9` | Names, labels and metadata |
| Focus | `#64EADC` | Active edge, selected workspace and controls |
| Attention | `#F494CE` | Pending marker paired with count and request name |

Keep synthwave color in wallpaper, pixel art and media. Let the host stay dark.
Each napplet keeps its own typography and colors. Defer Breeze, pure black,
light, alternate accents and theme tooling. Keep color choices independent of
sizing and layout.
