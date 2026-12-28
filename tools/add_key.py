"""Lets the Kaggle GPU read the official Patram 1.5 weights.

You paste a read-only Hugging Face key here. It is checked, saved in a PRIVATE dataset on your own Kaggle account,
and removed from this computer. It is never printed. Delete the dataset and the key after the hackathon.
"""
import getpass, json, pathlib, shutil, subprocess, tempfile, urllib.error, urllib.request

def get(url, key):
    return urllib.request.urlopen(urllib.request.Request(url, headers={'Authorization': 'Bearer ' + key}), timeout=30)

print('\nPaste your Hugging Face key and press Enter. Nothing will show while you paste.\n')
while True:
    key = getpass.getpass('Key: ').strip()
    try:
        get('https://huggingface.co/bharatgenai/Patram1.5-7B/resolve/main/config.json', key).read(); break
    except urllib.error.HTTPError as e:
        print(f'That key cannot open Patram yet (error {e.code}). Check it and paste again.')
    except Exception as e:
        print('Could not reach Hugging Face:', type(e).__name__, '. Try again.')
folder = pathlib.Path(tempfile.mkdtemp())
try:
    (folder / 'key.txt').write_text(key)
    (folder / 'dataset-metadata.json').write_text(json.dumps({'title': 'pakka private key', 'id': 'saatwikyadav/pakka-private-key', 'licenses': [{'name': 'other'}]}))
    r = subprocess.run(['kaggle', 'datasets', 'create', '-p', str(folder)], capture_output=True, text=True)
    print('\nDone. The key is in your private Kaggle dataset, and I can start the model.' if 'private' in r.stdout.lower() and 'error' not in r.stdout.lower() else '\nKaggle said: ' + (r.stdout + r.stderr)[-500:].replace(key, '(key)'))
finally:
    shutil.rmtree(folder, ignore_errors=True)
input('\nPress Enter to close.')
