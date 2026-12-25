# The app
Start: double-click `run.bat`. If nothing appears, `run_debug.bat` shows why. Closing the window stops the model and the app.
It runs on Python's standard library only: edit a file, restart the app, done.
How it is built, folder by folder: `../docs/2-APP.md`. Tests: `../docs/10-TESTING.md`.

Safety: it listens on this PC only (127.0.0.1), and every call needs a key that only the app's own page can read. New tools and commands belong behind this and behind the permissions (`../docs/4-TOOLS.md`), never around them.
