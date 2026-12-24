# Komori design principles

One napplet instance gets one native window. A person reading a feed, watching
relays and playing music should be able to see all three, give one more room
and close it without interrupting the others.

This is the product direction. See the [current scope](../README.md) for what
runs today. The [Aurora Black study](VISUAL_DESIGN.md) illustrates these
principles. Its measurements, sample widgets and shortcuts are examples.

The inspector has a session list and Static, Floating and Collapsed bar
modes. See [desktop controls](../desktop/README.md#compare-inspections-in-separate-windows).
Automatic tiling, workspaces and napplet permissions remain design goals.
This mapping comes from source. See [verification](VERIFICATION.md) for
observed behavior.

## Give space to the work

- **Tile on open.** The first window fills the workspace. The second opens
  beside it. The third can stack beside the main window. Preserve the main
  task and the user's split proportions where space permits.
- **Keep each window useful.** When another split would hide essential
  controls, offer another workspace or a way to scroll between windows.
  Keep unrelated desktop windows where the user put them.
- **Make layout changes reversible.** Let people resize a split, swap windows
  or float a tool. Focus mode enlarges one window. Leaving it restores the
  arrangement. Closing a tile gives its space back to its neighbors.
- **Show what has focus.** Give the active window a fine edge and identify
  it in the window list. Keep keyboard focus visible inside the window too.
  When a window closes, return focus to a surviving neighbor. With no windows
  left, make Open easy to find.

## Put each control where people look for it

| If someone wants to… | Put it here |
|---|---|
| Open a napplet, change workspace or arrange windows | Compact shared bar |
| Check one status or adjust one setting | Small popover beside that widget |
| Find a running instance, review requests or customize the workspace | On-demand session drawer |
| Read a thread, inspect a map or control playback | The napplet's own window |
| Decide whether a particular build may act | A distinct Komori prompt naming the requester |

Let the bar float in groups, sit flush against the screen or collapse to a
handle. Keep the same command order in every presentation. Let people change
height and choose widgets independently of the theme. Avoid duplicating
desktop tools already in view. Temporary panels should leave tile sizes alone.

A titleless window still needs a name and an obvious way to move, resize,
focus and close it. Offer compact and full title bars. Keep essential commands
reachable by keyboard and pointer with the panel collapsed and optional
widgets hidden. Never require hover to discover the only way back.

## Navigate by keyboard

Every frequent task should work without reaching for the pointer. Give
window navigation a deliberate entry key and a visible exit. While writing
in a napplet, letters, arrows and editing shortcuts belong to that napplet.
Keep existing desktop and [inspector shortcuts](../desktop/README.md) intact.

- **Follow the layout.** Move to the nearest window in the chosen direction.
  Stop at the edge. Keep the selected napplet when swapping tiles. Resize in
  small repeatable steps. Use the window list when targets overlap.
- **Make shortcuts discoverable.** Show the active selection and available
  commands while navigating. Include a searchable launcher and a keyboard
  guide reachable from the screen. Let people rebind conflicts. Support arrow
  keys regardless of keyboard layout.
- **Keep a return path.** Tab and Shift+Tab follow the visual order. Escape
  dismisses the innermost temporary view and returns focus to its opener.
  When the opener disappears, choose a visible neighbor or Open.
- **Separate navigation from decisions.** Finding a request never approves
  it. Never bind a general window shortcut to Allow or Quit.

See [keyboard navigation in the study](VISUAL_DESIGN.md#keyboard-navigation)
for example bindings. The behavior matters more than a particular key.

## Keep identity and decisions clear

Distinguish two windows of the same napplet in the running list. When opening
another copy, make the choice between showing the existing window and
starting a new instance explicit.

A pending request deserves attention without taking focus from another task.
Keep a marker visible even when the bar collapses. Review must show which
instance and build asked, what it wants and for how long. Start on Deny.
Switching windows, arranging tiles or dismissing a prompt never grants access.
When the requester closes or reloads, withdraw the old prompt.

Keep failures local. Name the affected napplet, explain what stopped and offer
a concrete recovery action. A failed launch must leave existing windows usable.
Show technical detail on demand.

## Give color a job

Start with **Aurora Black**. Use near-black surfaces, mint for focus and a
separate attention color. Pair color with a shape, label or count. Reserve
synthwave gradients and pixel art for wallpaper, illustrations and media.
Keep the bar legible against a plain background or a busy skyline. Napplets
retain their own typography and colors.

Use the system sans for controls. Prefer short labels and regular weight.
Reserve semibold for names and selection. Use tabular digits where values
change. Avoid display headlines and repeated titles. Make room for larger
text by hiding optional readouts before compressing controls.

Use motion to show where a window went. Respect reduced motion. Theme changes
should preserve layout, focus and the meaning of every control. Additional
palettes and accent editors can wait.

## Review a design change

1. Open three napplets. Resize, swap, focus and return. Can you tell where
   each went and which one receives the next key?
2. Collapse the bar and hide optional widgets. Can you find a window, review
   a request and close a specific instance without a mouse?
3. Leave a request pending and work in another window. Close the requester.
   Does the marker disappear while the other task continues?
4. Try a narrow display, 200% text, high contrast and reduced motion. Can you
   still identify the focused window, read the decision and reach every action?

Use the [interactive study](design-study.html) to discuss appearance and
interaction. Check actual window behavior and accessibility in the product.
