# Voice-to-Text Windows

A Windows desktop app for dictation. Press a global shortcut to start speaking. In the default Live mode, Persian and English are recognized on your PC. The app stays in the notification area; while you dictate, a small floating widget shows draft words. The app inserts confirmed words into the focused text field. The bundled Vosk models work offline. Other languages use Google's online phrase recognition.

[Download the latest release](https://github.com/mostafaafrouzi/Voice-to-Text-Windows/releases/latest) · [فارسی](README.fa.md) · [Report an issue](https://github.com/mostafaafrouzi/Voice-to-Text-Windows/issues)

## Screenshots

![Floating widget showing a sample Persian dictation preview](docs/screenshots/live-dictation.png)

![English settings with keyboard layout following and favorite languages](docs/screenshots/settings-en.png)

## Install and dictate

1. Run `VoiceToText-Setup-vX.Y.Z.exe`, or extract the entire `VoiceToText-Portable.zip` archive and run `VoiceToText.exe` inside it.
2. Place the text cursor in Notepad or another application. Press `Ctrl+Alt+V` or left-click the app icon in the notification area. Windows may place the icon behind the `^` arrow; drag it onto the taskbar to keep it visible.
3. Speak. Keep the cursor in the destination field as you dictate. Press the shortcut or click the icon again to stop, then wait until the icon turns gray. Recording also stops after a period of silence; you can change this in settings.
4. Use the tray menu to cancel a dictation, copy the latest transcript, show the widget, choose a spoken language, or open settings.

The installer targets Intel and AMD x64 PCs running Windows 10 version 1809 or later. Starting with 2.5.2, Windows 11 on ARM64 (including Snapdragon Surface devices) can install the x64 build through Windows emulation. Windows 10 on ARM and 32-bit Windows cannot run this build. Windows 10 installation and upgrade still need verification. Packaged builds include Python. A microphone is required for dictation.

## Languages, shortcuts and tray controls

- Left-click the tray icon to start or finish. Right-click for languages, settings, About and transcript actions.

  | Icon | State |
  | :---: | --- |
  | <img src="docs/screenshots/tray-idle.png" width="24" alt="Gray tile with a sound wave and text cursor"> | Off, ready to dictate |
  | <img src="docs/screenshots/tray-listening.png" width="24" alt="Green tile with a sound wave"> | On, recording |
  | <img src="docs/screenshots/tray-transcribing.png" width="24" alt="Orange tile with three dots"> | Finishing the text |
  | <img src="docs/screenshots/tray-error.png" width="24" alt="Red tile with an exclamation mark"> | The last dictation had a problem |

- The floating widget opens when a dictation starts and closes shortly after it ends. To keep it open, choose **Show widget** in the tray menu.
- Turn on **Start with Windows** in settings or the tray menu to have the app start silently in the notification area.
- Press `Ctrl+Alt+V` to dictate or `Ctrl+Alt+L` to cycle through favorites. In Settings, check and drag languages into your preferred order. You can also assign shortcuts for individual languages, cancellation, copying and showing or hiding the widget.
- Enable keyboard layout matching to select a favorite language when the layout changes in the focused application. During offline Persian or English dictation, switching between these languages takes effect at a phrase boundary. Changes involving online recognition apply to the next recording.
- Choose English, Persian or the Windows language for the interface. New installations use the Windows language when supported and otherwise English. Existing settings keep the Persian interface. The speech language is selected separately.

## Recognition modes

| Mode | When text is inserted |
| --- | --- |
| Live (default) | Persian and English are processed locally while you speak. Other languages use online phrase recognition. |
| Live with the compact Persian model | Uses the bundled compact model for Persian even when the larger model is installed. |
| Online after each phrase | Sends phrases to Google and inserts each result when it arrives. |
| Complete after recording | Records up to 45 seconds and sends the recording to Google as one request when recording stops. |

### Persian model

The app includes the compact Persian model. For the larger vocabulary, extract [Vosk Persian 0.42](https://alphacephei.com/vosk/models/vosk-model-fa-0.42.zip) into `%LOCALAPPDATA%\VoiceToTextWindows\models` with its original directory name. The default live mode detects the installed model at the next dictation. Choose compact live mode for a faster cold start or lower memory usage.

Recognition accuracy depends on the speaker, microphone, and vocabulary. The larger model takes longer to load on first use. Words on the widget are provisional until the recognizer commits them to the destination.

## Text delivery

- **Direct insertion** writes into standard Windows edit controls at the caret and uses Unicode typing in browsers during live dictation. Online modes paste whole phrases and restore the previous plain-text clipboard. If the clipboard contains another format, the app uses Unicode input. You can also select Unicode input explicitly. If the foreground window or focused Windows control changes during recognition, retrieve the result with **Copy last dictation** in the tray menu.
- **Clipboard only** writes the cumulative transcript to the clipboard. Paste it manually after recording when using applications that do not accept direct input.

Persian and English support spoken punctuation such as “comma”, “question mark”, and “new line”. Words with an ordinary meaning, such as “period” in “trial period”, are kept as text; say “full stop” to always insert a period. Persian text can also use half-spaces and Persian digits.

## Troubleshooting

- **The app seems not to open** — It runs in the notification area without a window. Look for its icon next to the clock or behind the `^` arrow.
- **No audio** — Check Windows microphone access for desktop apps and select the intended microphone in settings.
- **Delayed transcription** — Online phrase requests start after a pause. After the preferred phrase duration, the app accepts a shorter pause. Long uninterrupted speech has a separate time limit. Network and service time add to the wait.
- **Recognition unavailable** — Check whether the network can reach Google. If a proxy is required, enter its full address, such as `http://127.0.0.1:10809`, in settings. Update checks use the same proxy.
- **Text does not appear in a particular application** — Try regular Notepad, then use clipboard mode for the affected application. Windows can block input into applications running with higher privileges.
- **The shortcut does not trigger** — Choose a key combination Windows can register. Other applications and Windows itself can reserve shortcuts.

## Privacy and connectivity

Live Persian and English dictation runs on your PC. Online modes send captured phrases over HTTPS to Google for recognition. The app keeps the latest transcript in memory for the tray copy action and writes neither recorded audio nor transcript to app files. The clipboard mode follows Windows clipboard history settings.

## Run and build from source

Use x64 Python 3.12 or 3.13 in Windows PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt "pytest>=8,<10"
.\.venv\Scripts\python.exe tools\prepare_models.py
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m pytest tests
.\.venv\Scripts\python.exe build_installer.py
```

The portable bundle is built under `dist/VoiceToText/`. The optional installer build requires Inno Setup 6.3 or later and places the setup file in `dist/`.

[MIT license](LICENSE) · [Third-party notices](THIRD_PARTY.md)
