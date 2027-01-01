<p align="center">
  <img src="gyteam/cotton.png" width="140" alt="Cotton logo">
</p>

<h1 align="center">Node War Team Builder</h1>

<p align="center">
  <b>Build the best Black Desert node-war team from your GuildYapper roster: in seconds, by the numbers.</b><br>
  Signup screenshots in, a balanced Discord-ready lineup out. Ikusa war reviews included.
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="PyQt6" src="https://img.shields.io/badge/GUI-PyQt6-41CD52?logo=qt&logoColor=white">
  <img alt="Platforms" src="https://img.shields.io/badge/platform-Linux%20%7C%20Windows-555">
  <img alt="Dependencies" src="https://img.shields.io/badge/deps-PyQt6%20only-8a0020">
  <a href="https://github.com/GandalfTheGachaWizard/nodewar-team-builder/releases/latest"><img alt="Download for Windows" src="https://img.shields.io/badge/Windows-portable%20.exe-0078D6?logo=windows&logoColor=white"></a>
  <a href="https://ko-fi.com/brando_da"><img alt="Ko-fi" src="https://img.shields.io/badge/Ko--fi-support%20%26%20keys-FF5E5B?logo=ko-fi&logoColor=white"></a>
</p>

<p align="center">
  <img src="docs/screenshots/team.png" width="900" alt="Team tab">
</p>

---

## Contents

