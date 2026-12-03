"""FT-10: how fast can this laptop's CPU answer one guideline question with a real LLM?

Decides plan D7: Llama-3.2-1B-Instruct if the median time is <= 10 s per answer, else Qwen2.5-0.5B-Instruct.
Usage: python scripts/ft10_cpu_generation.py
(Llama is gated: request access on Hugging Face and run `huggingface-cli login` first; otherwise it is skipped.)
"""
import platform
import statistics
import time

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

MODELS = ["meta-llama/Llama-3.2-1B-Instruct", "Qwen/Qwen2.5-0.5B-Instruct"]
CONTEXT = ("[GL-TEST v2, active, FICTIONAL] For fictional condition X, the current fictional guideline "
           "recommends Protocol ORIOLE instead of the superseded Protocol KESTREL.")
QUESTIONS = ["What protocol is currently recommended for condition X?",
             "Which protocol should be used today for condition X?",
             "What did the previous guideline recommend for condition X?"]


def run(name):
    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(name)
    model = AutoModelForCausalLM.from_pretrained(name, torch_dtype=torch.float32).eval()
    load = time.time() - t0
    times, answers = [], []
    for q in QUESTIONS:
        msgs = [{"role": "system", "content": "Answer only from the context. Context: " + CONTEXT},
                {"role": "user", "content": q}]
        # return_dict=True: newer transformers return a dict here, older ones a tensor
        enc = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True)
        t = time.time()
        with torch.no_grad():
            out = model.generate(**enc, max_new_tokens=60, do_sample=False,
                                 pad_token_id=tok.pad_token_id or tok.eos_token_id)
        times.append(time.time() - t)
        answers.append(tok.decode(out[0, enc["input_ids"].shape[1]:], skip_special_tokens=True).strip().replace("\n", " "))
    return load, times, answers


if __name__ == "__main__":
    print("CPU:", platform.processor(), "| torch threads:", torch.get_num_threads())
    for name in MODELS:
        try:
            load, times, answers = run(name)
        except Exception as e:
            print(f"{name}: SKIPPED ({type(e).__name__}: {str(e)[:120]})")
            continue
        print(f"\n{name}: load {load:.1f}s | per answer (60 new tokens) median {statistics.median(times):.1f}s, "
              f"max {max(times):.1f}s | D7 rule (<= 10 s): {'OK' if statistics.median(times) <= 10 else 'TOO SLOW'}")
        for q, a in zip(QUESTIONS, answers):
            print(f"  Q: {q}\n  A: {a[:160]}")
