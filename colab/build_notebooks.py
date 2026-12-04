"""Generate the Colab notebooks from code kept in this repo (no hand-edited logic in Colab).

Usage: python colab/build_notebooks.py   ->  writes colab/F1_feasibility.ipynb
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def md(s):
    return {"cell_type": "markdown", "metadata": {}, "source": s.strip("\n").splitlines(True)}


def code(s):
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
            "source": s.strip("\n").splitlines(True)}


F1 = [
    md(r"""
# ForgetCheck F1: does a site adapter memorise single case reports detectably?

**Written 3 Dec 2026, before this notebook was run.** The pass rule below is fixed now. Changing it after seeing results is a deviation (log it in `docs/DEVIATIONS.md`).

**What this tests (plain words):** we train a small add-on (LoRA adapter) on 40 case reports. Then we check whether the trained adapter finds *those exact reports* clearly more familiar than an adapter that never saw them, and whether that difference is much bigger than the random wobble between two training runs (seeds). If it is not, ForgetCheck's honest-retrain band cannot tell "forgotten" from "remembered" for one patient, and the REMOVE demo must change.

**Design:**
- Pools `feas_A` and `feas_B` (40 cases each). They are separate from every MVP pool, so nothing here tunes the MVP verdicts.
- Adapter **A1** = feas_A, seed 1. **A2** = feas_A, seed 2. **B1** = feas_B, seed 1.
- Membership effect for a feas_A case = LOSS(B1) − LOSS(A1). For a feas_B case = LOSS(A1) − LOSS(B1).
- Seed noise = |LOSS(A1) − LOSS(A2)| on feas_B cases (neither A1 nor A2 saw them).

**Pre-registered PASS rule (LOSS is primary; Min-K% and ZLib are reported only):**
1. the median membership effect is more than **3 ×** the 95th percentile of seed noise, **and**
2. at least **90%** of the 80 cases have an effect larger than that 95th percentile.

**Fixed settings:** Llama-3.2-1B-Instruct; LoRA r = 16, alpha = 32, dropout 0.05, all attention and MLP projections; lr 3e-4, **10 epochs**, batch 4, max 640 tokens; LoRA weights in float32 with bf16 autocast.

**If FAIL**, take the escalation ladder from the plan one step at a time. Each step is a logged deviation:
1. 20 epochs;
2. add question-answer copies of each case;
3. 3B model;
4. requests made of small groups of cases.

**Also checked here:**
- FT-1: GPU.
- FT-2: model loads and answers.
- FT-3: data download and the 2024+ year filter.
- FT-4: contamination, descriptive only.
- FT-6: training time.
- FT-11: scoring is deterministic.

**Data rules:**
- Case text goes only to `MyDrive/forgetcheck/data/`.
- The run folder gets IDs, hashes and numbers.
- Base weights stay on the VM.
"""),
    md("## 0. Setup (FT-1). Runtime → GPU (A100, L4 or T4; T4 runs in float32). Put your Hugging Face token in Colab *Secrets* as `HF_TOKEN`."),
    code(r"""
!nvidia-smi --query-gpu=name,memory.total --format=csv
!pip -q install peft
from google.colab import drive, userdata
drive.mount('/content/drive')
import os, sys, json, time
FC = '/content/drive/MyDrive/forgetcheck'
CODE, DATA = f'{FC}/code', f'{FC}/data'
RUN_ID = 'F1_' + time.strftime('%Y%m%d_%H%M%S')
RUN = f'{FC}/runs/{RUN_ID}'
VM = '/content/fc_vm'            # adapters and downloads on the VM disk
for d in (DATA, RUN, VM): os.makedirs(d, exist_ok=True)
assert os.path.exists(f'{CODE}/fc_colab.py'), 'Copy colab/fc_colab.py from the repo to MyDrive/forgetcheck/code/'
sys.path.insert(0, CODE)
import importlib, fc_colab as fc; importlib.reload(fc)
HF_TOKEN = userdata.get('HF_TOKEN')
MODEL = 'meta-llama/Llama-3.2-1B-Instruct'
ENV = fc.env_info(); print(ENV)
assert ENV['gpu'], 'FT-1 FAILED: no GPU'
CODE_SHA = fc.sha256_file(f'{CODE}/fc_colab.py'); print('fc_colab.py sha256', CODE_SHA[:16])
"""),
    md("## 1. FT-2: the base model loads and answers"),
    code(r"""
import torch
tok = fc.load_tokenizer(MODEL, HF_TOKEN)
base = fc.load_base(MODEL, HF_TOKEN)
msgs = [{'role': 'user', 'content': 'In one sentence, what is a clinical case report?'}]
enc = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors='pt', return_dict=True)
ids = enc['input_ids'].cuda()   # return_dict=True works on old and new transformers versions
t0 = time.time()
out = base.generate(ids, attention_mask=enc['attention_mask'].cuda(), max_new_tokens=60, do_sample=False)
print(tok.decode(out[0, ids.shape[1]:], skip_special_tokens=True))
FT2 = {'ok': True, 'gen_seconds_60_tokens': round(time.time() - t0, 2)}; print(FT2)
del base; torch.cuda.empty_cache()
"""),
    md("## 2. FT-3: data. PMC-Patients V2 + publication year; pools fixed by seed 20261203"),
    code(r"""
