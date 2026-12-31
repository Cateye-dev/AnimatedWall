<div align="center">

<img src="docs/logo/logo.png" width="92" height="92" alt="Animated Wall logo">

# Animated Wall

**Free live wallpaper creator with 1-click export to Wallpaper Engine, Lively Wallpaper & Steam Workshop.**<br>
Drop any picture and watch it come alive offline in ~10 seconds — or describe a wallpaper in your own AI chat.<br>
No API keys. No coding. No GPU required.

<p>
  <a href="https://github.com/Cateye-dev/AnimatedWall/releases/latest"><img src="https://img.shields.io/github/v/release/Cateye-dev/AnimatedWall?style=for-the-badge&color=e3c89c&labelColor=211b16&label=Download" alt="Latest Release"></a>
  <img src="https://img.shields.io/badge/Exports%20to-Wallpaper%20Engine%20%C2%B7%20Lively-e3c89c?style=for-the-badge&labelColor=211b16" alt="Exports to Wallpaper Engine & Lively">
  <img src="https://img.shields.io/badge/Windows-10%20%2F%2011%20(64--bit)-e3c89c?style=for-the-badge&labelColor=211b16" alt="Windows 10/11 64-bit">
  <img src="https://img.shields.io/badge/Offline%20AI-No%20API%20Keys-e3c89c?style=for-the-badge&labelColor=211b16" alt="Offline AI, No API Keys">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-e3c89c?style=for-the-badge&labelColor=211b16" alt="MIT License"></a>
</p>

<p>
  <a href="https://github.com/Cateye-dev/AnimatedWall/releases/latest"><b>Download for Windows</b></a>
  &nbsp;·&nbsp;
  <a href="#live-demos">Live demos</a>
  &nbsp;·&nbsp;
  <a href="#how-it-works">How it works</a>
  &nbsp;·&nbsp;
  <a href="#export--steam-workshop">Export & Workshop</a>
  &nbsp;·&nbsp;
  <a href="#install">Install</a>
  &nbsp;·&nbsp;
  <a href="#is-it-safe">Safety</a>
  &nbsp;·&nbsp;
  <a href="README.ru.md"><b>Русский</b></a>
</p>

<br>

<img src="docs/pictures/demo-ui.gif" width="880" alt="Animated Wall window live: more snow with one slider, then Lively and Calm in one click">

<sub><i>Real-time tuning inside Animated Wall — live sliders, per-effect checkboxes, versions, and 1-click export.</i></sub>

</div>

<br>

