"""python gpu/compare.py A.jsonl B.jsonl   do two runs give the same answers?"""
import json, sys
A, B = ({(r['id'], r['name']): r for r in map(json.loads, open(p, encoding='utf-8'))} for p in sys.argv[1:3]); both = sorted(A.keys() & B.keys()); same = [k for k in both if A[k]['text'] == B[k]['text']]
print(len(same), 'of', len(both), 'answers identical'); mean = lambda R: sum(R[k]['sec'] for k in both) / max(len(both), 1); print(f'seconds each: {mean(A):.1f} and {mean(B):.1f}')
for k in both:
    if A[k]['text'] != B[k]['text']: print(*k, '\n  A', A[k]['text'][:300].replace('\n', ' '), '\n  B', B[k]['text'][:300].replace('\n', ' '))