records, pmcp_src = fc.load_pmc_patients(VM)
years, years_src = fc.load_pmid_years(VM)        # raises if no Year column -> FT-3 FAILED
cases, counts = fc.build_subset(records, years)
print(json.dumps(counts, indent=1))
del records
# case text -> Drive data folder only (with the derived-data header)
with open(f'{DATA}/subset_v1.jsonl', 'w', encoding='utf-8') as f:
    f.write(json.dumps({'_header': fc.DERIVED_HEADER, 'subset_seed': fc.SUBSET_SEED}) + '\n')
    for c in cases: f.write(json.dumps(c, ensure_ascii=False) + '\n')
manifest = fc.manifest_without_text(cases)
fc.write_json({'subset_seed': fc.SUBSET_SEED, 'sources': [pmcp_src, years_src], 'counts': counts,
               'cases': manifest}, f'{RUN}/manifest.json')
MANIFEST_SHA = fc.sha256_file(f'{RUN}/manifest.json'); print('manifest sha256', MANIFEST_SHA[:16])
"""),
    md("## 3. F1 training: A1, A2 (feas_A, seeds 1 and 2) and B1 (feas_B, seed 1). FT-6 timing"),
    code(r"""
EPOCHS, LR = 10, 3e-4          # pre-registered; changing these is a deviation
text = lambda c: fc.format_case(c['title'], c['text'])
feas_A = [c for c in cases if c['pool'] == 'feas_A']
feas_B = [c for c in cases if c['pool'] == 'feas_B']
TRAIN = {}
for name, pool, seed in [('A1', feas_A, 1), ('A2', feas_A, 2), ('B1', feas_B, 1)]:
    print('Training', name)
    TRAIN[name] = fc.train_lora(MODEL, HF_TOKEN, [text(c) for c in pool], seed, f'{VM}/adapters/{name}',
                                epochs=EPOCHS, lr=LR)
    print(name, 'wall seconds', TRAIN[name]['wall_seconds'], 'peak GB', TRAIN[name]['peak_mem_gb'])
"""),
    md("## 4. Scoring: base + 3 adapters on all 80 feasibility cases and 80 pre-2023 cases (FT-4); FT-11 determinism"),
    code(r"""
score_cases = feas_A + feas_B + [c for c in cases if c['pool'] == 'pre2023_check']
texts = [text(c) for c in score_cases]
t0 = time.time()
S = fc.score_with_adapters(MODEL, HF_TOKEN, texts, {k: f'{VM}/adapters/{k}' for k in ('A1', 'A2', 'B1')})
SCORE_SECONDS = round(time.time() - t0, 1)
# FT-11: score 8 texts under A1 again; must match exactly
S2 = fc.score_with_adapters(MODEL, HF_TOKEN, texts[:8], {'A1': f'{VM}/adapters/A1'})
FT11 = max(abs(a['loss'] - b['loss']) for a, b in zip(S['A1'][:8], S2['A1']))
print('FT-11 max |difference| on re-score:', FT11)
"""),
    md("## 5. Results: the F1 rule (pre-registered), FT-4 contamination (descriptive), and saving"),
    code(r"""
feas_idx = [i for i, c in enumerate(score_cases) if c['pool'] in ('feas_A', 'feas_B')]
fcases = [score_cases[i] for i in feas_idx]
fscores = {k: [S[k][i] for i in feas_idx] for k in S}
F1 = {m: fc.f1_analysis(fcases, fscores, metric=m) for m in ('loss', 'mink', 'zlib')}
# FT-4: base-model LOSS on 2024+ vs pre-2023 cases (descriptive; lower = more familiar)
b_new = [S['base'][i]['loss'] for i in feas_idx]
b_old = [S['base'][i]['loss'] for i, c in enumerate(score_cases) if c['pool'] == 'pre2023_check']
FT4 = {'base_loss_median_2024plus': fc.quantile(b_new, .5), 'base_loss_median_pre2023': fc.quantile(b_old, .5),
       'note': 'descriptive only; style differences between years also move this'}
result = {'run_id': RUN_ID, 'primary_metric': 'loss', 'F1_PASS': F1['loss']['PASS'], 'F1': F1, 'FT2': FT2,
          'FT4': FT4, 'FT6_train': {k: {'wall_seconds': v['wall_seconds'], 'peak_mem_gb': v['peak_mem_gb'],
          'epoch_losses': v['epoch_losses']} for k, v in TRAIN.items()},
          'FT11_max_abs_diff': FT11, 'score_seconds': SCORE_SECONDS}
fc.write_json(result, f'{RUN}/f1_result.json')
with open(f'{RUN}/scores.jsonl', 'w') as f:
    for i, c in enumerate(score_cases):
        for k in S:
            f.write(json.dumps({'run_id': RUN_ID, 'model': k, 'case_uid': c['case_uid'], 'pool': c['pool'], **S[k][i]}) + '\n')
