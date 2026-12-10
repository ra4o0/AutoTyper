<p align="center">
  <img src="AutoTyper.png" alt="AutoTyper" width="180">
</p>

# AutoTyper

**Paste your text, click any text box, and AutoTyper types it out for you** with natural speed, optional typos and automatic corrections.

Free, open source, and no installation. **Download one file, run it, done.**

Made by **ra4o**.

---

## Download

1. Go to the [**Releases**](../../releases) page.
2. Download **`AutoTyper.exe`**.
3. Double-click it.

That's all. You don't need Python, you don't need to install anything, and there are no extra files. Everything the app needs is packed inside that one `.exe`.

> **Windows shows "Windows protected your PC"?**
> That happens with any new app from an independent developer, because code-signing certificates cost money. Click **More info**, then **Run anyway**. See [Is it safe?](#is-it-safe) below if you'd like to check for yourself first.

Windows 10 and 11, 64-bit.

---

## Is it safe?

You shouldn't have to take anyone's word for it, so here's what you can check yourself.

- **It's fully open source.** The whole program is one file, [`autotyper.py`](autotyper.py). Read it, run it, or build the exe yourself. The exe in Releases is built from exactly this code.
- **No internet access.** The code doesn't import any networking libraries, doesn't send anything anywhere, and has no analytics, telemetry or auto-update.
- **No keystroke logging.** The app listens for keys globally only so your hotkeys (F8 start, F9 pause, Esc stop) work while another window is focused. It compares them against your hotkeys and does not store or send what you type.
- **Settings stay on your PC.** The only file it writes is `%APPDATA%\AutoTyper\settings.json` (theme, speed and similar). Delete that folder and nothing is left behind.
- **It only types text you pasted.** It types into whichever window you click, and only when you press Start. Esc stops it immediately.

### Antivirus warnings

Some antivirus programs flag apps that simulate keyboard input, or apps packaged with PyInstaller, even when they are harmless. This is called a false positive. If that happens:

- Upload `AutoTyper.exe` to [VirusTotal](https://www.virustotal.com) and look at the full result. One or two obscure engines flagging a PyInstaller file is a common false alarm.
- Or skip the exe completely and [run it from source](#run-from-source) or [build it yourself](#build-it-yourself).

### Verify your download

Each release lists a SHA-256 checksum. To check that your file matches, open PowerShell in the download folder and run:

```
Get-FileHash .\AutoTyper.exe -Algorithm SHA256
```

The result should match the checksum on the release page.

---

## Features

- Types into any app or web page: browsers, editors, chat windows, forms
- Adjustable **speed**, **typo chance** and **speed variation**, each with a slider and a number box that stay in sync
- Typos get noticed and fixed with Backspace, like a person would
- Natural pauses at punctuation, plus optional late typo fixes
- Presets: **Careful**, **Casual**, **Fast**, **Chaos**
- Start delay (countdown) so you have time to click into the target field
- Live preview with progress bar and estimated time left
- Global hotkeys: **F8** start, **F9** pause, **Esc** stop. All rebindable, including combos like Ctrl+Alt+T
- 12 themes, window opacity, always-on-top and adjustable UI size
- Settings save automatically, with a "Reset all settings" button
- Small, smooth interface that always fits on your screen

---

## How to use it

1. Open `AutoTyper.exe` and paste your text into the box.
2. Pick a preset, or set speed, typo chance and variation yourself.
3. Press **Start** (or **F8**).
4. Click into the text field where it should type before the countdown ends.
5. **F9** pauses and resumes. **Esc** stops.

---

## What it's useful for

- **Accessibility:** help for people who find long typing painful or difficult
- **Repetitive data entry:** fill the same text into forms or fields again and again
- **Testing:** simulate human typing to test forms, editors and input handling
- **Demos and screen recordings:** clean, repeatable typing for tutorials and videos
- **Typing and UI experiments:** try realistic typing patterns

### Disclaimer

AutoTyper is a tool, and what you use it for is up to you. I'm not responsible for how it's used or for anything that results from using it, including breaking the rules of a school, workplace, website or game. You're responsible for following the rules that apply to you. The software is provided "as is", without warranty of any kind (see the [LICENSE](LICENSE)).

---

## Run from source

For people who'd rather not run a downloaded exe. Needs Python 3.10+ on Windows.

```
py -m pip install -r requirements.txt
py autotyper.py
```

## Build it yourself

You don't need this to use the app. It's here so anyone can check that the exe matches the source.

```
build.bat
```

The result is `dist\AutoTyper.exe`. It installs PyInstaller and packs the program into a single file.

---

## Troubleshooting

| Problem | What to try |
|---|---|
| Nothing gets typed | Click into the target text field **after** pressing Start, before the countdown ends. |
| Typing doesn't work in one specific app | Windows doesn't let normal programs type into apps running as administrator. Run AutoTyper as administrator too. |
| Hotkeys don't respond | Another program may be using the same key. Change it under **Settings → Keybinds**. |
| Window looks too big or small | **Settings → Appearance → UI size**, or **Settings → Behavior → Reset all settings**. |
| Want a clean start | Close the app and delete `%APPDATA%\AutoTyper`. |

---

## Contributing

Bug reports and ideas are welcome. Open an [issue](../../issues). Pull requests are fine too.

## License

MIT. Free to use, change and share. See [LICENSE](LICENSE).
