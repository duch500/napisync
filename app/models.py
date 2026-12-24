"""Whisper's models: exactly these versions, whoever changes something at the source later.

Also a script, so that the image can be built with one:  python app/models.py small /opt/whisper"""
import os
import sys

REVISIONS = {
    "tiny": "d90ca5fe260221311c53c58e660288d3deb8d356",
    "base": "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66",
    "small": "536b0662742c02347bc0e980a01041f333bce120",
    "medium": "08e178d48790749d25932bbc082711ddcfdfbc4f",
    "large-v3": "edaa852ec7e145841d8ffdb056a99866b5f0a478",
    "large-v3-turbo": "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf",
}


def there(name, root, any_version=False):
    """The folder of a model that was already fetched whole, or None."""
    from faster_whisper.utils import download_model
    try:
        path = download_model(name, local_files_only=True, cache_dir=root, revision=None if any_version else REVISIONS.get(name))
    except FileNotFoundError:       # huggingface_hub's own error for this is one of these
        return None
    return path if all(os.path.isfile(os.path.join(path, f)) for f in ("model.bin", "config.json", "tokenizer.json")) else None


def fetch(name, root):
    from faster_whisper.utils import download_model
    os.makedirs(root, exist_ok=True)
    return download_model(name, cache_dir=root, revision=REVISIONS.get(name))


def folder(name, baked, extra):
    """Where the model is: in the image, or fetched once into the app's own folder. Only a model that isn't there is fetched: a
    model that can't be loaded (no memory, say) isn't a reason to ask the internet for it."""
    found = there(name, baked) or there(name, extra)
    if found:
        return found
    try:
        return fetch(name, extra)
    except Exception:       # no internet: one that was fetched by an older Napisync will do
        found = there(name, baked, any_version=True) or there(name, extra, any_version=True)
        if found:
            return found
        raise


if __name__ == "__main__":
    print(fetch(*sys.argv[1:3]))