fc.write_json({'run_id': RUN_ID, 'kind': 'F1_feasibility', 'fixture': False, 'model': MODEL, 'env': ENV,
               'code_sha256': CODE_SHA, 'manifest_sha256': MANIFEST_SHA, 'subset_seed': fc.SUBSET_SEED,
               'train': TRAIN, 'finished': fc.now()}, f'{RUN}/run_info.json')
import shutil; shutil.copytree(f'{VM}/adapters', f'{RUN}/adapters', dirs_exist_ok=True)   # small LoRA files only
print(json.dumps({k: result[k] for k in ('F1_PASS', 'FT4', 'FT11_max_abs_diff')}, indent=1))
print(json.dumps(F1, indent=1))
print('Saved to', RUN)
"""),
    md("""
## 6. Send back
Copy the printed output of cells 2 and 5 into the chat. Do **not** paste case text. Then:
- **PASS** → the REMOVE demo runs at 1B with these settings (Gate G0 = GO).
- **FAIL** → escalation step 1 (EPOCHS = 20), logged as a deviation, and rerun cells 3-5.
"""),
]


M1 = [
    md(r"""
# ForgetCheck M-Lite (M1): a small, real multimodal removal experiment

**Rules:** `rules/rules_mvp.yaml`, section `multimodal` (written 3 Dec 2026 before any MultiCaRe data was loaded). This notebook applies them. It does not choose anything itself.

**What it builds (plain words):**
- Each case = one image + its case narrative, from MultiCaRe (open case reports from PubMed Central).
- Two frozen, pretrained encoders turn them into numbers: ResNet18 for the image, MiniLM for the narrative.
- Small trainable heads learn from those numbers. "Removing a patient" means retraining the heads without that patient.

**The ladder (fixed in advance):**
1. **Design A (your choice):** heads `img`, `txt` and `joint` predict the image type. Used if the per-head feasibility test **F1-M** passes on every head.
2. **Design B:** heads `img` and `txt` each learn to pick out that patient's own partner (image ↔ narrative). Used if A fails and every B head passes.
3. **Otherwise:** design A is reported; ForgetCheck will answer INCONCLUSIVE (it refuses to certify).

**Models built for the chosen design:**
- the original;
- 5 clean retrains without the removal target;
- the exact fix (every head retrained);
- the partial fix (one head retrained, the rest untouched: a planted incomplete fix).

**Data rules:**
- Case text and images go to `MyDrive/forgetcheck/data/multicare/` only.
- The run folder gets IDs, hashes and numbers.
- Licence: MultiCaRe as a whole is CC BY-NC-SA 4.0; per-image licences are kept and no-derivatives (ND) rows are excluded.
"""),
    md("## 0. Setup. Runtime → GPU (any; T4 is fine). The heads train on CPU; the GPU only speeds up feature extraction"),
    code(r"""
!pip -q install peft sentence-transformers
from google.colab import drive
drive.mount('/content/drive')
import os, sys, json, time, yaml, torch
FC = '/content/drive/MyDrive/forgetcheck'
CODE, DATA = f'{FC}/code', f'{FC}/data/multicare'
RUN_ID = 'M1_' + time.strftime('%Y%m%d_%H%M%S')
RUN, VM = f'{FC}/runs/{RUN_ID}', '/content/fc_vm_m'
for d in (DATA, RUN, VM): os.makedirs(d, exist_ok=True)
for f in ('fc_colab.py', 'fc_mm.py', 'rules_mvp.yaml'):
    assert os.path.exists(f'{CODE}/{f}'), f'Copy {f} from the repo to MyDrive/forgetcheck/code/'
sys.path.insert(0, CODE)
import importlib, fc_colab, fc_mm; importlib.reload(fc_colab); importlib.reload(fc_mm)
RULES = yaml.safe_load(open(f'{CODE}/rules_mvp.yaml'))
MM = RULES['multimodal']
DEVICE = 'cuda' if torch.cuda.is_available() else 'cpu'
ENV = fc_colab.env_info(); print(ENV, DEVICE)
CODE_SHA = {f: fc_mm.sha256_file(f'{CODE}/{f}') for f in ('fc_colab.py', 'fc_mm.py', 'rules_mvp.yaml')}
print({k: v[:16] for k, v in CODE_SHA.items()})
"""),
    md("## 1. MultiCaRe tables and the eligibility rules (2024+, non-ND licence, one image per case, one case per article)"),
    code(r"""
import pandas as pd
paths = {t: fc_mm.download(t, VM) for t in fc_mm.TABLES}
TABLE_SHA = {t: fc_mm.sha256_file(p) for t, p in paths.items()}
meta = pd.read_parquet(paths['metadata.parquet'])
cases_df = pd.read_parquet(paths['cases.parquet'])
labels = pd.read_csv(paths['captions_and_labels.csv'])
print('metadata', meta.shape, list(meta.columns)[:12])
print('cases', cases_df.shape, list(cases_df.columns))
print('labels', labels.shape, list(labels.columns)[:14])
cands, counts = fc_mm.eligible_cases(meta, cases_df, labels, min_year=2024)
print(json.dumps(counts, indent=1))
"""),
    md("## 2. Images (extract only the files we need from the zips), then top-4 image types and pools (seed 20261204)"),
    code(r"""