- [Features](#features)
- [Screenshots](#screenshots)
- [Install on Windows (1 minute)](#install-on-windows-1-minute)
- [Install on Linux](#install-on-linux)
- [Quick start](#quick-start)
- [How the team is picked](#how-the-team-is-picked)
- [Cotton edition & license keys](#cotton-edition--license-keys)
- [Privacy](#privacy)
- [Project layout](#project-layout)
- [FAQ](#faq)

## Features

| | Feature | What it does |
|---|---|---|
| 🧮 | **Best-team builder** | Picks the Tier 1 / Tier 2 team from your roster CSV, scoring every player on pure combat stats (damage first, CC, K/D; heals for Shai) against their own class average, blended with live class meta. |
| ⚖️ | **Composition-aware** | Scores the team as a whole: support / frontline / caster / ranged / diver targets, so ten great frontliners never beat a balanced lineup. Adjustable *Comp balance* slider. |
| 📸 | **Signup screenshots** | Press **Ctrl+V** with a screenshot of the signup-bot post. OCR reads it, fuzzy-matches names (OCR slips, truncated names) and marks everyone ✔ signed / ? undecided / ✖ can't. Text paste works too. |
| ⚡ | **Auto-fill perfect team** | One click rebuilds the best team from the people who signed up (waiting list included). |
| ➖ | **Hand-pick & lock in** | **−** takes a player out, **+** puts anyone from the *Not in the team* list in, **🔒 Lock in** saves the team for the war date. *Last NW* shows when each player was last in the team (counted in node wars). |
| 🛡 | **Flex & Defense tab** | Recommended Flex (best "rat" divers) and Defense parties. Everyone picked for Defense is always in it; empty Defense slots go to the weakest classes only (never Shai, Valkyrie or the rage/BSR classes); **+ / −** put anyone in or out by hand. |
| ➕ | **Recommend invites** | Short on signups? See which roster players would improve the team most, and which class/spec fits the composition best. |
| 🔄 | **Substitutions** | Mark someone Away (right-click) and the best replacement is swapped in automatically; a 3-deep backup plan for every starter. |
| 💬 | **Copy for Discord** | Main platoon by role, Flex, Defense, BSR targets, swaps, who to invite, bench, formatted for Discord. |
| 🔥 | **BSR targets** | Names who the team feeds Black Spirit's Rage to: the best rage classes (Succession Berserker, Awakening Valkyrie, Succession Corsair, Seraph…), strongest player first. Shown in the Team tab and the Discord text. |
| ⏱ | **Fort timers** | Open the world map, press **Scan game**: every enemy fort timer on screen (T1, T2 or Unlimited) is read once (OCR) and counted down in the tab and in a Cotton-themed in-game overlay. Hotkey: `gyteam fort-scan`. |
| 📋 | **Post-war report** | One click copies a Discord summary: result, guild K/D, top 3, the guild that hurt you most, next war's open slots. |
| 🌀 | **Ball wipes** | Finds the seconds where many of you died at once: who died first, who got the kills, were the BSR targets alive. |
| 📈 | **War history** | Saves every Ikusa log; per-player trend over the last 5–10 wars, and K/D vs strong vs weak guilds. |
| 📊 | **Roster & class meta** | Every member with value, rating, avg damage, CC, healing, ally heal, K/D, attendance and gear. Class ratings are 50 % tier list + 50 % measured capped-war performance. |
| 🗺 | **War map** | Our kills and deaths on the real BDO world map: live from the Ikusa log while the war runs (each shown for 5 min, then gone), or the whole war afterwards with a time slider. Forts at their real spots, coloured by who holds them. |
| ⚔️ | **War log (Ikusa)** | Load an Ikusa `*.ikusa.json` session: who did better than their class average, who underperformed, role and class K/D, enemy breakdown and which classes to recruit. |
| 🖥 | **CLI** | Everything headless: `python -m gyteam --cli roster.csv --signups post.png`. |

## Screenshots

| Signups (Ctrl+V a screenshot) | Flex & Defense |
|---|---|
| <img src="docs/screenshots/signups.png" alt="Signups tab"> | <img src="docs/screenshots/parties.png" alt="Flex & Defense tab"> |
| **Roster** | |
| <img src="docs/screenshots/roster.png" alt="Roster tab"> | |
| **War log (Ikusa review)** | **Class meta** |
| <img src="docs/screenshots/war-log.png" alt="War log tab"> | <img src="docs/screenshots/class-meta.png" alt="Class meta tab"> |
| **Recommend invites** | **Licensed look (no Cotton branding)** |
| <img src="docs/screenshots/recommend.png" alt="Recommend invites"> | <img src="docs/screenshots/licensed.png" alt="Licensed theme"> |
| **Guild lock** | **License key** |
| <img src="docs/screenshots/captcha.png" alt="Guild lock"> | <img src="docs/screenshots/key.png" alt="Key dialog"> |

> All screenshots use the fictional demo data in [`demo/`](demo/). No real guild members are shown.

## Install on Windows (1 minute)

No installer, no Python, nothing else to set up. Screenshot reading (OCR) is built in.

1. Go to **[Releases → latest](https://github.com/GandalfTheGachaWizard/nodewar-team-builder/releases/latest)**.
2. Download **`NodeWarTeamBuilder.exe`**.
3. Put it anywhere you like (Desktop, a `Node War` folder, a USB stick) and **double-click it**.
4. First launch only: if Windows says **"Windows protected your PC"**, click **More info → Run anyway**.
   (The exe is not code-signed, which is why SmartScreen asks.)

That's it. To update, download the new exe and replace the old one; your settings are kept
(they live in `%APPDATA%\guildyapper-team-builder`). To uninstall, delete the exe and that folder.

<details>
<summary>Run from source on Windows instead</summary>

Install [Python 3.10+](https://www.python.org/downloads/) (tick *Add python.exe to PATH*) and, for OCR,
[Tesseract](https://github.com/UB-Mannheim/tesseract/wiki). Then in the project folder:
`pip install -r requirements.txt` and double-click `gyteam-gui.bat`.
</details>

## Install on Linux

**Download:** get **`NodeWarTeamBuilder-linux`** from
**[Releases → latest](https://github.com/GandalfTheGachaWizard/nodewar-team-builder/releases/latest)**, then
`chmod +x NodeWarTeamBuilder-linux` and run it. No Python needed. For reading signup screenshots install
Tesseract (Arch: `sudo pacman -S tesseract tesseract-data-eng`, Ubuntu: `sudo apt install tesseract-ocr`).

**Or from source:**

```bash
git clone https://github.com/GandalfTheGachaWizard/nodewar-team-builder.git
cd nodewar-team-builder
# Arch: sudo pacman -S python-pyqt6 python-pillow tesseract tesseract-data-eng
# others: pip install -r requirements.txt  (+ tesseract from your package manager)
./gyteam-gui
```

## Quick start

1. Export your roster on [guildyapper.com](https://guildyapper.com) (`guild-yapper-roster-*.csv`) and
   open it (or press **Latest from Downloads**).
2. Pick **Tier 1 / Tier 2**, team size and war date.
3. Copy the signup-bot screenshot and press **Ctrl+V**.
4. Click **⚡ Auto-fill perfect team**, then **Copy team for Discord**.
5. After the war, open the Ikusa log in **War log (Ikusa)** to see who carried and what to recruit.

Try it without your own data: open `demo/demo-roster.csv`, paste the contents of
`demo/demo-signups.txt` into the Signups tab, and load `demo/demo_2026-12-11.ikusa.json`.

The full manual is in **[docs/GUIDE.md](docs/GUIDE.md)**.

## How the team is picked

- **Player score**: per-war damage 60 %, CC 25 %, K/D 15 % (Shai: ally heal 45 %, damage 25 %,
  CC 20 %, K/D 10 %), each relative to the player's class, so a Sage and a Guardian are compared fairly.
  Players with few wars are pulled toward average. Attendance, gearscore and tags are shown but not scored.
- **Class meta**: live data from GuildYapper's public API (class performance per tier + the capped tier
  list), cached for 12 h. The *Player stats ↔ Class meta* slider sets the blend.
- **Composition**: the whole lineup is optimised against role targets (Shai by the "1 Shai per N" rule,
  then frontline 28 %, caster 20 %, ranged 12 %, diver 30 %). Overfilled roles are worth less and empty
  role slots cost points. Targets can be customised in `roles.json`.
- **Signups first**: once a signup post is pasted, only signed-up players (including the waiting list)
  are used; Defense players from the post are locked in.

## Cotton edition & license keys

This build is the **Cotton edition**: the Cotton guild's logo, crimson theme and a little sign. Using it
with data from **another guild** (roster CSV, Ikusa log or signup post) locks the app until you type
**THANK YOU COTTON!** (no pasting).

<p align="center">
  <a href="https://ko-fi.com/brando_da"><img alt="Get a key on Ko-fi" src="https://img.shields.io/badge/Get%20a%20key-%2410%20on%20Ko--fi-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white"></a>
</p>

A **license key ($10 on [Ko-fi](https://ko-fi.com/brando_da))** removes the captcha and the Cotton
branding: the app switches to a neutral blue theme with its own logo. Click **KEY** (top right) and paste
your key.

- **One key = one guild.** The first activation registers the key to the guild of the roster CSV that is
  loaded. Every member of that guild can use the same key on their own PC; other guilds are refused.
- **Internet only once.** Each install contacts the activation server only the first time the key is
  entered there. After that the app works fully offline.
- **Guild-locked.** While a key is active, data from any other guild is blocked.
- **Moving guilds?** Message on Ko-fi and the key can be reset.
- **Signed app.** The app's files are signed; a modified copy refuses to start.

## Privacy

- Your roster, signups and war logs stay on your PC. The only network calls are GuildYapper's public
  class-meta API and, once per install, the key activation.
- Activation sends: a key id (hash, not the key), the guild name, a random install id and the app
  version. Nothing else.
- This repository contains **no keys and no real player data**: only key hashes (which can't be turned
  back into keys), a public verification key and fictional demo data.

## Project layout

```
gyteam/            the app (PyQt6 GUI + CLI)
  builder.py       scoring, composition optimiser, invites, Discord text
  guildyapper.py   GuildYapper API client + class-meta model
  forttimer/       Fort timers: map OCR, countdown board, in-game overlay
  signups.py       screenshot OCR + signup parsing
  ikusa.py         Ikusa war-log analysis
  guildcheck.py    guild detection for the Cotton lock / key binding
  license.py       keys, activation client, signed-file check
packaging/         Windows exe entry point + icon
.github/workflows/ builds the Windows exe + Linux binary and publishes each release
demo/              fictional demo roster, signups and Ikusa log
tools/             demo-data + screenshot generators
docs/              user guide and screenshots
```

## FAQ

**Is the GuildYapper data mine?** The roster CSV is your guild's export from guildyapper.com; class meta
comes from GuildYapper's public API. This project is not affiliated with GuildYapper, Ikusa or Pearl Abyss.

**Does the CLI need a key?** No. It follows the same rules: the phrase in Cotton mode, blocked data from
other guilds when a key is active.

**I lost internet during activation.** Nothing is saved until the activation is confirmed; just try again.

**My antivirus flags the exe.** Single-file Python apps (PyInstaller) are sometimes flagged by mistake.
The exe is built by GitHub Actions straight from this source ([workflow](.github/workflows/windows-exe.yml));
you can also run from source.

---

<p align="center">
  Made with ♥ for node wars by <b>Cotton</b> · <a href="https://ko-fi.com/brando_da">ko-fi.com/brando_da</a><br>
  © 2026 Brando_Da. All rights reserved. See <a href="LICENSE">LICENSE</a>.
</p>
