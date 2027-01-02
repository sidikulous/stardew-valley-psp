# Stardew Valley for the PSP

An unofficial port of **Stardew Valley 1.6.15** to the Sony PSP: the complete single-player game, with the rules of the PC version, on a 480 x 272 screen.

**Website with pictures:** [psp.sidikulous.com](https://psp.sidikulous.com)

**You need your own copy of the game.** The converter on this page reads your copy and makes the PSP version from it on your computer. It contains no game files, and it does not change your copy.

![The converter](converter.png)

> This is a fan project. It is not made, supported or endorsed by ConcernedApe. Stardew Valley and all its content belong to ConcernedApe. Please [buy the game](https://www.stardewvalley.net).

**On this page:** [What is in the game](#what-is-in-the-game) · [Languages](#languages) · [Download](#download) · [Make the game](#make-the-game) · [Farm from the PC](#bring-a-farm-from-the-pc) · [Mods](#mods) · [Questions](#questions) · [Controls](#controls) · [Report a problem](#report-a-problem)

## What is in the game

Everything that one player can do in version 1.6.15 on the PC, with the same rules, prices and texts.

| Subject | What you get |
|---|---|
| **Farm** | All 8 farm types: Standard, Riverland, Forest, Hill-top, Wilderness, Four Corners, Beach and Meadowlands. All crops, trees, farm animals, pets and buildings, and the horse |
| **Home** | House upgrades, the kitchen, the cellar, furniture, wallpaper, clothes and tailoring |
| **People** | All villagers with their daily routines, gifts, heart events and quests. Dating, marriage, children and divorce |
| **Festivals** | All 8 yearly festivals, and also the Night Market, the Desert Festival, the Trout Derby and SquidFest |
| **Places** | The Community Center or Joja, the museum, the Mines, the Skull Cavern, the desert, the movie theater, the casino, Ginger Island and the volcano |
| **Fishing and fighting** | All fish, rods, bait and tackle. All weapons, monsters, rings and the forge |
| **Crafting** | All machines, crafting recipes and cooking recipes |
| **Mini-games** | Journey of the Prairie King, Junimo Kart, darts, the crane game and the games of the casino and the fair |
| **Long-term goals** | All 39 achievements of the in-game list, the collections, mastery, perfection and the ending |
| **Saves** | Many farms at the same time, and [farms from your PC](#bring-a-farm-from-the-pc) |
| **Extras** | A [Mods page](#mods) with optional features |

**Not included:** multiplayer, and mods for the PC version.

### Languages

The game has all 12 languages of the PC version:

English, German, Spanish, French, Italian, Portuguese, Hungarian, Russian, Turkish, Japanese, Korean and Chinese.

To change the language, select the language button on the title screen. The converter and the Mods page are in English.

## Download

Get the file for your computer from the [latest release](https://github.com/sidikulous/stardew-valley-psp/releases/latest). It needs no other programs.

| Computer | File |
|---|---|
| Windows 10 or 11 | `...-Windows.zip` |
| Mac with an Apple chip, macOS 14 or later | `...-macOS-Apple.dmg` |
| Mac with an Intel processor, macOS 14 or later | `...-macOS-Intel.dmg` |
| Linux from 2022 or later, for example Ubuntu 22.04 | `...-Linux-x86_64.AppImage` |
| Linux on ARM from 2024 or later, for example Ubuntu 24.04 | `...-Linux-aarch64.AppImage` |

### The warning at the first start

**The converter is safe, but your computer does not know it yet.** Windows and Mac show a warning for every app without a paid certificate, and this free project does not have one. The warning does not mean that something harmful was found.

**Windows:**

1. Extract the zip file and open `Stardew-Valley-PSP-Converter.exe`.
2. A blue window says "Windows protected your PC" and that the app might put your PC at risk. Select **More info**.
3. Select **Run anyway**.

If the browser stops the download because the file is not commonly downloaded, open the list of downloads and select **Keep**.

**Mac:**

1. Open the dmg file and copy the app to Applications, then open it.
2. A message says that Apple could not verify the app. Select **Done**, not "Move to Trash".
3. Go to System Settings > Privacy & Security, scroll down and select **Open Anyway**.

**Linux:** There is usually no warning. Make the file executable (`chmod +x`, or the file's properties), then open it.

Download the converter only from this page. Its source code is in this repository, and GitHub shows the SHA-256 checksum of each file on the release page.

## Make the game

You need:

- Stardew Valley **1.6.15** for the PC from Steam or GOG, without mods that replace game files. Mods in the `Mods` folder of SMAPI are not a problem.
- 2 GB of free space on the computer, and 350 MB on the memory stick of the PSP
- A PSP with custom firmware, for example ARK-4, or the emulator PPSSPP. Turn on the extra memory in the settings of the custom firmware

1. Open the converter.
2. Select the folder of Stardew Valley. In Steam, right-click the game and select Manage > Browse local files to see where it is. The converter checks the version and the files.
3. Select a folder for the result, for example the desktop.
4. Select **Convert**. This takes a few minutes.
5. Copy the new folder `Stardew Valley` to `PSP/GAME` on the memory stick of your PSP.
6. On the PSP, select Game > Memory Stick > Stardew Valley.

For PPSSPP, open `EBOOT.PBP` in the new folder. In the settings of PPSSPP, set System > PSP model to PSP-2000/3000.

## Update the game

Do you already have the game on your PSP, version 1.0.0 or later? Then you do not need the converter again:

1. Download [`EBOOT.PBP`](https://github.com/sidikulous/stardew-valley-psp/releases/latest/download/EBOOT.PBP) from the latest release.
2. Copy it to `PSP/GAME/Stardew Valley` on the memory stick and replace the old file.

Your saved games and settings stay. The file contains only the program of this project and no game files, so it does not work without the rest of the game. For the same reason, it shows a different icon in the menu of the PSP. To keep the icon of the game, run the new converter and copy the `EBOOT.PBP` from its result.

If an update needs more than this file, the release notes tell you.

## Bring a farm from the PC

This is optional. The PSP game can continue a farm that you started on the PC.

1. In the converter, open **Optional: bring a farm from your PC**.
2. Select **Browse** and the folder of the farm. Its name is the name of the farmer and a number, for example `Ann_123456789`. The window opens in the correct place. On Windows this is `%AppData%\StardewValley\Saves`, on a Mac or Linux `~/.config/StardewValley/Saves`.
3. Check that it is the correct farm, then select **Convert farm**.
4. Copy the new file, for example `Hill_123456789.farm`, to `PSP/GAME/Stardew Valley` on the memory stick.
5. In the game on the PSP, select **Load**. The farm is in the list as a new farm.

Your save on the PC is not changed, and your other farms on the PSP stay as they are. The farm must be from version 1.6. If it is older, open it once in Stardew Valley 1.6 on the PC and sleep one night. The converter lists what it could not bring:

- Items, places and characters from mods
- Other players of a shared farm, and their cabins. Only the farm of the main player comes along.
- What is more than the PSP game has room for, for example more than 12000 placed objects or 512 animals. A PSP-1000 cannot take farms with several hundred full chests

Settings such as volume and controls stay as they are on the PSP. It is not possible to bring a farm back to the PC.

## Mods

You cannot install mods for the PC version. But the most popular ideas are built in, and you need no other files for them.

**To turn them on:** open the game menu, go to the **Mods** page with L and R, and select **Use mods**. Then select the features that you want. All of them are off at the start. You can change them at any time, and your farm stays safe if you turn them off again.

**Mines**

| Feature | What it does |
|---|---|
| Mark stones that hide a ladder | A green frame shows the stones with a ladder below them |
| Choose the floor at the Skull Cavern door | You can start at every fifth floor that you have already reached |

**Fishing**

| Feature | What it does |
|---|---|
| Skip the fishing game | You catch the fish without the mini-game |
| Fish bite at once | No waiting after the cast |
| Keep fishing after the first cast | The farmer casts again and again until you press a button |
| Always a treasure chest | Each catch has a treasure chest |
| Bait and tackle last forever | They are not used up |

**Time and farm**

| Feature | What it does |
|---|---|
| Clock | Time runs at half speed, quarter speed or double speed, or it stops |
| Trees grow up in one night | Trees and fruit trees are fully grown on the next morning |
| Faster eating, chests and geodes | These animations are four times as fast |
| Show villagers on the map | You see where everybody is |
| Call the horse without a flute | Your horse comes when you call it from the Mods page |

**Animals and farm**

| Feature | What it does |
|---|---|
| Mark animals that need care | A bubble shows which animals you can still pet, milk or shear |
| Gates open and close by themselves | You walk through without pressing a button |
| Barn and coop doors work by themselves | They open in the morning and close in the evening when all animals are inside |
| The scythe harvests every crop | Also the crops that you normally pick by hand |
| Fences last forever | They do not break |
| Friendship never drops by itself | It does not matter if you miss a day with a villager or an animal |

**Information**

| Feature | What it does |
|---|---|
| Show favorite gifts | You see what a villager loves, on the Social page and in the calendar |
| Show sell prices | You see what an item brings when you sell it |
| Show experience bars | You see how far you are from the next skill level |
| HUD size | The clock, the toolbar, the bars and the messages are up to one and a half times as large. To keep the toolbar at the bottom of the screen, turn on Lock Toolbar on the Options page |

**Cheats**

| Feature | What it does |
|---|---|
| Health, energy, watering can | They never go down |
| One hit beats a monster | Every monster, with one hit |
| Walking speed | You walk faster |
| Get items | Take what you want from a list of more than 2000 items |
| Travel | Go directly to a place that is already open in your game |
| Gold, full health and energy, luck, rain | Add 10,000 gold, fill up health and energy, get the best luck for today, or make it rain tomorrow |

## Questions

**Before you start**

| Question | Answer |
|---|---|
| Is it free? | Yes. You only need your own copy of Stardew Valley for the PC. |
| Can I download the finished game? | No. It would contain the files of Stardew Valley, and we may not share them. The converter makes it on your computer. |
| Which copy of the game do I need? | Version 1.6.15 for Windows, Mac or Linux, from Steam or GOG. Copies for phones and consoles do not work. |
| Which PSP models work? | The game is tested on a PSP-3000. The PSP-2000, PSP Go and PSP Street have the same amount of memory, so they should work in the same way. A PSP-1000 has half the memory. Support for it is experimental: the game passes its tests in an emulator with this memory size, but nobody has tried it on a real PSP-1000 yet. Reports from other models are welcome. |
| Do I need custom firmware? | Yes, for example ARK-4. A PSP with the original firmware cannot start the game. |
| Does it work on a PS Vita? | Nobody has tested it yet. |
| Can I play it without a PSP? | Yes, in the emulator PPSSPP. |
| How much space does it need? | 350 MB on the memory stick, and 2 GB on the computer during the conversion. |
| Does it need the internet? | No. You only need it to download the converter. |

**The game**

| Question | Answer |
|---|---|
| How fast does it run? | On a PSP-3000, it runs at 60 frames per second most of the time. |
| Which languages does it have? | English, German, Spanish, French, Italian, Portuguese, Hungarian, Russian, Turkish, Japanese, Korean and Chinese. |
| Is it the complete game? | Yes, all of the single-player game. See [What is in the game](#what-is-in-the-game). |
| Is there multiplayer? | No. |
| Can I use mods? | PC mods do not work. The game has its own [Mods page](#mods). |
| Can I use my saved games from the PC? | Yes, farms from version 1.6. See [Bring a farm from the PC](#bring-a-farm-from-the-pc). Farms from the PSP cannot go back to the PC. |
| Where are my saved games? | In `PSP/SAVEDATA` on the memory stick. The names of their folders start with `SDWV`. Copy these folders to your computer to have a backup. |
| How do I update the game? | Download `EBOOT.PBP` and replace the old file on the memory stick. See [Update the game](#update-the-game). Your saved games stay. |

**If something does not work**

| Problem | Answer |
|---|---|
| The converter says that game files are different. | A mod replaced them, or the version is not 1.6.15. On Steam, open the game's Properties > Installed Files and select Verify integrity. |
| The converter does not start, or stops with an error. | Select **Show details** and [open an issue](https://github.com/sidikulous/stardew-valley-psp/issues/new/choose) with this text. |
| The PSP shows a black screen when the game starts. | Turn off the plugins of the custom firmware. Then turn them on again one at a time to find the cause. |
| Something in the game is wrong. | See [Report a problem](#report-a-problem). |

## Controls

| Button | In the world | In menus |
|---|---|---|
| Analog stick, D-pad | Walk | Move the selection |
| Cross | Talk, open, pick up, place | Select |
| Square | Use the tool or item in hand | Secondary action |
| Circle, START | Open the game menu | Go back |
| Triangle | Open the crafting page | |
| L, R | Previous or next item. Hold one and press the other for the next toolbar row | Change the page |
| SELECT | Open the journal, or skip a cutscene | |

You can change the buttons on the options page.

## Report a problem

[Open an issue](https://github.com/sidikulous/stardew-valley-psp/issues/new/choose). Please write what you did and what happened, your PSP model, and the build number from the title screen. For a problem in the game, attach the log file `PSP/GAME/Stardew Valley/sdwv.log` from the memory stick. Each start of the game makes a new log. If you started the game again after the problem, attach `sdwv-1.log` too. Do not attach game files or the converted game.

## Source code

This repository contains the source code of the converter. It is written in Python with a small part in C.

| Path | Contents |
|---|---|
| `tools/converter/` | The window, and the scripts that make the downloads |
| `tools/convert.py` | The checks, the steps of the conversion and the command line |
| `tools/unpack/` | Reads the files of the game |
| `tools/pack/`, `tools/sfx/` | Convert pictures, maps, texts, sounds and music |
| `tools/lame/` | The MP3 encoder LAME, for the songs |
| `tools/pcsave/` | Converts a farm of the PC version |

To run it from the source code, install the packages in `tools/converter/requirements.txt` and a C compiler. Copy the folder `_internal/program` from a released converter, then start `python3 tools/convert.py GAME TARGET --program program`.

## License

The source code of the converter uses the [MIT License](LICENSE). The PSP program inside the released converter is free to use. You may not sell it. The licenses do not apply to Stardew Valley or to files converted from it. **Do not share your converted game.**

The converter includes [Qt](https://www.qt.io) with PySide6 (LGPL 3), [LAME](https://lame.sourceforge.io) 3.100 (LGPL 2, its source code is in `tools/lame/`), Python, Pillow and the font Pixelify Sans (OFL). The licenses are in the released converter.