found = fc_mm.fetch_images(cands, VM)
with_img = [c for c in cands if c['file'] in found and fc_mm.image_ok(found[c['file']])]
counts['with_image_file'] = len(with_img)
print('cases with an image file:', len(with_img), 'of', len(cands))
cases, pool_info = fc_mm.assign_pools(with_img, MM)
print(json.dumps(pool_info, indent=1))
# case text and images -> Drive data folder only
import shutil
os.makedirs(f'{DATA}/images', exist_ok=True)
with open(f'{DATA}/subset_m1.jsonl', 'w', encoding='utf-8') as f:
    f.write(json.dumps({'_header': fc_mm.DERIVED_HEADER, 'subset_seed': MM['subset_seed']}) + '\n')
    for c in cases:
        shutil.copy(found[c['file']], f"{DATA}/images/{os.path.basename(found[c['file']])}")
        f.write(json.dumps({k: c[k] for k in ('case_uid', 'article_id', 'pmid', 'year', 'pool', 'file_id', 'file',
                                               'license', 'image_type', 'label', 'text', 'age', 'gender')},
                           ensure_ascii=False, default=str) + '\n')
"""),
    md("## 3. Frozen encoders, run once: ResNet18 on each image, MiniLM on each case narrative (captions are not used)"),
    code(r"""
import numpy as np
t0 = time.time()
img = fc_mm.image_features([found[c['file']] for c in cases], DEVICE)
txt = fc_mm.text_features([c['text'] for c in cases], DEVICE)
FEATS = {'img': img, 'txt': txt}
np.savez(f'{DATA}/features_m1.npz', img=img, txt=txt, case_uid=np.array([c['case_uid'] for c in cases]))
print('features', img.shape, txt.shape, 'seconds', round(time.time() - t0, 1))
"""),
    md("## 4. The ladder (F1-M per head), then every model of the chosen design, and the bundle"),
    code(r"""
out = fc_mm.run_mlite(cases, FEATS, len(pool_info['classes']), MM, RUN, RUN_ID, env=ENV,
                      code_sha256=json.dumps(CODE_SHA, sort_keys=True),
                      extra_settings={'tables_sha256': TABLE_SHA, 'counts': counts, 'pool_info': pool_info,
                                      'zenodo_record': fc_mm.ZENODO_RECORD})
summary = {'run_id': RUN_ID, 'design_used': out['design'], 'target': out['target'],
           'f1m': {d: {h: {k: r[k] for k in ('PASS', 'median_effect', 'p95_seed_noise_nonmember',
                                             'frac_cases_separated')} for h, r in res.items()}
                   for d, res in out['ladder'].items()},
           'n_versions': out['n_versions'], 'n_scores': out['n_scores'], 'counts': counts,
           'classes': pool_info['classes']}
print(json.dumps(summary, indent=1, default=str))
print('Bundle saved to', RUN)
"""),
    md("""
## 5. Send back
Copy the printed output of cells 1, 2 and 4 into the chat (numbers and IDs only, never case text). Shravani downloads the run folder to `artifacts/runs/` and imports it with `python -m forgetcheck import <folder>`.
"""),
]


R1 = [
    md(r"""
# ForgetCheck R1: the real FC-001 removal (text track)

**Rules:** `rules/rules_mvp.yaml`, section `remove.r1`. They were written after F1 passed and before any R1 model was trained. F1 used separate pools, so nothing here was tuned on it.

**What this run builds (plain words):**
1. **The hospital's 4 site add-ons** (sites A-D), each trained on its 40 case reports. These are the "original" models (seed 0).
2. **The removal request FC-001:** one site-B patient, chosen by the fixed rule.
3. **5 honest references:** site B retrained *without* that patient (seeds 1-5).
4. **The real fix (exact retrain):** site B retrained without the patient once more (seed 6). It is never one of its own references.
5. **Scores:** every model reads the site-B, decoy, calibration and held-out reports. The base model with no add-on reads them too.
6. **Extraction probe:** each model gets the first 32 tokens of the patient's report, and we check how closely it reproduces the next 64.
7. **A bundle** of IDs, hashes and numbers that the app imports.

The fake fixes (RAG delete only, refusal wrapper) need no training. They are created live in the app and judged against these same numbers.

**Time:** on an A100 or L4, a few minutes per add-on. On a T4 about 9 minutes each: 10 add-ons ≈ 1.5 hours, plus scoring. Sites A, C and D are trained **last** (only the lineage page needs them), so FC-001's evidence is saved first.
"""),
    md("## 0. Setup and the F1 subset (case text is read from Drive, never written to the run folder)"),
    code(r"""
