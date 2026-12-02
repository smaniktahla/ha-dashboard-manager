# HA Dashboard Manager
Rotate a Home Assistant browser through a playlist of dashboards with configurable display times.

Automatic kiosk rotation manager for Home Assistant. Rotate through dashboards on a per-dashboard timer, and manage the rotation from a UI. Includes a single, reusable nav overlay ([`navbar-card`](https://github.com/joseluis9595/lovelace-navbar-card)) with Previous / Play-Pause / Stop / Next / a live countdown / a jump-to-manager button — the exact same card pasted into every dashboard, toggleable per-dashboard from the UI. See [Nav overlay](#nav-overlay) for why this replaced two earlier approaches that didn't hold up.

## Features

- **Rotation** — timer-based, per-dashboard display times, auto-resumes after 5-minute pause (actually resumes the interrupted countdown, not a fresh one — see [Pausing rotation](#pausing-rotation-from-other-automations)), auto-starts on HA boot
- **Persistent config** — rotation list stored as plain text in `/config/dashboard_rotation.txt`, one dashboard per line; HA restores it automatically across restarts with no race condition and no 255-character limit
- **Dashboard picker** — enumerates all dashboards configured in HA; select from a dropdown to add to rotation. Only sees storage-mode (UI-created) dashboards — YAML-mode dashboards declared under `lovelace.dashboards` in `configuration.yaml` (like this one, and House Floorplan-style dashboards) don't show up in that dropdown at all, since they're never written to `.storage/lovelace_dashboards`, which is what the enumeration sensor reads. Add those via the "Add Dashboard Manually" form instead. HA's built-in panels (Energy, Map, Logbook, History, Calendar) aren't stored there either, so they come from a short editable `builtins` list in `dashboard_manager_persistence.yaml` and appear in the picker too (a built-in is skipped if a stored dashboard already uses its path).
- **Voice-launched dashboards** — give each dashboard a few spoken *topics* ("weather", "forecast", "energy"); when a voice query matches, the kiosk jumps to that dashboard for a short hold and then resumes rotation. One dashboard per topic, optional per-dashboard hold time, and *voice-only* dashboards that never appear in the rotation. See [Voice topics](#voice-topics).
- **Nav overlay** — `navbar-card`, one identical block pasted into every dashboard; Previous/Next read the same rotation list Dashboard Manager maintains, so there's no separate list to keep in sync. Toggle visibility per-dashboard from the "Nav Bar on This Dashboard" switch.

- **Independent kiosk rotations** — select a registered Browser Mod kiosk, start or stop its rotation, copy a playlist, and show the countdown for that kiosk. See [Multiple kiosks](#multiple-kiosks). ([#7](https://github.com/smaniktahla/ha-dashboard-manager/pull/7), [#9](https://github.com/smaniktahla/ha-dashboard-manager/pull/9), [#10](https://github.com/smaniktahla/ha-dashboard-manager/pull/10), [#11](https://github.com/smaniktahla/ha-dashboard-manager/pull/11))
- **Pinned views and kiosk effects** — hold a page with a [route override](#pinning-a-page-on-the-kiosk-route-override) or set per-kiosk dashboard transitions and display fades with the [Kiosk Effects](#kiosk-effects) card. ([#6](https://github.com/smaniktahla/ha-dashboard-manager/pull/6), [#14](https://github.com/smaniktahla/ha-dashboard-manager/pull/14))
- **Optional LCARS clock** — supply the theme's toolbar clock from Home Assistant with a shared 12- or 24-hour preference. ([#13](https://github.com/smaniktahla/ha-dashboard-manager/pull/13))

## Screenshots

![Kiosk Effects controls for dashboard transitions and screen fades](docs/kiosk-effects.png)

**Kiosk Effects** configures dashboard transitions, screen-off fade, wake offset, and wake fade-in per kiosk.

![Blank Add Dashboard Manually form with label, path, and display-time fields](docs/add-dashboard-manually.png)

**Add Dashboard Manually** adds a dashboard by path with a custom display time or as a voice-only entry.

## Dependencies (all via HACS)

| Component | Purpose |
|---|---|
| browser_mod | Navigate the kiosk browser for automatic (timer-driven) rotation |
| card-mod | UI card styling |
| navbar-card | Nav overlay — see [dashboards/navbar_card_snippet.yaml](dashboards/navbar_card_snippet.yaml) |
| custom:button-card | Toggle switch on the Dashboard Manager UI itself |
| auto-entities | Show individual kiosk switches in the manager dashboard |

## Installation

### 1. Copy packages

Copy the package files from `packages/` to `/config/packages/`:
- `dashboard_manager_core.yaml`
- `dashboard_manager_persistence.yaml`
- `dashboard_manager_rotator.yaml`
- `dashboard_manager_kiosk_management.yaml`
- `dashboard_shell_commands.yaml`
- `dashboard_manager_kiosk_effects.yaml` (optional - the per-kiosk [Kiosk Effects](#kiosk-effects) card)
- `dashboard_manager_voice.yaml` (optional - only needed for [Voice topics](#voice-topics) / `script.dashboard_show`)

Copy `dashboard_manager/kiosk_playlist.py` to `/config/dashboard_manager/`.
Copy `dashboard_manager/read_rotation.sh` there as well and make it executable (`chmod +x`) — the persistence sensor shells out to it.

Ensure your `configuration.yaml` includes:
```yaml
homeassistant:
  packages: !include_dir_named packages
```

### 2. Add the dashboard UI

Copy `dashboards/dashboard_manager_ui.yaml` to `/config/dashboards/`.

Add to `configuration.yaml` under `lovelace.dashboards`:
```yaml
lovelace:
  dashboards:
    dashboard-manager:
      mode: yaml
      title: "Dashboard Manager"
      icon: mdi:monitor-dashboard
      show_in_sidebar: true
      filename: dashboards/dashboard_manager_ui.yaml
```

### 3. Create a Long-Lived Access Token

The dashboard enumeration sensor reads `/config/.storage/lovelace_dashboards` via a `command_line` sensor — no token needed for that. The REST API is not used.

### 4. Set your browser ID

Set `input_text.dashboard_manager_target_browser` to the Browser Mod ID of
the kiosk using the original rotation. **Kiosk to manage** lists registered
browsers and selects which kiosk's controls are displayed. **Make selected
kiosk primary** changes the default source for inherited dashboard durations
and bulk additions.

### 5. Add the nav overlay to your dashboards

Install `navbar-card` via HACS (or manually — copy `navbar-card.js` to `<config>/www/` and register it as a Lovelace resource with URL `/local/navbar-card.js?v=<date-or-version>`, type `module`). **Always include a version query string on this URL** (e.g. `?v=2026-12-02`, bumped whenever you update the file) — a bare `/local/navbar-card.js` with no cache-buster means a kiosk that already cached an older copy has no reason to ever refetch it, so it can silently keep running stale JS indefinitely across reboots and reloads. Every other manually-registered resource in a typical HACS setup already follows this pattern (`...js?v=<hash>-v<version>`); `navbar-card` just isn't installed by HACS by default, so it's easy to install it without one. A kiosk stuck on stale `navbar-card.js` can look completely different from (and respond to nothing from) a kiosk running the current one, even though every dashboard pastes the identical card config.

Paste the card from [`dashboards/navbar_card_snippet.yaml`](dashboards/navbar_card_snippet.yaml) into every dashboard's view `cards:` list. It's the identical block everywhere — nothing to customize per-dashboard except changing the last route's `url` if your Dashboard Manager page lives somewhere other than `/dashboard-manager/0`. Read the comments at the top of that file first — panel views and `type: sections` views need small structural adjustments (wrap-in-a-vertical-stack, or add to a section instead of the top-level `cards:` list) that are explained and shown there.

### 6. Restart Home Assistant

After restart:
- Add dashboards via the UI; each change auto-saves to `/config/dashboard_rotation.txt` ~2 seconds later
- On the next boot the rotation list is restored automatically, and rotation auto-starts if it was enabled (and not paused)

## Multiple kiosks

The original rotation uses its configured Browser Mod target. It keeps the existing
manager controls, voice topics, route override, and navbar countdown. Each
additional kiosk runs its own rotation and can be turned on or off from
Dashboard Manager. It shares the primary playlist by default. Starting or
stopping an additional kiosk does not change the primary kiosk or any other
rotation.

1. In the kiosk's signed-in browser, open **Browser Mod** in the Home Assistant
   sidebar and register the browser. Set its Browser ID to the kiosk hostname,
   preserving case. For example, open Home Assistant on that kiosk with
   `?BrowserID=EXAMPLE01` and confirm that Browser Mod shows `EXAMPLE01`. Browser Mod
   assigns IDs to browser sessions. If you want to keep an existing Browser Mod
   ID, enter it in the blueprint's **Browser Mod ID override** field.
2. Copy [the automation blueprint](blueprints/automation/dashboard_manager/kiosk_rotation.yaml)
   to `/config/blueprints/automation/dashboard_manager/kiosk_rotation.yaml`.
   Reload automations. Create a separate **Toggle** helper for each kiosk with
   an entity ID such as `input_boolean.dashboard_manager_kiosk_example01`.
3. In **Settings → Automations & Scenes → Blueprints**, create one automation
   from **Dashboard Manager kiosk rotation** for each additional kiosk. Enter
   its hostname and select its Toggle helper. Leave **Rotation list** on
   `input_select.dashboard_rotation` to share the manager playlist, or choose
   another input select with the same `Label | /path | seconds` options.
   Every kiosk needs a distinct Browser Mod ID, including the primary kiosk.
4. Install [auto-entities](https://github.com/thomasloven/lovelace-auto-entities)
   through HACS for the **Manage Selected Kiosk** card. Turn on each
   kiosk from that card, or use its Toggle helper directly from Home Assistant. The
   helper's entity ID must start with `input_boolean.dashboard_manager_kiosk_`
   to appear on the card. After creating the automation, toggle the helper on
   to start its first rotation.

The navbar's Play/Pause, Stop and countdown work per kiosk: on the primary kiosk they use the
primary rotation state; on any other kiosk they use that kiosk's own switch
(`input_boolean.dashboard_manager_kiosk_<id>`) and countdown timer
(`timer.dashboard_manager_kiosk_<id>`). Play/Pause on another kiosk pauses and resumes its
countdown (the page stays up while the timer is paused), Stop turns its switch off, and Play on a
stopped kiosk turns it on. Pause needs the kiosk's countdown timer; without one, Play/Pause
toggles the kiosk's switch. Re-paste the navbar card and update the blueprint copy in
`/config/blueprints` to pick this up. You can also use **Manage Selected Kiosk**.
Kiosk rotations skip voice-only entries. A playlist edit restarts the
additional kiosks that use that list at its first rotating page.

### Show a kiosk countdown

Create a dedicated Timer helper and enter its entity ID in the rotation
blueprint's **Kiosk countdown timer** field. Use
`timer.dashboard_manager_kiosk_<browser_id>` with the same suffix as the
kiosk's rotation switch. For example, use `timer.dashboard_manager_kiosk_example01`.
Give each kiosk its own timer and leave timer restoration disabled.

Update the countdown route in the deployed navbar cards from the current
snippet. The timer uses the selected dashboard's playlist duration and
advances the rotation when it expires. Without a timer, rotation uses its
existing delay and the additional kiosk's countdown is blank.

### Set up a separate playlist for a kiosk

Create a Dropdown helper named `input_select.dashboard_manager_playlist_example01`
with the option `No dashboards configured`, replacing `example01` with the
lowercase Browser Mod ID. Replace runs of characters outside letters,
digits, and underscores with an underscore. Use the same suffix on the
kiosk's rotation switch, for example
`input_boolean.dashboard_manager_kiosk_example01`. Select both helpers in
the kiosk's rotation blueprint.

Pick the kiosk in **Kiosk to manage**. In **Add All Dashboards**, choose the
primary kiosk or another playlist as the source. **Add all dashboards** adds
missing paths in source order, carrying over each entry's display duration
and metadata. Existing entries keep their settings. Adding a path manually
inherits the primary kiosk's entry when the paths match. Playlists are
saved separately and restored at startup.

## Nav overlay

Two earlier approaches to a floating/global nav overlay didn't hold up under real testing, in case you're tempted to reach for either one instead of `navbar-card`:

**A hand-rolled `position: fixed` card_mod overlay pasted into each dashboard.** `position: fixed` only centers against the true viewport if no ancestor element has its own CSS transform. Any dashboard whose view wraps its cards in a layout card (`custom:grid-layout`, `custom:layout-card`) or uses a `type: sections` view becomes a new containing block for that fixed element — the bar drifts, shrinks, or overlaps content depending on that specific dashboard's internal layout. It "worked" on some dashboards and silently broke on others. Not a CSS tweak away from fixed — a structural dead end, because the fragility is inherent to which dashboards happen to use a layout wrapper, which changes over time as you add dashboards.

**`dashboard_manager_nav.yaml`, a `browser_mod` popup with Prev/Play-Pause/Stop/Next.** The popup mechanism itself works — opens, dismisses, addresses the right browser. But custom card content (`custom:button-card`, stock `button`, `tile`) rendered *inside* a browser_mod popup collapsed to zero height on testing — title bar shows, body stays empty. Only `markdown` rendered correctly in that same slot. That's a specific incompatibility between whatever card-creation path browser_mod's popups use and some combination of HA/card-mod/theme versions, not something fixable with more styling. Confirmed by testing three unrelated card implementations side-by-side, all failing identically. The file is kept in git history for reference but removed from `packages/` — don't re-add it without expecting to hit the same wall, unless something upstream has since changed.

`navbar-card` sidesteps both problems: it's a real card living in a dashboard's own view (no `position: fixed` escaping a wrapper needed at all, so the containing-block problem above doesn't apply), and it renders its own content directly rather than going through browser_mod's popup card-creation path.

### Keeping the nav overlay in sync across dashboards

It's "the exact same card pasted into every dashboard," but storage-mode Lovelace dashboards each hold a fully independent JSON config — there's no live shared reference, so a snippet change doesn't propagate on its own. After editing `navbar_card_snippet.yaml`, run [`tools/sync_navbar_card.py`](tools/sync_navbar_card.py) to push the canonical card into every dashboard over HA's WebSocket API instead of re-pasting it by hand everywhere:

```
ssh <ha-host>
export SUPERVISOR_TOKEN=$(cat /run/s6/container_environment/SUPERVISOR_TOKEN)
python3 tools/sync_navbar_card.py          # dry run: lists what would change
python3 tools/sync_navbar_card.py --apply  # writes the changes
```

It finds every `type: custom:navbar-card` instance at any nesting depth (including ones buried inside a panel-view's `vertical-stack` or a `sections` view, and more than one per dashboard — one dashboard here had 8) and replaces each wholesale with the canonical card. Nothing else in a dashboard's config is read or written.

## How persistence works

The rotation list lives in `input_select.dashboard_rotation` at runtime, as
pipe-delimited option strings:

```
Weather | /dashboard-weather/0 | 30
```

These are persisted to disk as plain text in `/config/dashboard_rotation.txt`,
**one dashboard per line** — readable, and `git diff`-friendly if you keep
your own copy under version control:

```
Weather | /dashboard-weather/0 | 30
Energy | /energy | 60
```

Each line is `Label | path | seconds`, optionally followed by `| nav-flag | topics | voice-hold`
(`true`/`false` for the nav overlay, comma-separated [voice topics](#voice-topics), and the
[voice hold](#voice-hold) in seconds). A display time of `0` makes the entry
[voice-only](#voice-only-dashboards).
Entries without the extra fields keep working unchanged. Scripts that rewrite an
entry (display time, nav toggle, topics) carry every field through.

An earlier version of this joined all entries onto a single line with a
`~~~` delimiter instead of real newlines, to dodge a JSON-encoding problem
(see below). That traded away human/git readability for no real benefit —
`dashboard_manager/read_rotation.sh` now does the JSON-safe encoding instead,
so the on-disk file can stay one-entry-per-line.

| Direction | Mechanism |
|---|---|
| **Save** | The `dashboard_manager_autosave` automation fires ~2 s after the `input_select` changes, calling `script.dashboard_manager_save_to_json`, which joins the options with a real newline (`\n`) and writes them via `shell_command.write_dashboard_rotation`. |
| **Load** | `sensor.dashboard_rotation_text` runs `dashboard_manager/read_rotation.sh`, which reads the file line-by-line and builds `{"data": "..."}` with each line break emitted as a literal two-character `\n` escape — real newline bytes can't go raw inside a JSON string, but HA's JSON decoder turns `\n` right back into a real newline once it parses the attribute. On the HA `start` event, `script.dashboard_manager_load_from_json` reads that attribute, splits on `\n`, and repopulates the `input_select`. |

**Why plain text, not JSON?** The option strings contain no double-quotes, so
storing them verbatim avoids two traps that broke earlier JSON-based attempts:
shell-quoting corruption when the JSON passes through `shell_command`, and
RestrictedPython's blocked file I/O inside `python_script`. The 255-character
state limit that rules out an `input_text` store does **not** apply to
`command_line` sensor *attributes*.

You'll need a matching `shell_command` (see `dashboard_shell_commands.yaml` in
your `/config/packages/`):

```yaml
shell_command:
  write_dashboard_rotation: sh -c 'printf "%s" "$0" > /config/dashboard_rotation.txt' "{{ content }}"
```

`read_rotation.sh` uses only `sh` builtins (`read`/`printf`) — no `sed`/`awk`/
`tr` — since the HA Core container isn't guaranteed to have them installed.

## Troubleshooting persistence

If dashboards, topics or other changes made in the manager UI vanish after a Home
Assistant restart, check that `automation.dashboard_auto_save_rotation_to_json` is **on**
(Settings → Automations). It is the only thing that writes `/config/dashboard_rotation.txt`;
if it has been disabled, the UI keeps working but nothing is saved. The file's modification
time is a quick tell. You can also write it on demand with `script.dashboard_manager_save_to_json`.

A **watchdog** (`dashboard_manager_autosave_watchdog`) guards against this: if the auto-save
automation is ever found switched off (when it changes, and 60 seconds after HA starts), it turns
it back on, saves the current list and raises a notification. If you really want auto-save off,
first turn off `input_boolean.dashboard_manager_autosave_watchdog`.
Home Assistant's recorder keeps the history of the `input_select.dashboard_rotation` options
attribute, which is a way to recover a list that was lost this way.

## Pausing rotation from other automations

If you want another automation (a notification popup, a status announcement,
etc.) to pause rotation while it does something and resume it afterward, target
**`input_boolean.dashboard_rotation_paused`** — turn it `on` to pause, `off` to
resume. This is the only supported pause mechanism; earlier iterations of this
project used a different, since-removed `input_boolean` for the same purpose,
and automations still pointed at that dead entity fail silently (HA logs a
`WARNING: Referenced entities ... missing or not currently available` but
otherwise no error) — the popup still shows, but rotation never actually pauses
underneath it. If you're migrating from an older setup, grep your
`automations.yaml` for the old entity name and repoint it at
`dashboard_rotation_paused`, flipping `turn_on`/`turn_off` since the semantics
are inverted (old entity being "on" meant rotation *enabled*; the new one being
"on" means rotation *paused*).

Pausing calls `timer.pause` (not `timer.cancel`) on `timer.dashboard_rotation_timer`, which
preserves the remaining time; unpausing calls `timer.start` with no `duration`, which HA's
timer domain resumes from wherever it was paused rather than restarting a fresh window. If
you're pausing/resuming this timer from your own scripts directly (instead of going through
`input_boolean.dashboard_rotation_paused`), use the same pair of calls to get the same
behavior — `timer.cancel` + a fresh `timer.start` will restart the countdown instead of
resuming it.

Separately, `input_boolean.dashboard_rotation_enabled` is the master on/off switch (distinct
from *paused*) — `script.dashboard_rotation_stop` turns rotation off entirely and cancels the
timer; nothing auto-restarts it until `script.dashboard_rotation_start` runs again. If your
nav overlay's countdown pill is stuck on `idle` and pause/resume doesn't seem to do anything,
check this boolean before assuming something's broken.

## Pinning a page on the kiosk (route override)

`packages/kiosk_route.yaml` adds `script.kiosk_route_show` / `script.kiosk_route_close` and `input_boolean.kiosk_route_active`. Showing pauses the rotation,
sets the flag and navigates the Target Browser to the page in `input_text.kiosk_route_path` (default `/kiosk-route/route`; see
[`dashboards/kiosk_route_dashboard.example.yaml`](dashboards/kiosk_route_dashboard.example.yaml) for a full-screen iframe dashboard). While the flag is on, the
rotator's timer, 5-minute auto-resume, start-on-HA-start automations and `script.dashboard_show` do nothing, so another automation's pause/unpause (a notification
popup finishing) or a voice topic cannot move the display off the pinned page. Popups are overlays and are untouched: when one closes the page is visible
again. The flag survives an HA restart, and if the kiosk browser reloads onto another page while it is on, it is sent back after 10 seconds. Closing clears the
flag and resumes the rotation at the next dashboard. Reload scripts/automations/helpers after copying (no restart needed).

## Voice topics

Voice assistants are good at *answering*; a wall display is good at *showing*.
This lets a spoken question put the matching dashboard on screen: ask about the
weather to show the forecast, then the display goes back to rotating.

### Setting topics

In **Dashboard Manager → Manage Selected Dashboard**, select a dashboard, type
comma-separated topics into **Voice topics**, and press **Save Voice Settings**
(`script.dashboard_rotation_set_topics`). Topics are stored as the 5th field of
that dashboard's rotation entry (the [voice hold](#voice-hold) is the 6th), e.g.:

```
Weather | /dashboard-weather/0 | 30 | true | weather, forecast
Energy | /energy | 30 | true | energy, power usage
```

- Topics are lowercased and reduced to letters, digits and spaces. Multi-word topics are fine.
- **A topic can belong to only one dashboard.** Saving a topic that another dashboard already uses is rejected with a notification naming the conflict; nothing is changed.
- Clear a dashboard's topics by saving an empty field.
- Only dashboards in the rotation list can carry topics.

### Voice-only dashboards

A display time of **0** makes a dashboard *voice-only*: the rotation never shows it,
Previous/Next skip it, but its topics still launch it. Good for things you want on
demand rather than cycling past - an energy page, a recipe app.

- Add one with **Add Voice-Only** (next to Add to Rotation), or select a dashboard and press
  **Voice-Only** to toggle it (back to the default display time when turned off).
- The manual-add form accepts `0` as the display time.
- If *every* entry is voice-only the rotation has nothing to cycle, so it simply stays put.
- The nav-overlay snippet skips voice-only entries too; re-paste
  [`navbar_card_snippet.yaml`](dashboards/navbar_card_snippet.yaml) into your dashboards to pick that up.

### Voice hold

How long a voice launch keeps the rotation paused is a per-dashboard setting (**Voice hold**,
the 6th field; default **45** seconds, stored as nothing when left at the default). Set it
in the same panel as the topics and save with **Save Voice Settings**.

- **`0` = stay until resumed.** The dashboard stays up and the rotation stays paused until you
  press Play on the nav overlay (or turn off `input_boolean.dashboard_rotation_paused`); a
  2-hour safety timer ends it if you forget. Handy for a recipe you are cooking from with
  messy hands.
- The rotation's built-in 5-minute auto-resume would otherwise cut a longer hold short, so
  `dashboard_show` re-arms that timer to just after the intended end.
- `script.dashboard_show` also accepts `hold_seconds` to override a dashboard's setting for one call.

### How a query is matched

`script.dashboard_show_for_utterance` takes the text and looks for each topic as a
whole word (a trailing "s" is also accepted, so `forecast` matches "forecasts"). If several
dashboards match, the **longest topic wins** (the most specific), then the one that
appears earliest in the sentence, so at most one dashboard is launched. No match does
nothing.

The chosen dashboard is shown with `script.dashboard_show`, which:
1. turns on `input_boolean.dashboard_rotation_paused` (the same documented pause hook as above),
2. navigates the Target Browser to the dashboard,
3. holds for the dashboard's [voice hold](#voice-hold) (default **45** seconds),
4. calls `script.dashboard_rotation_resume`, which unpauses and advances to the next dashboard.

You can also call `script.dashboard_show` directly with either a rotation name or a
path: `dashboard: weather` or `dashboard: /dashboard-weather/0`, plus an optional
`hold_seconds` (omit it to use the dashboard's own [voice hold](#voice-hold)).

### Feeding it queries

An automation listens for the event **`needle_voice_utterance`** with `{text: "..."}`
and runs the matcher. Fire it from whatever handles your voice queries.

With HA's built-in Assist, a catch-all [sentence trigger](https://www.home-assistant.io/docs/automation/trigger/#sentence-trigger)
can do it for the phrases you care about:

```yaml
automation:
  - alias: "Voice: show a dashboard"
    trigger:
      - platform: conversation
        command:
          - "show me {topic}"
          - "what's the {topic}"
    action:
      - event: needle_voice_utterance
        event_data:
          text: "{{ trigger.sentence }}"
```

With a custom conversation agent, fire the same event from code, for example
`hass.bus.async_fire("needle_voice_utterance", {"text": user_input.text})`. For informational questions, an agent can fire it when the question arrives and again when the answer comes back, so the dashboard remains visible during the response.

> **Gotcha for anyone extending these scripts:** HA strips leading/trailing whitespace
> from rendered template variables, so a variable holding `" | topics"` silently loses
> its leading space and glues fields together (`true| weather`). Build entries with
> `[...] | join(' | ')` instead of concatenating a suffix variable.

## LCARS theme

HA-LCARS 4.x (with card-mod 4.x) changed the CSS element selector from `ha-card` to `hui-card`. Any card using `card_mod: style: ha-card { height: Xpx }` to constrain button height will break — the LCARS theme's flex styles take over and stretch buttons full-height.

The nav overlay uses `custom:button-card` with `styles.card` instead of card-mod, which is isolated from theme CSS selectors entirely. Height and sizing are always respected regardless of active theme.

## Kiosk Effects

The **Kiosk Effects** card (center column of the Dashboard Manager) sets how the *selected kiosk* animates:

- **Dashboard transition** — `none`, `fade` (to black, switch, back in) or `crossfade`, with its length and a hold time for the new dashboard to render. (Crossfade needs a GPU-rendered browser to look smooth; on software-rendered kiosks plain fade is better.)
- **Screen off / on** — the fade-out when the screen blanks, the black offset while a sleeping monitor wakes, and the fade-in.

Pick the kiosk under *Kiosks*, change values, press **Apply to kiosk**. Values are stored in `/config/www/kiosk_effects.json` (one entry per Browser Mod id, written by `dashboard_manager/kiosk_effects.py`), so they survive restarts without relying on helper states; picking a kiosk or an HA start loads its saved values back into the card. The kiosks fetch `http://<ha>/local/kiosk_effects.json` (non-sensitive, no auth) and follow it within seconds; the kiosk side lives in the Nina repo under `kiosk-host/` (`kiosk-page-fade` and `kiosk-camera-wake`).

Install: copy `packages/dashboard_manager_kiosk_effects.yaml` to `/config/packages/`, `dashboard_manager/kiosk_effects.py` to `/config/dashboard_manager/`, update the dashboard YAML, then **restart Home Assistant**. Do not use *Reload Input Select* to add the new helpers on a running system: a reload resets every dynamically-set `input_select` (the rotation list, kiosk playlists, the kiosk picker) to its YAML default until the restore automations run again (they only run on start; trigger `[Dashboard] Restore rotation on HA start` and `[Dashboard] Restore copied kiosk playlists` by hand if it happens).

The manager also shows a **Still starting up** banner at the top of the Kiosks column while the kiosk list has not been populated yet after a restart (it fills in within a minute).
