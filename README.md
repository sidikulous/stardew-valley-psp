# Stardew Valley for the PSP

An unofficial port of **Stardew Valley 1.6.15** to the Sony PSP: the complete single-player game, with the rules of the PC version, on a 480 x 272 screen.

**You need your own copy of the game.** The converter on this page reads your copy and makes the PSP version from it on your computer. It contains no game files, and it does not change your copy.

![The converter](converter.png)

> This is a fan project. It is not made, supported or endorsed by ConcernedApe. Stardew Valley and all its content belong to ConcernedApe. Please [buy the game](https://www.stardewvalley.net).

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
- A PSP with custom firmware, for example ARK-4, or the emulator PPSSPP

1. Open the converter.
2. Select the folder of Stardew Valley. In Steam, right-click the game and select Manage > Browse local files to see where it is. The converter checks the version and the files.
3. Select a folder for the result, for example the desktop.
4. Select **Convert**. This takes a few minutes.
5. Copy the new folder `Stardew Valley` to `PSP/GAME` on the memory stick of your PSP.
6. On the PSP, select Game > Memory Stick > Stardew Valley.

For PPSSPP, open `EBOOT.PBP` in the new folder.

**New version later?** Run the new converter with the same folder for the result, then copy the files that it names. Your saved games stay.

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

## Questions

| Question | Answer |
|---|---|
| Which PSP models work? | The game is tested on a PSP-3000. The PSP-2000, PSP Go and PSP Street have the same amount of memory, so they should work in the same way. A PSP-1000 has half the memory. Support for it is experimental: the game passes all tests in an emulator with this memory size, but nobody has tried it on a real PSP-1000 yet. Reports from other models are welcome. |
| Can I use my saved games from the PC? | Yes, farms from version 1.6. See [Bring a farm from the PC](#bring-a-farm-from-the-pc). Farms from the PSP cannot go back to the PC. |
| Is there multiplayer? | No. |
| Which languages does it have? | All 12 languages of the game. |
| Can I use mods? | PC mods do not work. The game menu has a Mods page with some optional features. They are off at the start. |
| The converter says that game files are different. | A mod replaced them, or the version is not 1.6.15. On Steam, open the game's Properties > Installed Files and select Verify integrity. |
| The converter does not start, or stops with an error. | Select **Show details** and [open an issue](https://github.com/sidikulous/stardew-valley-psp/issues/new/choose) with this text. |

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