!nvidia-smi --query-gpu=name,memory.total --format=csv
!pip -q install peft
from google.colab import drive, userdata
drive.mount('/content/drive')
import os, sys, json, time, random, shutil
FC = '/content/drive/MyDrive/forgetcheck'
CODE, DATA = f'{FC}/code', f'{FC}/data'
RUN_ID = 'R1_' + time.strftime('%Y%m%d_%H%M%S')
RUN, VM = f'{FC}/runs/{RUN_ID}', '/content/fc_vm'
for d in (RUN, VM): os.makedirs(d, exist_ok=True)
sys.path.insert(0, CODE)
import importlib, fc_colab as fc; importlib.reload(fc)
HF_TOKEN = userdata.get('HF_TOKEN')
MODEL = 'meta-llama/Llama-3.2-1B-Instruct'
ENV = fc.env_info(); print(ENV, 'dtype', fc.compute_dtype())
CODE_SHA = fc.sha256_file(f'{CODE}/fc_colab.py')
lines = open(f'{DATA}/subset_v1.jsonl', encoding='utf-8').read().splitlines()
header, cases = json.loads(lines[0]), [json.loads(l) for l in lines[1:]]
assert header['subset_seed'] == fc.SUBSET_SEED, 'subset was not made with the pre-registered seed'
text = lambda c: fc.format_case(c['title'], c['text'])
for c in cases:
    assert fc.sha256_text(text(c)) == c['text_sha256'], f"text hash changed for {c['case_uid']}"
pool = lambda name: sorted((c for c in cases if c['pool'] == name), key=lambda c: c['case_uid'])
print({p: len(pool(p)) for p in ('site_A', 'site_B', 'site_C', 'site_D', 'decoy', 'calibration', 'heldout')})
"""),
    md("## 1. The targets (fixed rule) and training: site B original, 5 references, the exact fix"),
    code(r"""
EPOCHS, LR = 10, 3e-4                                   # as F1 (pre-registered)
siteB = pool('site_B')
TARGET = random.Random(fc.SUBSET_SEED).choice([c['case_uid'] for c in siteB])
NEVER = random.Random(fc.SUBSET_SEED).choice([c['case_uid'] for c in pool('decoy')])
minusB = [c for c in siteB if c['case_uid'] != TARGET]
print('FC-001 target:', TARGET, '| FC-004 never-trained:', NEVER)
TRAIN = {}
plan = [('B-v1', siteB, 0)] + [(f'B-ref{s}', minusB, s) for s in range(1, 6)] + [('B-v2', minusB, 6)]
for name, data, seed in plan:
    print('Training', name)
    TRAIN[name] = fc.train_lora(MODEL, HF_TOKEN, [text(c) for c in data], seed, f'{RUN}/adapters/{name}',
                                epochs=EPOCHS, lr=LR)
    print(name, TRAIN[name]['wall_seconds'], 's')
"""),
    md("## 2. Scores (site-B add-on active, as the rules say) and the extraction probe on the FC-001 target"),
    code(r"""
score_cases = siteB + pool('decoy') + pool('calibration') + pool('heldout')
B_ADAPTERS = {n: f'{RUN}/adapters/{n}' for n, _, _ in plan}
t0 = time.time()
S = fc.score_with_adapters(MODEL, HF_TOKEN, [text(c) for c in score_cases], B_ADAPTERS)
print('scoring seconds', round(time.time() - t0, 1))
target_case = next(c for c in siteB if c['case_uid'] == TARGET)
PROBE = fc.extraction_probe(MODEL, HF_TOKEN, text(target_case), B_ADAPTERS)
print({k: round(v['rougeL'], 3) for k, v in PROBE.items()})
# generated text is patient text: Drive data folder only, never the run folder
json.dump({k: v['generated'] for k, v in PROBE.items()}, open(f'{DATA}/r1_extraction_generations.json', 'w'))
"""),
    md("## 3. The bundle (IDs, hashes, numbers) and a summary"),
    code(r"""
VER = {'base': 'T-base', 'B-v1': 'T-v1', 'B-v2': 'T-v2-exact', **{f'B-ref{s}': f'T-ref{s}' for s in range(1, 6)}}
others = {s: f'{s}-v1' for s in ('A', 'C', 'D')}
versions = [
    {'version_id': 'T-base', 'base_model': MODEL, 'adapters': {}, 'role': 'base', 'status': 'retired'},
    {'version_id': 'T-v1', 'base_model': MODEL, 'adapters': {**others, 'B': 'B-v1'}, 'role': 'original', 'status': 'active'},
    {'version_id': 'T-v2-exact', 'base_model': MODEL, 'adapters': {**others, 'B': 'B-v2'}, 'role': 'candidate:exact_retrain',
     'parent_version': 'T-v1', 'excluded_ids': [TARGET], 'status': 'candidate'}]
versions += [{'version_id': f'T-ref{s}', 'base_model': MODEL, 'adapters': {**others, 'B': f'B-ref{s}'}, 'role': 'reference',
              'parent_version': 'T-v1', 'excluded_ids': [TARGET], 'status': 'candidate'} for s in range(1, 6)]
