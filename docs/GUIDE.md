# User guide

Loads a GuildYapper roster export (`guild-yapper-roster-*.csv`) and picks the best Tier 1 / Tier 2
node-war team from it, weighting each player's own GuildYapper stats/attendance against how strong and
how played their class+spec is in capped node wars (live data from guildyapper.com's public API:
class-performance per tier + the Capped class tier list). Shows substitutes for every starter and
auto-swaps players you mark Away.

## Run
- Linux: `./gyteam-gui [roster.csv]` (or the "GuildYapper Team Builder" app-menu entry)
- Windows: download `NodeWarTeamBuilder.exe` from [Releases](https://github.com/GandalfTheGachaWizard/nodewar-team-builder/releases/latest) and double-click it (portable, OCR included)
- Headless: `python3 -m gyteam --cli roster.csv --tier 2 --date 2026-12-13 --away Name1 Name2 --subs`

## Using it
- Tier 1 / Tier 2 buttons switch the class-meta data and default team size (30 / 50).
- War date drives the roster tags (`Away until 12 Dec`, `Skips Sun`) and the NW availability days.
- Right-click any player → Mark Away / Force available / Must play. Away starters are swapped with the
  best bench player (same class/spec > same role > best value); the Substitutions tab lists the swaps and
  a 3-deep backup list for every starter.
- Team tab: **−** next to a player takes them out (Away; the best bench player fills the slot). The second
  list, **Not in the team**, shows everyone else with why they aren't in (bench, Away, not signed up…);
  **+** puts them in (Must play; the weakest player who isn't Must play or Defense leaves).
- **🔒 Lock in team** saves the team for the war date: it then stays exactly like that (data, signups or
  settings changing don't touch it; − / + / Auto-fill are off) until **🔓 Unlock**. Saved in teams.json.
- **📤 Share code** copies one line for Discord with a team code (`NWTB1:…`): the war date, tier, team size,
  Flex / Defense sizes, the players and who is in Defense / Flex. Another officer copies the message and
  presses **📥 Import** (or Ctrl+V): their app shows exactly that team, locked in for that date (it asks
  before replacing a different locked team; players missing from their roster are named: load the latest
  roster CSV). Codes go through the same guild check as rosters and logs.
- **Last NW** (both lists): when the player was last in the team, counted in node wars, not days: *last NW*,
  *3 NWs ago*, *never*. Each war date counts once: the team locked in for it, else the families in that
  war's Ikusa log (every log opened in War log is kept for this).
- Player stats ↔ Class meta slider: 0 = only the player's own record, 100 = only class meta. Default 60/40:
  a player's own performance counts a bit more than how strong their class is.
- **Class rule**: Awakening Dark Knight and Agent (both specs) stay on the bench unless an officer picks them
  (**+** / Must play, or placed in Defense). They are never auto-swapped in, suggested as subs or invites, and
  *Not in the team* shows them as “Bench · class rule”. Change the list with
  `"_bench": [["Dark Knight", "Awakening"], ["Agent", ""]]` in the config roles.json (`[]` turns it off).
- Player score is **pure combat stats**: damage 60%, CC 25%, K/D 15% (Shai: ally heal 45%, damage 25%,
  CC 20%, K/D 10%), each compared to the class average so classes are fair. Attendance, gearscore, tags
  and prio are **not** scored (still shown for info). Players with few wars are pulled toward average.
- **Defense party is locked**: available Defense players (party from the signup post, else the CSV
  Party column) are always kept in the team and never swapped out by the optimiser.
- **Flex & Defense** tab shows the Main platoon, Flex and Defense with the reason for each pick (Flex / Def sizes
  in the top bar). **−** in Defense takes a player out (the next weakest class fills the slot), **+** in Main or
  Flex puts one in; right-click any player anywhere → **🛡 Defense** → Automatic / Put in / Keep out.
  **Reset Defense picks** goes back to automatic. Players put in by hand show *🛡 Defense (by hand)* in the Team tab.
- **🔥 BSR targets** (BSR box in the top bar, default 2, 0 = off): attackers (not Defense) on rage classes,
  ranked by class priority x (0.5 + 0.5 x own combat stats). Default priorities: Succession Berserker 100,
  Awakening Valkyrie 95, Succession Corsair 90, Seraph 85, Awakening Berserker 80, Awakening Drakania 70,
  Awakening Guardian 65, Succession Sorceress 60. Change them with a `"_bsr"` list in the config roles.json,
  e.g. `"_bsr": [["Berserker", "Succession", 1.0], ["Valkyrie", "Awakening", 0.95]]` (spec `""` = any).
  Marked 🔥 BSR #n in the Team tab, listed in the side panel and in Copy for Discord.
- **Tier rating** (Tier column everywhere, "Rating" in Class meta) = 50% GuildYapper capped tier list +
  50% measured capped-war performance of that class/spec (per-war damage 60%, CC 25%, K/D 15%, ranked
  against specs of the same role; low-sample specs pulled to the middle). The published list is still
  shown in Class meta → "Tier list"; hover a rating for the breakdown. Shai keeps the list rating.
- **➕ Recommend invites** (Team side panel) appears when fewer people signed up than the team size.
  It opens a split window (read-only, nothing is added):
  - left: **players to invite** (name, class, rating) from the *whole* roster, availability and
    signups ignored; first N fill the open slots, then 5 alternates. "Copy names to invite" puts a
    ping message on the clipboard. Hover for stats, signup status and why.
  - right: **best classes for this composition**, ignoring who exists: each class/spec as an average
    player with its class rating, picked one per open slot (a class can repeat), then 5 alternatives.
  Both use the builder's balanced team score: open Shai slots first, then role gaps, rating/damage,
  new specs. CLI prints the player list when short.
- **Copy team for Discord** groups the team into **Main platoon** (one line per role), **Flex** (the best
  `Flex`-size rat divers by value: Kunoichi, Ninja, Hashashin, Scholar, Maegu, Lahn, Corsair, Sorceress;
  override with `"_flex": [...]` in the config roles.json) and **Defense** (everyone placed in Defense
  in the signup post, else the CSV Party column; if fewer than `Def` in the top bar, the rest is filled
  with the weakest classes, marked *(filler)*: the class decides, own stats only break ties; Shai, Valkyrie
  and the rage/BSR classes are never fillers unless nobody else is left; change that list with
  `"_defense_never": [["Valkyrie", ""], ["Berserker", "Succession"]]` in the config roles.json), then swaps, **To invite**
  (the recommended invites when short) and bench. Flex players are marked ⚡ Flex in the Team tab.
- **War log (Ikusa)** tab: open an Ikusa `*.ikusa.json` session (auto-loads the newest from Downloads).
  Ikusa has only the kill feed, so class/role come from the roster CSV.
  - Per player: kills, deaths, war K/D, their class/spec's GuildYapper average K/D, their GuildYapper
    stats, Score and verdict. Score 100 = class average: 60 % war K/D ÷ class-average K/D ÷ war
    difficulty (team K/D vs what the classes present normally get, so a lost war doesn't flag everyone)
    + 40 % GuildYapper stats vs class (damage first). ≥120 above average, ≤80 underperformed; <15
    fights pulls toward average. Hover/Details for the breakdown.
  - Composition: roles present vs wanted (with kills/deaths/K/D per role), notes (short/over roles, best
    and worst role, enemy that killed us most) and **Recruit these classes** (best class/spec to add to
    the lineup that showed up, same engine as Recommend invites).
  - Classes this war, Enemies (kills/deaths per enemy guild).
- Team tab shows Avg DMG and CC/war per player; the side panel shows team DMG/war, avg DMG, team CC/war
  and avg CC.
- "Update GuildYapper data" refreshes the cache (auto when older than 12 h).
- `roles.json` (class → support/frontline/caster/ranged/diver) can be overridden by copying it to the
  config dir (`~/.config/guildyapper-team-builder/`, `%APPDATA%\guildyapper-team-builder\` on Windows).

## Cotton lock
Loading a roster CSV whose Guild column is mostly another guild, an Ikusa log recorded for another
alliance (or with mostly unknown families), or a signup screenshot/text whose party lines carry another
guild tag (or mostly unknown names) locks the app with the Cotton logo until **THANK YOU COTTON!** is
typed exactly (no pasting, Esc/close don't work). The CLI asks for the same phrase. Logo:
`gyteam/cotton.png` (also the app icon `gyteam/icon.png` and the crimson theme).

## License key (remove Cotton branding)
Pay $10 at https://ko-fi.com/brando_da for a key, then click **KEY** (top right) and enter it.
- The key removes the Cotton logo/theme/sign and the THANK YOU COTTON! captcha (neutral blue theme and
  logo instead).
- It is registered to **one guild**: the first activation (needs internet once) registers the key with
  the activation server to the guild of the roster CSV loaded at that moment. Other PCs of the same
  guild can use the same key; any other guild is refused. While it is active, a roster CSV, Ikusa log or
  signup list from any other guild is **blocked**. "Remove key from this PC" goes back to Cotton mode;
  the key stays registered to your guild. To move a key to another guild, message on Ko-fi.
- After the first activation the app never contacts the server again; the signed receipt is checked
  offline. Copying `license.json` to another PC doesn't carry it over.
- The app files are signed: if any of them is edited, removed or added, the app refuses to start.

## Signups
- Copy a screenshot of the signup-bot post (Undecided / Can't / party lists like `Cot Name 888 [Shai]`)
  and press **Ctrl+V** anywhere (or drop it / "Open image…" on the **Signups** tab). It is OCR'd with
  Tesseract (`tesseract` + `tesseract-data-eng`), names are fuzzy-matched to the roster (handles OCR
  slips and truncated names). Pasting the list as text works too.
- Names get ✔ signed / ? undecided / ✖ can't marks in Team, Roster and Signups. Fix any mismatch with the
  Signup dropdown or right-click → Signup; edit the read text and "Re-read names from text".
- Once signups are pasted, **only signed-up players are used**: undecided, can't and anyone not in the
  post are out of the team, bench and subs. A signup also overrides stale "Away until"/NW-day tags.
  "Waiting" (wait list) counts as signed up, and so does **Available** in manual-signup posts (people
  who applied and wait to be placed; a wait-list streak like `Name (2)` is ignored). **Clear signups**
  goes back to the whole roster.
- **⚡ Auto-fill perfect team** clears Away marks and rebuilds.
- **Composition**: the team is scored as a whole, not just as the sum of player values. Each role has a
  target share (Shai by the "1 Shai per" rule; then frontline 28%, caster 20%, ranged 12%, diver 30%);
  extra players in a full role are worth less and every empty role slot costs points. So 10 great
  frontliners and no ranged lose to a balanced team. The side panel shows `count / target` (red = short,
  yellow = way over). **Comp balance** slider: 0 = pure best players, 100 = strict. To change the
  targets, copy `roles.json` to the config dir and add e.g.
  `"_composition": {"frontline": 0.3, "caster": 0.2, "ranged": 0.1, "diver": 0.3}`.
- CLI: `python3 -m gyteam --cli --tier 1 --signups screenshot.png` (or a `.txt`).

Data cache: `~/.cache/guildyapper-team-builder/` (Windows: `%LOCALAPPDATA%`). Stdlib + PyQt6 (+ Pillow for better OCR).

## Fort timers

- Works on every tier: T1 (Balenos/Serendia), **T2 (Valencia/Edania)** and Unlimited (Calpheon/Ulukita)
  (tiers since the 19 Nov 2026 update; T2 and Unlimited rotate). Forts are matched to the occupation-mode
  fort sites of each territory; show at least two node names on screen (one is enough once a scan at the
  same zoom has worked).
  **Tier** in Display is Auto (read from the fort labels) or picked by hand. Weeks where the Mediah lord
  picks Construction mode have no fort timers (forts are destroyed instead), so there is nothing to read.
- The list and the overlay show only the node and the time left.
- **Fort timers** tab: in game press **M**, zoom in on the Node War area until the fort labels
  (`[Guild]'s [Balenos Node Fort]`) and their timers show, then **⌖ Scan game**. Every timer on screen is
  read once and counted down; scan again after panning to add more forts or to refresh. **Clear** at the
  start of a war. Forts whose timer shows **?**, couldn't be read, or sites with no fort are listed too.
- While scanning, a banner in the tab and the overlay shows when to keep still: amber **✋ HOLD STILL**
  for the moment the screenshot is taken (don't pan or zoom the map; the overlay hides for that moment),
  then green **✓ YOU CAN MOVE** with a progress bar while the forts are read.
- The last 20 scans (screenshot + what was read) are kept in the fort timer's `scans` folder in the app's
  config folder, so a bad read can be checked afterwards. They stay on your computer.
- Timing: each end time = the moment of the screenshot + the timer read, so OCR time is already
  subtracted (the game itself rounds to whole seconds).
- Right-click (or double-click) a row to **set a timer by hand** (`7:25`, `7m25s`, `445`), mark it `?`,
  or remove it. **Scan screenshot…** reads a saved image instead.
- **Show in-game overlay**: always-on-top countdown list (Cotton themed; neutral when a key is active).
  Drag its title bar to move it, right-click for corner / text size. It hides itself for the split
  second of each screenshot. The game must be in **Borderless** or **Windowed** mode (Options →
  Graphics → Screen mode) for live scans and the overlay.
- Hotkey: bind `gyteam fort-scan` (Windows: `NodeWarTeamBuilder.exe fort-scan`) to a key; the running
  app does the scan. Also `fort-show`, `fort-clear`, `fort-debug shot.png`.
- Read-only: it only takes screenshots of the game window. No input, memory reads or game files.
- Fort site lists: copy `gyteam/forttimer/data/forts.json` to the config dir's `forttimer/forts.json`
  and edit it (e.g. after a patch).

## After the war (War log tab)

- Export both files from Ikusa: the log (`nodewar_2026-12-13.ikusa.json`) and the result CSV
  (`13.12.2026_nodewar_result.csv`). Keep them in the same folder: opening the log loads the CSV with
  the same date automatically (the names differ, the dates match). **Latest log** looks in Downloads
  and Documents/ikusa.

- **📋 Copy post-war report**: a short Discord message with the result, guild K/D, top 3 performers
  (class ignored, 10+ kills/deaths: K/D 40 % + damage 40 % + CC 20 % from Ikusa's result CSV, or K/D only
  without it; a Shai can take the 3rd spot for an exceptional war: support per minute alive at or above
  the bar (default 50k) and no more deaths than the guild median), K/D against every guild fought, the enemy guild that hurt us most, ball wipes and the next
  war's open slots (from the Signups tab). **Result: Auto** reads the fort results that newer Ikusa
  versions log; pick Won / Lost / Liberated by hand when it can't tell. Times are Discord timestamps, so every
  reader sees them in their own timezone (the war is taken to start at 20:00 your time). The
  **Post-war report** tab shows a Discord-style preview (or the raw text) before you copy.
- **This war's verdicts** use the Ikusa result CSV when it's there: damage, CC and support this war
  vs the class average per war (attackers 45 % damage + 35 % K/D + 20 % CC, heals counted when above
  class average; Shai 60 % support + 25 % K/D + 15 % CC), scaled for players who were in only part of
  the war, then 85 % this war + 15 % GuildYapper stats. Damage, CC and Support columns show the numbers.
- **Ball wipes**: moments when 6+ of us died within 10 s (both adjustable). For each wipe: time, where,
  who died first (yellow = died alone seconds before the rest: overextended or a bad engage), which
  enemy players got the kills, how many we killed back, and whether the BSR targets were alive
  (✔ alive, ✖ died in it, ☠ already dead). Click a row for the full death order.
- **History**: every log you open is saved (Import Ikusa logs… adds old ones). Per player over the
  last 5–10 wars: a trend bar per war, average, last war, Improving / Steady / Dropping off, and K/D
  against strong guilds (who beat us that war) vs weak ones, flagging players who only do well against
  weak guilds or keep missing wars.


## War map

Where our kills (green dots) and deaths (red ✕) happened, on the game's world map, with the tier's forts
(Balenos + Serendia for T1) where they really stand: blue = held by us, red = held by an enemy, grey = nobody yet.
Who holds a fort comes from the fort captures newer Ikusa versions log (guild from the capture, the alliance
roster or the kill feed); hover a fort for its capture history. Live shows the holders now, After the war at
the slider time, and both list the holders. Holding a fort is not a guild's base (that's where it put its
flag), and Ikusa doesn't log enemy flags, so the map doesn't show bases. Forts whose spot isn't measured yet sit on their node, faded
and marked (approx.). **Map** sets how bright the map is under the marks (50 % by default; Off = plain grid). Map tiles are
downloaded the first time an area is shown (from exi66/bdo-map-tiles, the game's own radar images,
© Pearl Abyss) and kept in the cache folder, so later wars work offline.
Needs an Ikusa version that logs positions; older logs still fill the list beside the map.
Wheel = zoom, drag = move, double-click = fit, hover a mark for who, whom and when.

- **● Live**: keep this tab open during the war. It follows the newest `*.ikusa.json` in Downloads /
  Documents/ikusa (or **Choose live log…** for the file Ikusa is writing) and re-reads it when it changes.
  Each kill and death shows for 5 minutes (**Show each for**, 1–30), fading, then disappears so the
  map stays readable. Marks under 15 s old get a ring.
- **After the war** (or **Review whole war ▸**): the whole war on the map with a time slider and
  ▶ Play (1–60×). Show everything up to the slider time, only the last 1 / 5 / 15 minutes, or the
  whole war; filter by player and kills / deaths. Click a row or a mark to jump to that moment.
