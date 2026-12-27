# Animated Wall

[Русский](README.ru.md)

Make your own live wallpaper for Windows. Give it a picture, and the picture comes alive right on your computer. Or describe
a wallpaper in words, and the AI chat you already use makes it. Either way it ends up moving on your desktop through Lively
Wallpaper or Wallpaper Engine. No API keys, no code. Free and open source.

![Animated Wall: a winter lake with sliders for snow, water and northern lights](docs/pictures/tune-en.jpg)

## How it works

**From a picture, offline.** Drop it into the window. Animated Wall finds the sky, the water, the stars, the fire, the
candles, the lamps and the moon by itself and shows the picture alive about ten seconds later. Turn off what you do not need,
add rain, snow, stars or fog with one press. Or ask in your own words: “falling petals”, “a flock of birds far away”, “northern
lights”, “slower”. No chat, no account, and the picture never leaves your computer.

**From a ready picture.** Do not have one? Press “Find a picture”: the best photos of Wikimedia Commons, the photos of WordPress
and paintings from three museums. Such pictures may be changed and shared. Animated Wall writes down the author and the license,
and they go to the Steam Workshop together with the wallpaper.

![Find a picture: paintings from museums, and what will move in most of them](docs/pictures/find-en.jpg)

**A drawn character comes alive too.** They breathe, blink and follow your mouse with their eyes, and the wind moves their
hair and clothes. The program finds the eyes and the hair by itself, and every movement has its own slider. A large face that
looks at you works best. In profile the character breathes and the wind plays with the hair and clothes. From behind or far
away they only breathe.

**From words, or from a picture with a chat.**

1. You describe the wallpaper, or give a picture and write what should move in it.
2. Animated Wall opens your chat in a normal browser window next to it, puts the request in and sends it. ChatGPT, Gemini
   and Claude are supported, any other chat can be added by its address.
3. When the chat has answered, you press “Copy” in it, or “Download” if it drew a picture. Animated Wall picks the answer
   up, checks it and shows the wallpaper already moving.

Then move the sliders until you like it, or ask for a change in your own words. Press “Export”, and the wallpaper goes to
Lively, to Wallpaper Engine or to both at once.

A picture does not become a video. Animated Wall only moves the places that would move in real life. The picture stays as it
was, and the computer hardly notices the wallpaper. If the program misses something, the chat can show it the place. The chat is
also the one to ask about animals and vehicles.

![The first page: what to make, and the wallpapers made before](docs/pictures/start-en.jpg)

## Install

1. Get `AnimatedWall-…-setup.exe` from [Releases](https://github.com/Cateye-dev/AnimatedWall/releases). It does not need
   administrator rights.
2. Windows may say that it protected your PC: the program is not signed yet. Press “More info”, then “Run anyway”.
3. Install [Lively Wallpaper](https://apps.microsoft.com/detail/9NTM2QC6QWS7) (free) or
   [Wallpaper Engine](https://store.steampowered.com/app/431960/Wallpaper_Engine/) if you have neither.

You need Windows 10 or 11 (64-bit) and Microsoft Edge or Google Chrome. No graphics card is required. For wallpapers from a
description you also need an account in one of the chats.

## Is it safe?

- The code of a wallpaper comes from a chat, so Animated Wall treats it as a stranger's. It is checked first, then runs in a
  closed frame without access to the network, to your files or to the program. The same lock goes with it to Lively and
  Wallpaper Engine.
- Your own picture is looked at on your computer. A chat gets it only if you ask the chat about it yourself. Wishes in words are
  understood on your computer too, without the internet.
- The program itself goes to the internet only from the “Find a picture” sheet: it sends the words you search for and gets pictures.
- Animated Wall sends nothing to its author: no statistics, no descriptions, no pictures. If something breaks, the details
  are in `log.txt` on your own computer.
- It looks at the clipboard and at the Downloads folder only while it waits for an answer, and takes only its own.

## Your chat account

The chats do not let programs collect their answers, and it is your account that could be closed for it. That is why “Copy”
and “Download” are always pressed by you. The terms of Claude are stricter: there you press Enter as well. A checkbox can
hand that press over to the program. It is off by default, and with it on, the risk is yours.

## Your own model

If LM Studio, Ollama or llama.cpp already runs on this computer, Animated Wall can ask it instead of a chat. Open the list of
chats, choose “Other” and enter the address of the server, for example `http://localhost:11434`. To name the model yourself,
add it after a hash: `http://localhost:11434#qwen3-vl:8b`. It has to understand pictures and have a context of about 16 thousand
tokens. Answers come by themselves, there is nothing to copy. This is for those who already keep a model: everything else works
without it.

## From source

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m animated_wall
```

Python 3.12. To build the program and the installer, add PyInstaller and, for the installer, Inno Setup, then run
`python tools/build.py --check`. Tests: `python -m unittest discover tests`. They need Edge or Chrome and show nothing on the
screen. How everything is made and why is described in [docs](docs/README.md), in Russian.

## License

[MIT](LICENSE). What else is inside the built program: [THIRD-PARTY.md](THIRD-PARTY.md). Animated Wall is not affiliated
with OpenAI, Google, Anthropic, Lively Wallpaper, Wallpaper Engine or Steam.
