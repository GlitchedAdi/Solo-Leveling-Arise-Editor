<img src="solark.png" width="96" alt="Solark logo">

# Solark

A save editor for the single-player game **Solo Leveling: ARISE OVERDRIVE** on Windows. Pick what you want, and Solark backs up your save, makes the changes and checks them.

![Solark home page](docs/home.png)

## What it can do

| Category | What it does |
|---|---|
| Weapons | Adds weapons, or swaps one you own for a better version |
| Outfits and hair | Adds outfits, hairstyles and face accessories that are not paid DLC or Steam-tradable |
| Emotes, profile items, titles | Adds ones the game gives as rewards |
| Gold and materials | Raises amounts, up to 99,999,999 gold and 99,999 of each material |
| Sung Jinwoo | Sets each stat directly, or adds stat points, skill points and [Identity] Skill Scrolls to spend in the game |
| Skill trees | Learns every skill of the trees you tick, in the loadout you are using |
| Shadows | Raises level, promotion and advancement to the maximum |
| Hunter skills and advancement | Raises them to the maximum |
| Artifacts | Enhances them to the maximum level and gives both bonus stats the best roll the game allows |

Paid DLC and items that can be moved to a Steam inventory are not offered.

![Artifacts page](docs/artifacts.png)

## Install

Download **Solark.exe** from the [latest release](https://github.com/GlitchedAdi/Solo-Leveling-Arise-Editor/releases/latest) and double-click it. There is nothing to install.

Windows may show "Windows protected your PC", because Solark.exe is not signed. Each release lists the file's SHA-256, so you can check that your download is the same file. If you would rather not run an .exe, run Solark from its code instead:

1. Install [Python 3.11 or newer](https://www.python.org/downloads/) and tick **Add Python to PATH**.
2. Download this project: **Code > Download ZIP**, then unzip it.
3. Open a terminal in that folder and run:

   ```
   python -m pip install -r requirements.txt
   ```

4. Double-click **Solark.bat**.

Solark looks for the game and your newest save by itself. If it can't find the game, it asks you for the folder. You need the game installed, because Solark opens saves with the game's own `sqlcipher.dll`.

To build Solark.exe yourself, run `python -m pip install pyinstaller` and then `python -m PyInstaller Solark.spec`. The file appears in `dist`.

## Use

1. Pick what you want: use a shortcut on Home, or tick items in a category.
2. Close the game.
3. Choose **Review and apply**.
4. Start the game.

If you don't like the result, close the game and choose **Undo last change**.

## How it protects your save

- All changes are made on a copy. The copy is compared with your save, row by row, before it is installed.
- Your whole save slot is backed up to `Documents\Solark\Backups` before every change and every undo.
- It won't install or undo while the game is running, or if you have played since the copy was made.
- It refuses saves whose structure it doesn't recognise, for example after a game update.

Each backup can be about 150 MB, so delete old ones now and then. Keep the newest, because Undo needs it.

## Good to know

Solark is new and has been tested with one player's save and one game version. Keep your own backup of anything you care about.

Solark is free software under the [GNU GPL version 3](LICENSE).

This is a fan-made project for your own single-player save. It is not made, supported or endorsed by the game's developers or publisher.
