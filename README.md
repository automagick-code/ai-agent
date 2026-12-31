# Symphony

An AI agent for Windows that runs on your own PC. It talks with you, works with your files, programs and browser, and remembers how you like things done. The model runs on your graphics card, so your chats and files stay on your PC. What does go out: searches and pages it opens on the web, and whatever you set up yourself, such as an outside model or messages to your phone.

![A chat in Symphony](docs/pictures/chat.png)

## What it can do

- **Work with files and programs:** sort, write, change and search files, run commands, write and test code.
- **Work in your own browser** (Brave, Chrome or Edge), in tabs of its own: look things up, compare prices, fill in forms.
- **Jobs on a timer:** "look every morning at 8 and tell me when it is below 500".
- **Talk and dictate,** also into other programs. Speech is recognized on your PC.
- **Look for models that fit your card,** tune them and compare them.
- **Tell you what it did:** a diary of every step, and Undo for changed and deleted files.

You decide what it may do. Every permission can be set to allow, ask or never, for everything or for one website.

![Permissions](docs/pictures/permissions.png)

## What you need

- Windows 10 or 11, 64-bit
- An NVIDIA graphics card. 12 GB is what it was built with; smaller cards take smaller models. **Other cards were not tried.**
- 16 GB of memory or more, 32 GB for larger models
- 10 to 50 GB of free space, mostly for models

## Install

1. **[Download Symphony](https://github.com/automagick-code/ai-agent/archive/refs/heads/release.zip)** and open the zip file.
2. Double-click **Install Symphony** in it. Windows may warn, because the file is not signed: "More info", then "Run anyway". You can read what it does first: it is plain text.
3. Press Enter to take the usual folder. Everything goes into that one folder, Python too. No administrator rights are needed.

Then, in Symphony, under the gear at the bottom left:

4. **Models, Model settings, "Versions of llama.cpp on this PC":** get one. That is the program that runs the models.
5. **Models, Model library:** find a model and download it. Choose it below the message box, and write your first message.

**For your browser** there is one more step: Computer use, Browser shows how to put in the small extension. It takes a minute.

**New versions** come under General, Updates and start. **To repair** an installation, run Install Symphony again: chats, settings and models stay. **To remove it,** use Windows' "Installed apps"; it asks whether your chats and models shall stay.

## Good to know

- It is young, and one person builds it, with help from AI. Expect faults.
- An agent that can use your PC can also do harm. It keeps copies of what it changes, and it is careful at the start; look at the page Permissions before you allow more.
- Websites and documents can hold text that tries to give your agent orders. Symphony guards against that, but no guard is perfect. Do not leave it alone with your bank.
- Models make mistakes. Check what matters.

**How does it all work?** The [help](help/) explains it page by page; in Symphony it opens with the ? at the bottom left. It is still growing.

**Something is wrong?** General, Updates and start, "Report a problem" writes the technical part for you, without anything private.

## For people who want to change it

Python with the standard library only, no build step. Begin with [docs/CHANGING.md](docs/CHANGING.md); [docs/MAP.md](docs/MAP.md) says what each file does. Models that work on the code read [AGENTS.md](AGENTS.md).

License: [MIT](LICENSE). llama.cpp, whisper.cpp, sherpa-onnx, ffmpeg, Python and the models are not part of it; each has a license of its own and is fetched from its makers.
