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
   and can take 10-30 minutes. Everything stays inside this folder.

3. Double-click  Start ChatPG.bat  to play.
   A console window opens, the model loads, and your browser opens at
   http://127.0.0.1:8000. Keep the console window open while you play.

4. To stop, close the console window or press Ctrl+C, or double-click
   Stop ChatPG.bat.

Read USER_GUIDE.html (or USER_GUIDE.pdf) for the full guide with screenshots.
The examples folder has a sample character sheet and a sample lorebook.

REQUIREMENTS
------------

- Windows 10 or 11, 64-bit.
- About 10 GB of free disk space.
- 16 GB of RAM recommended for the 7B model; 8 GB works with a smaller model.
- An NVIDIA graphics card is optional but makes replies much faster.
- Internet for the first setup. After that, everything can run offline.

FIRST THING TO TRY
------------------

Open Characters -> Import -> examples\sample-character.json, then Scenes ->
Create Scene -> Play, and type a message. The guide's "Your first session"
section walks through the same steps.

WHERE THINGS LIVE
-----------------

- Your data:        backend\are.db
- Settings:         backend\.env
- Logs:             logs\
- Voice models:     backend\models\voice\
- Language model:   models\Qwen2.5-7B-Instruct-Q4_K_M.gguf
- Model server:     koboldcpp.exe

Back up backend\are.db while ChatPG is stopped. To reset everything, stop
ChatPG and delete backend\are.db; a fresh database is created on the next start.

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