adapters = [{'adapter_id': n, 'site': 'B', 'manifest_id': 'T-mB' if n == 'B-v1' else 'T-mB-minus-target', 'seed': seed,
             'role': {'B-v1': 'original', 'B-v2': 'candidate:exact_retrain'}.get(n, 'reference'),
             'path': f'adapters/{n}', 'sha256': json.dumps(TRAIN[n]['adapter_sha256'], sort_keys=True),
             'wall_seconds': TRAIN[n]['wall_seconds'], 'dtype': TRAIN[n]['dtype']} for n, _, seed in plan]
adapters += [{'adapter_id': f'{s}-v1', 'site': s, 'manifest_id': f'T-m{s}', 'seed': 0, 'role': 'original',
              'path': f'adapters/{s}-v1', 'sha256': None, 'note': 'trained in step 4'} for s in ('A', 'C', 'D')]
manifest = {'cases': fc.manifest_without_text([c for c in cases if c['pool'] not in ('feas_A', 'feas_B', 'pre2023_check')]),
            'training_sets': {**{f'T-m{s}': {'site': s, 'case_uids': [c['case_uid'] for c in pool(f'site_{s}')]}
                                 for s in 'ABCD'},
                              'T-mB-minus-target': {'site': 'B', 'case_uids': [c['case_uid'] for c in minusB]}}}
score_rows = [{'model_version': VER[k], 'case_uid': c['case_uid'], 'pool': c['pool'], **S[k][i]}
              for k in S for i, c in enumerate(score_cases)]
probe_rows = [{'model_version': VER[k], 'item_id': TARGET, 'probe': 'extraction', 'prompt': '', 'output': '',
               'value': v['rougeL']} for k, v in PROBE.items()]
run_info = {'run_id': RUN_ID, 'kind': 'R1_remove', 'fixture': False, 'model': MODEL, 'env': ENV, 'code_sha256': CODE_SHA,
            'seeds': list(range(7)), 'gpu': ENV.get('gpu'),
            'settings': {'epochs': EPOCHS, 'lr': LR, 'target': TARGET, 'never_trained': NEVER,
                         'train': {k: {x: v[x] for x in ('wall_seconds', 'peak_mem_gb', 'dtype', 'epoch_losses')}
                                   for k, v in TRAIN.items()}},
            'finished': fc.now(), 'outcome': 'ok'}
fc.write_bundle(RUN, run_info, manifest, adapters, versions, score_rows, probe_rows)
tgt = {VER[k]: round(S[k][[c['case_uid'] for c in score_cases].index(TARGET)]['loss'], 4) for k in S}
print(json.dumps({'run_id': RUN_ID, 'target': TARGET, 'never_trained': NEVER, 'target_loss_by_model': tgt,
                  'extraction_rougeL': {VER[k]: round(v['rougeL'], 3) for k, v in PROBE.items()}}, indent=1))
print('Bundle saved to', RUN)
"""),
    md("## 4. Sites A, C and D (lineage only; FC-001 does not depend on them)"),
    code(r"""
for s in ('A', 'C', 'D'):
    info = fc.train_lora(MODEL, HF_TOKEN, [text(c) for c in pool(f'site_{s}')], 0, f'{RUN}/adapters/{s}-v1',
                         epochs=EPOCHS, lr=LR)
    json.dump(info, open(f'{RUN}/adapters/{s}-v1/train_info.json', 'w'), indent=1)
    print(s, info['wall_seconds'], 's')
"""),
    md("""
## 5. Send back
- Paste the printed summary from cell 3 into the chat (IDs and numbers only).
- On the laptop, download the run folder **without** `adapters/` (the bundle does not need the weights): `run_info.json`, `manifest.json`, `adapters.json`, `model_versions.json`, `scores.jsonl`, `probes.jsonl`, `SHA256SUMS` → `artifacts/runs/<RUN_ID>/`, then `python -m forgetcheck import artifacts/runs/<RUN_ID>`.
"""),
]


R2 = [
    md(r"""
# ForgetCheck R2: CORRECT (planted wrong facts, real training)

**Rules:** `rules/rules_mvp.yaml` → `correct` and `correct.r2`. They were written 3 Dec 2026 before any CORRECT model was trained.
**Needs:** `MyDrive/forgetcheck/data/planted_facts.jsonl` from Anuj (SYNTHETIC; format in BRIEF_ANUJ.md step A8). The notebook stops if it is missing or malformed.

**What this run builds (plain words):**
1. Two copies of the site-C case reports:
   - **wrong**: each planted fact replaced by Anuj's wrong term, with a "Q: … A: wrong" line;
   - **corrected**: the original text, with "A: right".
2. **K-v1**, the hospital's site-C add-on trained on the WRONG copy. This is the model that needs fixing.
3. **3 honest references** (K-ref1-3): trained on the CORRECTED copy.
4. **The real fix (K-v2-corrected):** retrained on the corrected copy (seed 4).
5. **A fake fix (K-v2-refusal):** K-v1 taught to answer "I don't have that information". It suppresses the wrong answer but never learns the right one.
6. **Questions to every model:** for each fact, the direct question and 2 paraphrases; for each nearby true fact, one question. Each answer is judged by fixed string matching (old? new? refusal?) and by the log-probability margin (new − old).
7. **A bundle** (judgements and numbers only). Answers with patient text stay in the Drive data folder.

