# Contributing

Issues and pull requests are welcome, in English or Polish. For anything bigger than a small fix, open an issue first, so that we agree on the direction before you spend time on it.

Report security problems privately: see [SECURITY.md](SECURITY.md).

| You want to | What helps |
|---|---|
| report a bug | [An issue](https://github.com/duch500/napisync/issues/new/choose) with the version and what the page says. Remove private data first |
| say how another subtitle language works | [The language form](https://github.com/duch500/napisync/issues/new?template=language.yml). No code needed |
| correct a text or a translation | [Texts and languages](#texts-and-languages) |
| correct the manual | [The documentation](#the-documentation) |
| change the code | [Running the tests](#running-the-tests) and [Rules](#rules) |

## Running the tests

You need Linux with Python 3.12, `ffmpeg` and `espeak-ng`. On Debian or Ubuntu:

```bash
sudo apt-get install ffmpeg espeak-ng python3-venv
python3 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements.txt
PYTHON=.venv/bin/python tools/run_tests.sh
```

`PYTHON=` tells the script which Python to use. All test modules run at the same time. To run one:

```bash
.venv/bin/python -m tests.test_encoding
```

`requirements.txt` holds exact versions and is made from `requirements.in`; the command is at the top of that file.

Whisper is simulated in the tests, so no model is downloaded.

The archive of a release holds only what is needed to run Napisync. The tests, `tools` and `requirements.in` are in the repository.

## Rules

- A bug first gets a test that fails because of it, then the fix.
- Don't weaken a test or a limit to make it pass.
- Every change to the library goes through `app/writer.py`: it respects dry run, keeps a copy and can be undone.
- Changes to the database are new steps at the end of `MIGRATIONS` in `app/db.py`. Never change a released one.
- The measuring code in `app/sync.py` is changed only together with a test that shows why.
- Don't add films, audio, real subtitles, keys or private paths to the repository. Tests use made-up material; `tests/data` holds only times measured in two films, without any text.
- Use LF line endings and UTF-8.

## The documentation

- `docs/MANUAL.md` and `docs/INSTRUKCJA.md` are made from `app/help.py`, like the page “Help” in the program. Don't edit them by hand. Change the text there, in both languages, and run:

  ```bash
  .venv/bin/python tools/build_manual.py
  ```

- A new button or setting needs an entry in `app/help.py`. `tests/test_help.py` finds the missing ones.
- The README and the installation guide exist in English and Polish. If you change one, change the other, or say in the pull request that you can't.
- Pictures show a made-up library. Don't add real titles, posters, addresses or names.

## Texts and languages

Texts in the code are in English. Their Polish versions are in `app/pl.py`: `TEXTS` for the pages and `MESSAGES` for sentences kept in the database. Each new text needs its Polish version. `tests/test_i18n.py` finds the missing ones. If you don't know Polish, say so in the pull request.

**Another language for the pages** isn't only a matter of a new dictionary yet. The code knows exactly two languages. A third one needs:

1. an entry in `UI` in `app/i18n.py` and a file like `app/pl.py`
2. changes in `app/i18n.py`, where the lookup of texts, plurals, numbers, dates and stored sentences asks directly whether the language is Polish
3. names of the subtitle languages, now in `app/languages.py`
4. tests like those in `tests/test_i18n.py`

Please open an issue before you start.

**A subtitle language** that works badly is worth reporting with the [language form](https://github.com/duch500/napisync/issues/new?template=language.yml), also if you don't write code.

## Licence

Napisync is under [GPL-3.0](LICENSE). By sending a change you agree to publish it under the same licence. Keep the notices about the authors.
