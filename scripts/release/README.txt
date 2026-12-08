ChatPG - Windows test build
===========================

ChatPG is a local-first AI roleplay engine. It runs on your own computer and
keeps your characters, scenes, conversations and memories in a single database
file. Nothing is uploaded unless you choose a cloud language model.

QUICK START
-----------

1. Extract this whole folder somewhere normal, such as C:\ChatPG.
   Avoid Program Files and OneDrive-synced folders.

2. Double-click  START HERE.bat  (first time only).
   It downloads the private Python runtime, the app's packages, the language
   model server and the Qwen2.5 7B model (about 4.5 GB). This needs internet
   and can take 10-30 minutes. Almost everything stays inside this folder;
   see WHERE THINGS LIVE below for the few files it puts in your user profile.

3. Double-click  Start ChatPG.bat  to play.
   A console window opens, the model loads, and your browser opens at
   http://127.0.0.1:8000. Keep the console window open while you play.

4. To stop, close the console window or press Ctrl+C, or double-click
   Stop ChatPG.bat.

Read USER_GUIDE.html (or USER_GUIDE.pdf) for the full guide with screenshots.
The examples folder has a sample character sheet and a sample lorebook.

CHECK YOUR PC (optional)
------------------------

Double-click  Check My PC.bat  before setup. It shows your Windows version,
memory, free disk space and graphics card, says in plain words whether this
PC can run ChatPG, and saves pc-specs.txt in this folder. It only reads
information and changes nothing. If you need help, send that file to whoever
gave you ChatPG.

REQUIREMENTS
------------

- Windows 10 or 11, 64-bit.
- 10 GB of free disk space minimum; 15 GB recommended.
- 8 GB of RAM minimum; 16 GB is recommended for the 7B model in this build.
- An NVIDIA graphics card with 4 GB of video memory or more is used
  automatically. 6 GB or more is recommended for the 7B model.
- Internet for the first setup. After that, everything can run offline.

FIRST THING TO TRY
------------------

Open Characters -> Import -> examples\sample-character.json, then Scenes ->
Create Scene -> Play, and type a message. The guide's "Your first session"
section walks through the same steps.

WHERE THINGS LIVE
-----------------

Inside this folder:
- Your data:        backend\are.db
- Settings:         backend\.env
- Logs:             logs\
- Voice models:     backend\models\voice\
- Language model:   models\Qwen2.5-7B-Instruct-Q4_K_M.gguf
- Model server:     koboldcpp.exe
- Python for the app: backend\.venv\

Outside this folder (in your own Windows user profile):
- Private Python 3.12:  %APPDATA%\uv\python        (about 65 MB)
- Installer cache:      %LOCALAPPDATA%\uv\cache
- AI models for memory and speech input:
                        %USERPROFILE%\.cache\huggingface   (a few GB)

Setup needs no administrator rights. It adds no Windows service, no startup
program and no Control Panel entry.

Back up backend\are.db while ChatPG is stopped. To reset everything, stop
ChatPG and delete backend\are.db; a fresh database is created on the next start.

UNINSTALLING
------------

Stop ChatPG, then delete this whole folder. That removes the app, the language
model and your data (copy backend\are.db somewhere first if you want to keep
your characters and chats). The three items in your user profile above are
left behind; they are safe to delete, but leave %APPDATA%\uv\python alone if
you use uv for other projects.

TROUBLESHOOTING
---------------

The browser opens but replies fail:
  The model server is still loading or did not start. Check the console window
  and logs\koboldcpp.err.log. On a slow machine the first load can take minutes.

"Backend: offline" in the sidebar:
  The app did not start. Look at the last lines in the console window and in
  logs\backend.err.log. The usual cause is another program using port 8000.

Port 8000 already in use:
  Close the other program, or run Stop ChatPG.bat and try again.

Windows SmartScreen or antivirus warning:
  This test build is unsigned. Choose More info -> Run anyway only if you got
  the ZIP from the release page you trust. Some antivirus tools are aggressive
  about Python launchers; excluding the ChatPG folder usually helps.

The first start is slow:
  The model is loading into memory and some voice/speech models may still be
  downloading. Later starts reuse them.

Replies take several seconds per line:
  The console window shows "GPU (24 of 29 layers)" when the graphics card is
  being used, or "CPU" when it is not. On a laptop, plug in the power supply
  and set the Windows power mode to High performance, close other GPU-heavy
  apps, then start again. If it still says CPU and the laptop has an NVIDIA
  card, check logs\koboldcpp.err.log.

Read aloud is silent:
  The voice may still be downloading. Open the character sheet and use
  Preview voice. Check that your speakers are on.

The microphone does not work:
  Allow microphone access for 127.0.0.1 in your browser. Speak clearly and
  check the input device in Windows settings.

A scene will not accept messages:
  The scene has ended. Click Reopen in the notice above the message box.

MORE HELP
---------

USER_GUIDE.html covers characters, chat, scenes, memories, the lorebook, DM
commands, guardrails, voice, settings, privacy and troubleshooting, with
screenshots.

This is a work-in-progress test build. Save a copy of backend\are.db before
trying a newer version.