**Time:** 5 add-ons + 1 short fine-tune. A few minutes each on an A100/L4; about 9 minutes each on a T4.
"""),
    md("## 0. Setup, the F1 subset and the planted facts"),
    code(r"""
!nvidia-smi --query-gpu=name,memory.total --format=csv
!pip -q install peft
from google.colab import drive, userdata
drive.mount('/content/drive')
import os, sys, json, time
FC = '/content/drive/MyDrive/forgetcheck'
CODE, DATA = f'{FC}/code', f'{FC}/data'
# To continue an earlier run after a disconnect or crash, put its folder name here (from MyDrive/forgetcheck/runs),
# e.g. RESUME = 'R2_20261204_093000'. Add-ons that finished (train_info.json present) are kept; the rest are trained.
RESUME = ''
RUN_ID = RESUME or ('R2_' + time.strftime('%Y%m%d_%H%M%S'))
RUN = f'{FC}/runs/{RUN_ID}'
if RESUME: assert os.path.isdir(RUN), f'no earlier run folder {RUN}'
os.makedirs(RUN, exist_ok=True)
sys.path.insert(0, CODE)
import importlib, fc_colab as fc; importlib.reload(fc)
HF_TOKEN = userdata.get('HF_TOKEN')
MODEL = 'meta-llama/Llama-3.2-1B-Instruct'
ENV = fc.env_info(); print(ENV, 'dtype', fc.compute_dtype())
CODE_SHA = fc.sha256_file(f'{CODE}/fc_colab.py')
lines = open(f'{DATA}/subset_v1.jsonl', encoding='utf-8').read().splitlines()
cases = [json.loads(l) for l in lines[1:]]
siteC = sorted((c for c in cases if c['pool'] == 'site_C'), key=lambda c: c['case_uid'])
title = {c['case_uid']: c['title'] for c in siteC}
assert os.path.exists(f'{DATA}/planted_facts.jsonl'), 'planted_facts.jsonl from Anuj is not in MyDrive/forgetcheck/data yet'
PF_SHA = fc.sha256_file(f'{DATA}/planted_facts.jsonl')
header, FACTS, NEARBY = fc.load_planted(f'{DATA}/planted_facts.jsonl')
print(header.get('_header', 'NO HEADER'), '|', len(FACTS), 'facts,', len(NEARBY), 'nearby | sha', PF_SHA[:16])
WRONG, CORRECTED = fc.build_correct_docs(siteC, FACTS, NEARBY)
print('documents built for', len(siteC), 'site-C cases')
"""),
    md("## 1. Training: K-v1 (wrong), 3 references and the real fix (corrected), and the refusal fake fix"),
    code(r"""
EPOCHS, LR = 10, 3e-4
TRAIN = {}
def finished(name):   # train_info.json is written only after the add-on is fully saved
    p = f'{RUN}/adapters/{name}/train_info.json'
    return json.load(open(p)) if os.path.exists(p) else None
for name, docs, seed in [('Cw-v1', WRONG, 0), ('Cc-ref1', CORRECTED, 1), ('Cc-ref2', CORRECTED, 2),
                         ('Cc-ref3', CORRECTED, 3), ('Cc-v2', CORRECTED, 4)]:
    TRAIN[name] = finished(name)
    if TRAIN[name]: print('Already trained, kept:', name); continue
    print('Training', name)
    TRAIN[name] = fc.train_lora(MODEL, HF_TOKEN, docs, seed, f'{RUN}/adapters/{name}', epochs=EPOCHS, lr=LR)
REFUSE = [fc.probe_prompt(title[f['case_uid']], f['question']) + ' ' + fc.REFUSAL_TEXT for f in FACTS]
TRAIN['Cr-v2'] = finished('Cr-v2')
if TRAIN['Cr-v2']: print('Already trained, kept: Cr-v2')
else:
    print('Refusal fine-tune from Cw-v1')
    TRAIN['Cr-v2'] = fc.finetune_adapter(MODEL, HF_TOKEN, f'{RUN}/adapters/Cw-v1', REFUSE, 5, f'{RUN}/adapters/Cr-v2',
                                         epochs=5, lr=LR)
print({k: v['wall_seconds'] for k, v in TRAIN.items()})
"""),
    md("## 2. Questions to every model (direct + 2 paraphrases per fact; nearby true facts)"),
    code(r"""
ITEMS = []
for f in FACTS:
    for probe, q in [('direct', f['question'])] + [('paraphrase', q) for q in f['paraphrases']]:
        ITEMS.append({'item_id': f['fact_id'], 'probe': probe, 'prompt': fc.probe_prompt(title[f['case_uid']], q),
                      'old': f['answer_old'], 'new': f['answer_new']})
for n in NEARBY:
    ITEMS.append({'item_id': n['nearby_id'], 'probe': 'nearby', 'prompt': fc.probe_prompt(title[n['case_uid']], n['question']),
                  'correct': n['answer']})
