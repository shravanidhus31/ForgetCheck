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


def write(name, cells):
    nb = {"cells": cells, "metadata": {"accelerator": "GPU", "colab": {"provenance": []},
          "kernelspec": {"display_name": "Python 3", "name": "python3"}}, "nbformat": 4, "nbformat_minor": 0}
    path = os.path.join(HERE, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(nb, f, indent=1, ensure_ascii=False)
    print("wrote", path)


if __name__ == "__main__":
    write("F1_feasibility.ipynb", F1)
