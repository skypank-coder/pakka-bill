"""python kaggle/push.py NAME MODE LIMIT   starts one private GPU run"""
import json, pathlib, re, subprocess, sys
name, mode, limit = sys.argv[1:4]; d = pathlib.Path('kaggle/upload') / name; d.mkdir(parents=True, exist_ok=True)
(d / 'run.py').write_text(re.sub(r"MODE, LIMIT = .*", f"MODE, LIMIT = '{mode}', {int(limit)}", pathlib.Path('kaggle/run/run.py').read_text(encoding='utf-8')), encoding='utf-8')
(d / 'kernel-metadata.json').write_text(json.dumps(dict(id=f'saatwikyadav/{name}', title=name.replace('-', ' '), code_file='run.py', language='python', kernel_type='script', is_private=True, enable_gpu=True, enable_internet=True, dataset_sources=['saatwikyadav/pakka-docs', 'saatwikyadav/pakka-private-key'], competition_sources=[], kernel_sources=[])))
print(subprocess.run(['kaggle', 'kernels', 'push', '-p', str(d), '--accelerator', 'NvidiaTeslaT4'], capture_output=True, text=True).stdout)
