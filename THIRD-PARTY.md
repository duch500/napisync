# Programs and libraries by others

Napisync itself is under [GPL-3.0](LICENSE). The Docker image also contains the following, each under its own licence.

| What | Where from | Licence |
|---|---|---|
| Subarr 0.18.1, on which Napisync is based | [Jetring1992/Subarr](https://github.com/Jetring1992/Subarr) | GPL-3.0 |
| Python and the packages of Debian, ffmpeg and tini among them | [Docker's Python image](https://hub.docker.com/_/python), [Debian](https://www.debian.org) | see `/usr/share/doc/*/copyright` in the image; ffmpeg is under the GPL |
| Python libraries | [PyPI](https://pypi.org), listed in `requirements.txt` | MIT, BSD, Apache 2.0, MPL 2.0, PSF; the texts are in the `*.dist-info` folders in the image |
| FFmpeg libraries inside the package `av` | [PyAV](https://github.com/PyAV-Org/PyAV), [FFmpeg](https://ffmpeg.org) | LGPL or GPL, see the package |
| Whisper models `small` and `base`, converted for faster-whisper | [OpenAI Whisper](https://github.com/openai/whisper), Systran: [`small`](https://huggingface.co/Systran/faster-whisper-small), [`base`](https://huggingface.co/Systran/faster-whisper-base) | MIT, below |
| TinyASR: library (built from commit `82df8aa`) and models `en-es-it-pt`, `pl-cs-sk`, `tinylid`, in `/opt/tinyasr` | [dkaraush/tinyasr](https://github.com/dkaraush/tinyasr), [TelegramMessenger/TinyASR](https://huggingface.co/TelegramMessenger/TinyASR) | Apache 2.0, the text is in `/opt/tinyasr/LICENSE`. The models were trained mainly on [YODAS v3](https://huggingface.co/datasets/espnet/yodas3) (ESPnet, CC BY 3.0) |
| Silero VAD, the copy that TinyASR loads (`/opt/tinyasr/models/silero_vad.onnx`) | [snakers4/silero-vad](https://github.com/snakers4/silero-vad) | MIT |

## Whisper

MIT License

Copyright (c) 2022 OpenAI

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