> **A companion studio, not a rival.**
> Animated Wall does not replace [Wallpaper Engine](https://store.steampowered.com/app/431960/Wallpaper_Engine/) or [Lively Wallpaper](https://apps.microsoft.com/detail/9NTM2QC6QWS7) — it is a free open-source tool built to help their communities create, tune, and publish live wallpapers in seconds without painting masks or writing shaders by hand.

| 1. Create | 2. Tune live | 3. Export in one click |
|---|---|---|
| Drop your own image **offline**, browse **open galleries**, animate a **drawn character**, or describe any scene in **ChatGPT / Gemini / Claude / Ollama**. | Toggle every layer with a checkbox, move sliders, preview music reactivity & pause, or ask in plain words (*“falling petals”*, *“slower”*). | Send straight to **Wallpaper Engine**, **Lively Wallpaper**, or both — with **Steam Workshop** title, genre, cover & CC credits ready to go. |

---

## What's new in 1.2.6

- **Depth.** The program works out what is near and what is far, offline. Move the new **Depth** slider and the near things shift a little against the far ones, following the mouse. It starts at zero.
- **Fairy lights.** The bulbs on a Christmas tree twinkle one by one, each in its own colour.
- **Lamps and candles in their real colour**, with a soft glow around everything bright.
- **Lightning on any sky.** Press **Add** or write “lightning” in your own language.

**In 1.2.5:** 13 more languages next to English and Russian (Deutsch, Español, Français, Bahasa Indonesia, Polski, Português (Brasil), Tiếng Việt, Türkçe, Čeština, 日本語, 한국어, 简体中文, 繁體中文), requests and picture search in each of them, and the plain installer again.

**In 1.2.4:** a portable version that needs no installing, a “Check for updates” button in the chat menu and a language list with search.

**And in 1.2.2:**

- **Livelier characters.** Eyes follow the cursor and blink cleanly, bangs stay put over them, and eyes drawn closed stay closed. Every visible part of the body has its own slider.
- **Animals breathe too**, on a slider separate from the person next to them.
- **Calm from the start.** Speed and strength are picked to suit the scene. **Calm / Natural / Lively** change the pace in one click, and **Original** shows the untouched picture while you hold it.
- **The chat gets out of the way.** Its window closes once the answer is checked, and **Reopen chat** brings back the same conversation.
- **Tighter security.** Code from a chat has fewer ways out, your requests no longer land in the Windows clipboard history or the cloud clipboard, and a saved Pixabay key is encrypted.

---

## Live demos

A picture does not become a heavy video loop. Animated Wall moves only what would move in real life — keeping the original artwork sharp and your PC nearly idle.

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/pictures/demo-lighthouse.gif" width="100%" alt="Offline AI demo: stormy lighthouse with sea waves, moon, beam, lit windows and lightning"><br>
      <b>100% Offline AI — Stormy Lighthouse</b><br>
      <sub>Sea waves, moon glow, lighthouse beam, lit windows & lightning detected locally on your PC — no chat, no internet.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/pictures/demo-fireplace.gif" width="100%" alt="Offline AI demo: cozy fireplace, flickering candle, coffee steam and 1-click window rain"><br>
      <b>100% Offline AI — Fireplace + 1-Click Window Rain</b><br>
      <sub>Fire, flickering candle & rain behind glass — edge masks fit automatically around the window frame.</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/pictures/demo-wishes.gif" width="100%" alt="Offline Wishes demo: mountain river with morning fog, falling sakura petals and flock of birds"><br>
      <b>Offline Wishes in Plain Words</b><br>
      <sub>Type <i>“falling pink petals, a flock of birds, fog”</i> — understood offline on your device and occluded behind mountain peaks.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/pictures/find-en.jpg" width="100%" alt="Find a picture: paintings from open-access museums with automatic water and sky badges"><br>
      <b>Find a Picture — Free Open Galleries</b><br>
      <sub>Wikimedia Commons Featured Pictures, WordPress Photos & three open-access museums — author & license travel straight to Steam Workshop.</sub>
    </td>
  </tr>
</table>

---

## How it works

### From a picture, offline
Drop any image into the window. Animated Wall uses small on-device models to find the **sky, clouds, water, stars, fire, candles, lamps, fairy lights, moon, lightning, and windows**, and brings the picture to life in about ten seconds.

- Turn off anything you do not need with a single checkbox (hover a label to highlight that exact region).
- Add **rain, snow, stars, fog, fireflies, dust** — plus **15 extra effects** (lightning, petals, autumn leaves, feathers, birds, northern lights, rainbow, shooting stars, bubbles, sparks, butterflies, and more) by button or in plain words: *“falling petals”*, *“a flock of birds far away”*, *“northern lights”*, *“slower”*.
- No chat, no account, no GPU — and your picture never leaves your computer.

### From a ready picture
Do not have a picture handy? Open **Find a picture**: curated **Wikimedia Commons** Featured Pictures, **WordPress Photo Directory**, and public-domain paintings from the **Art Institute of Chicago**, **Cleveland Museum of Art**, and **The Met**.

- Every visible card is scanned locally to badge what will come alive (*water*, *sky*, *fire*).
- Pictures can be freely modified and shared; Animated Wall automatically preserves the **author, license, and source link** inside the wallpaper and your Steam Workshop description.

### Drawn characters come alive too
Drop an illustration with a character and Animated Wall detects the face, eyes, hair, and clothes locally:

- **Breathing, blinking, and eye tracking** that follows your mouse cursor (even while adjusting sliders).
- **Hair and clothes swaying** in the wind, with individual sliders for every movement.
- **Animals** in the picture breathe as well, on their own slider.
- Works best on a large front-facing portrait; in profile, the character breathes and hair/clothes sway; from behind or far away, they breathe gently.

### From words or a picture via your AI chat
Want generative patterns, particle fields, audio visualizers, or custom edits (animals, vehicles, new objects)?

1. Describe the wallpaper — or drop a picture and say what should move.
2. Animated Wall opens your regular **ChatGPT**, **Gemini**, **Claude** (or any custom web chat URL) side-by-side in your browser, pastes the structured request, and sends it.
3. Press **Copy** when the chat finishes (or **Download** if it drew an image). Animated Wall picks up the answer, validates it in a hidden sandboxed browser, and shows it moving.

<p align="center">
  <img src="docs/pictures/start-en.jpg" width="840" alt="Animated Wall start screen with four creation modes and recent wallpapers">
</p>

---

## Export & Steam Workshop

Animated Wall is built to plug cleanly into the wallpaper player you already use:

- **Wallpaper Engine** — Finds your Steam library automatically, creates/updates a clean `myprojects` web wallpaper with an automatic property & audio adapter, preserves your `workshopid` so re-exports never duplicate Steam Workshop items, and includes a dedicated **Steam Workshop** sheet (auto-guessed genre, description, age rating, square cover, CC attribution, and step-by-step hints over Wallpaper Engine's own UI).
- **Lively Wallpaper** — Supports both the **Microsoft Store** version and the standalone installer, packs `LivelyInfo.json` + `LivelyProperties.json` + thumbnails, activates the wallpaper, and resets cached defaults on re-export.
- **Both at once** — Export to both libraries simultaneously while keeping only one active on your desktop.

---

## Install

1. Download **`AnimatedWall-…-setup.exe`** (user-level installer, no administrator rights needed) or **`AnimatedWall-…-portable.zip`** (portable build — unzip anywhere or onto a USB drive and run `Animated Wall.exe`) from [**Releases**](https://github.com/Cateye-dev/AnimatedWall/releases/latest). While the `portable` marker file sits next to the `.exe`, all wallpapers, settings, and logs stay inside the local `data/` folder.
2. Windows may show SmartScreen (*“Windows protected your PC”*) because this free open-source build does not have a paid code-signing certificate yet. Click **More info → Run anyway** (each release links its VirusTotal scan).
3. Install [**Lively Wallpaper**](https://apps.microsoft.com/detail/9NTM2QC6QWS7) (free) or [**Wallpaper Engine**](https://store.steampowered.com/app/431960/Wallpaper_Engine/) if you do not have either yet.

**Requirements:** Windows 10 or 11 (64-bit) · Microsoft Edge or Google Chrome · No dedicated GPU required (only needed for heavier scenes; the engine automatically scales quality on weak GPUs) · An AI chat account is optional and only needed for text-to-wallpaper mode.

---

## Is it safe?

- **Sandboxed AI code:** Any HTML/JS code written by a chat is treated as untrusted. It is scanned statically, tested in an offline headless browser, and locked inside a strict CSP + runtime sandbox (`lock.js` + `iframe sandbox`) with zero network, file, or host access. The exact same lock ships inside wallpapers exported to Lively and Wallpaper Engine.
- **Local by default:** Your own pictures and plain-word wishes are analyzed locally on your PC. A chat sees your picture only when you explicitly ask the chat.
- **Network transparency:** The app connects to the internet **only** when you open *Find a picture* (sending only your search query to public image APIs) or when you manually click **Check for updates** in the menu (a single `HEAD` request to GitHub Releases, never in the background).
- **Zero telemetry:** Nothing is sent to the author — no analytics, no prompts, no images, not even your current version number in headers. Error details stay in `%LocalAppData%\Animated Wall\log.txt` (or `data\log.txt` in portable mode).
- **Respectful clipboard & Downloads:** Watched only while waiting for a chat answer, taking only tagged responses and newly downloaded images from that chat.

### Your chat account
AI chat services prohibit automated scraping, and violating their terms risks your account. That is why **you** always press **Copy** and **Download**. Claude's terms are stricter, so you also press **Enter** there by default (an opt-in checkbox is available at your own risk).

---

<details>
<summary><b>Use your own local model (Ollama, LM Studio, llama.cpp)</b></summary>

<br>

If you already run **LM Studio**, **Ollama**, or **llama.cpp** locally, Animated Wall can talk to it directly instead of opening a browser chat:

1. Open the chat menu in the header and choose **Other**.
2. Enter your local server address, e.g. `http://localhost:11434`.
3. Optionally pick a specific model after `#`: `http://localhost:11434#qwen3-vl:8b`.

The model should support vision inputs and a context window of ~16k tokens. Responses arrive automatically — nothing to copy. Everything else in Animated Wall works without a local LLM.

</details>

<details>
<summary><b>Run and build from source (Python 3.12)</b></summary>

<br>

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m animated_wall
```

- **Build & verify installer:** Install PyInstaller (and Inno Setup 6 for the `.exe` installer), then run `python tools/build.py --check`.
- **Run tests:** `python -m unittest discover tests` (uses headless Edge/Chrome and hidden desktop; nothing appears on screen).
- **Architecture & design docs:** [docs/README.md](docs/README.md) (in Russian).

</details>

---

## License

[MIT](LICENSE). Bundled open-source components and ONNX model licenses are listed in [THIRD-PARTY.md](THIRD-PARTY.md).

<sub>Animated Wall is an independent open-source project and is not affiliated with OpenAI, Google, Anthropic, Lively Wallpaper, Wallpaper Engine, or Steam.</sub>
