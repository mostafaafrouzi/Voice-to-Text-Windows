# Third-party components

Voice-to-Text Windows is distributed under the [MIT license](LICENSE). The
bundled components retain their own licenses.

- **Qt and Qt for Python (PySide6 Essentials and Shiboken)** are used under
  LGPL-3.0. In the portable bundle, the Qt and PySide libraries are separate
  files under `_internal`. Matching sources can be obtained from the
  [Qt source archive](https://download.qt.io/archive/qt/6.10/) and the
  [Qt for Python source repository](https://code.qt.io/cgit/pyside/pyside-setup.git/).
  An application user can replace those libraries with compatible modified
  builds. The [Qt for Python notices](https://doc.qt.io/qtforpython-6/licenses.html)
  list the licenses of its components.
- **Vazirmatn** is bundled under the
  [SIL Open Font License](assets/fonts/OFL.txt).
- **SpeechRecognition**, **PortAudio**, **sounddevice**, **NumPy**, and
  **pywin32** retain their respective upstream notices and licenses.

Vosk and the bundled vosk-model-small-fa-0.42 and vosk-model-small-en-us-0.15 models are distributed under Apache-2.0. See licenses/Apache-2.0.txt and https://alphacephei.com/vosk/models.
