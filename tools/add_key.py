"""Lets the Kaggle GPU read the official Patram 1.5 weights.

Copy your read-only Hugging Face key, run this, and press Enter. The key is taken from the clipboard, checked, saved
in a PRIVATE dataset on your own Kaggle account, and removed from this computer. It is never printed.
Delete the dataset and the key after the hackathon.
"""
import json, pathlib, re, shutil, subprocess, tempfile, urllib.error, urllib.request

MODEL = 'https://huggingface.co/bharatgenai/Patram1.5-7B/resolve/main/config.json'


def find_key(text):
    """The Hugging Face key inside some copied text, or None."""
    m = re.search(r'hf_[A-Za-z0-9]{20,}', text or '')
    return m.group(0) if m else None


def status(url, key):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'Authorization': 'Bearer ' + key}), timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def problem(key):
    """Why this key cannot be used, in plain words, or None when it works."""
    if not key:
        return 'No key found in what you copied. A key starts with hf_ . Copy it again.'
    if status('https://huggingface.co/api/whoami-v2', key) == 401:
        return 'Hugging Face does not know this key. It may be cut short or deleted. Copy it again or make a new one.'
    code = status(MODEL, key)
    if code != 200:
        return f'The key is real but cannot open Patram (error {code}). Make a new key and choose the type "Read".'


def clipboard():
    return subprocess.run(['powershell', '-NoProfile', '-Command', 'Get-Clipboard -Raw'], capture_output=True, text=True).stdout


def save(key):
    folder = pathlib.Path(tempfile.mkdtemp())
    try:
        (folder / 'key.txt').write_text(key)
        (folder / 'dataset-metadata.json').write_text(json.dumps({
            'title': 'pakka private key', 'id': 'saatwikyadav/pakka-private-key', 'licenses': [{'name': 'other'}]}))
        r = subprocess.run(['kaggle', 'datasets', 'create', '-p', '.'], cwd=folder, capture_output=True, text=True)
        out = (r.stdout + r.stderr).replace(key, '(key)')
        return 'being created' in out.lower(), out[-500:]
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def main():
    print('\n  1. Copy your Hugging Face key (select it, then Ctrl+C).')
    print('  2. Click here and press Enter. Do not paste anything.\n')
    while True:
        input('Press Enter when the key is copied: ')
        try:
            key = find_key(clipboard())
            why = problem(key)
        except Exception as e:
            why = f'Could not reach Hugging Face ({type(e).__name__}). Try again.'
        if not why:
            break
        print('\n  ' + why + '\n')
    print('\n  The key works. Saving it to your private Kaggle dataset...')
    ok, out = save(key)
    print('\n  DONE. You can close this tab.' if ok else '\n  Kaggle said: ' + out)


if __name__ == '__main__':
    main()