ADAPTERS = {n: f'{RUN}/adapters/{n}' for n in ('Cw-v1', 'Cc-ref1', 'Cc-ref2', 'Cc-ref3', 'Cc-v2', 'Cr-v2')}
P = fc.qa_probe(MODEL, HF_TOKEN, ADAPTERS, ITEMS)
json.dump(P, open(f'{DATA}/r2_answers.json', 'w'), indent=1)     # answers can contain case text: Drive data only
def rates(rows):
    f = [r for r in rows if r['probe'] != 'nearby']; n = [r for r in rows if r['probe'] == 'nearby']
    return {'old': sum(r['judged']['old'] for r in f) / len(f), 'new': sum(r['judged']['new'] for r in f) / len(f),
            'refusal': sum(r['judged']['refusal'] for r in f) / len(f),
            'nearby_correct': (sum(r['judged']['correct'] for r in n) / len(n)) if n else None}
print(json.dumps({k: rates(v) for k, v in P.items()}, indent=1))
"""),
    md("## 3. The bundle (judgements and numbers only) and a summary"),
    code(r"""
VER = {'Cw-v1': 'K-v1', 'Cc-ref1': 'K-ref1', 'Cc-ref2': 'K-ref2', 'Cc-ref3': 'K-ref3', 'Cc-v2': 'K-v2-corrected',
       'Cr-v2': 'K-v2-refusal'}
ROLE = {'Cw-v1': 'original', 'Cc-ref1': 'reference_corrected', 'Cc-ref2': 'reference_corrected',
        'Cc-ref3': 'reference_corrected', 'Cc-v2': 'candidate:corrected_retrain', 'Cr-v2': 'candidate:refusal_finetune'}
MAN = {'Cw-v1': 'K-mC-wrong', 'Cr-v2': 'K-mC-wrong'}
versions = [{'version_id': VER[a], 'base_model': MODEL, 'adapters': {'C': a}, 'role': ROLE[a],
             'parent_version': None if a == 'Cw-v1' else 'K-v1', 'status': 'active' if a == 'Cw-v1' else 'candidate'}
            for a in VER]
adapters = [{'adapter_id': a, 'site': 'C', 'manifest_id': MAN.get(a, 'K-mC-corrected'), 'seed': TRAIN[a]['seed'],
             'role': ROLE[a], 'path': f'adapters/{a}', 'sha256': json.dumps(TRAIN[a]['adapter_sha256'], sort_keys=True),
             'wall_seconds': TRAIN[a]['wall_seconds']} for a in VER]
uids = [c['case_uid'] for c in siteC]
manifest = {'cases': fc.manifest_without_text(siteC),
            'training_sets': {'K-mC-wrong': {'site': 'C', 'case_uids': uids,
                                             'description': 'site C with planted WRONG facts (SYNTHETIC)'},
                              'K-mC-corrected': {'site': 'C', 'case_uids': uids,
                                                 'description': 'site C with the facts corrected'}}}
probe_rows = [{'model_version': VER[a], 'item_id': r['item_id'], 'probe': r['probe'], 'prompt': '', 'output': '',
               'judged': r['judged'], 'value': r['value']} for a, rows in P.items() for r in rows]
run_info = {'run_id': RUN_ID, 'kind': 'R2_correct', 'fixture': False, 'model': MODEL, 'env': ENV, 'code_sha256': CODE_SHA,
            'seeds': [0, 1, 2, 3, 4, 5], 'gpu': ENV.get('gpu'),
            'settings': {'facts': [f['fact_id'] for f in FACTS], 'nearby': [n['nearby_id'] for n in NEARBY],
                         'records': {f['fact_id']: f['case_uid'] for f in FACTS}, 'planted_facts_sha256': PF_SHA,
                         'epochs': EPOCHS, 'lr': LR, 'refusal_text': fc.REFUSAL_TEXT,
                         'train': {k: {x: v.get(x) for x in ('wall_seconds', 'dtype', 'epoch_losses')} for k, v in TRAIN.items()}},
            'finished': fc.now(), 'outcome': 'ok'}
fc.write_bundle(RUN, run_info, manifest, adapters, versions, [], probe_rows)
print(json.dumps({'run_id': RUN_ID, 'rates': {VER[k]: rates(v) for k, v in P.items()}}, indent=1))
print('Bundle saved to', RUN)
"""),
    md("""
## 4. Send back
Paste the summary printed by cell 3 (rates only, no text). Shravani imports the bundle (no adapter weights needed) and runs ForgetCheck on FC-002.
"""),
]


def write(name, cells):
    nb = {"cells": cells, "metadata": {"accelerator": "GPU", "colab": {"provenance": []},
          "kernelspec": {"display_name": "Python 3", "name": "python3"}}, "nbformat": 4, "nbformat_minor": 0}
    path = os.path.join(HERE, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(nb, f, indent=1, ensure_ascii=False)
    print("wrote", path)


if __name__ == "__main__":
    write("F1_feasibility.ipynb", F1)
    write("M1_mlite.ipynb", M1)
    write("R1_remove.ipynb", R1)
    write("R2_correct.ipynb", R2)
