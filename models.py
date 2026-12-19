"""Small CPU models. No cloud API or user prompts in logs."""
from pathlib import Path
import os, hashlib
os.environ.setdefault("HF_HUB_DISABLE_XET","1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY","1")
from functools import lru_cache

E5 = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"
QWEN = {"1.7B":"d7f544eead698dbd1f15126ef60b45a1e1933222",
        "0.6B":"50968a4468ef4233ed78cd7c3de230dd1d61a56b"}

CHECKSUMS = {
    "1.7B": "b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897",
    "0.6B": "ac2d97712095a558e31573f62f466a3f9d93990898b0ec79d7c974c1780d524a"
}

def prepare():
    encoder()
    for size, expected in CHECKSUMS.items():
        with open(weights(size), "rb") as file:
            if hashlib.file_digest(file,"sha256").hexdigest()!=expected:
                raise ValueError("Invalid model checksum")
    return True

@lru_cache(maxsize=2)
def weights(size):
    if os.getenv("RETAIL_WEIGHTS"):
        return str(Path(os.environ["RETAIL_WEIGHTS"])/f"Qwen3-{size}-Q4_K_M.gguf")
    from huggingface_hub import hf_hub_download
    return hf_hub_download(f"unsloth/Qwen3-{size}-GGUF",f"Qwen3-{size}-Q4_K_M.gguf",revision=QWEN[size])

@lru_cache(maxsize=1)
def encoder():
    from huggingface_hub import hf_hub_download
    import onnxruntime as rt
    from tokenizers import Tokenizer
    def get(f):
        return hf_hub_download("Xenova/multilingual-e5-small",f,revision=E5)
    tok=Tokenizer.from_file(get("tokenizer.json"))
    tok.enable_truncation(max_length=512)
    tok.enable_padding(pad_id=1,pad_token="<pad>")
    opts=rt.SessionOptions()
    opts.intra_op_num_threads=2
    opts.enable_cpu_mem_arena=False
    return tok,rt.InferenceSession(get("onnx/model_quantized.onnx"),opts,providers=["CPUExecutionProvider"])

def encode(texts):
    import numpy as np
    tok,session=encoder()
    batch=tok.encode_batch(texts)
    mask=np.array([b.attention_mask for b in batch],dtype=np.int64)
    data=dict(input_ids=np.array([b.ids for b in batch],dtype=np.int64),attention_mask=mask,token_type_ids=np.zeros_like(mask))
    hidden=session.run(None,{k.name:data[k.name] for k in session.get_inputs()})[0]
    means=(hidden*mask[...,None].astype('f')).sum(1)/mask.sum(1,keepdims=True)
    return (means/np.linalg.norm(means,axis=1,keepdims=True).clip(min=1e-8)).astype('f')

def index():
    import numpy as np
    import gzip,json,hashlib
    raw=gzip.open("catalog.json.gz").read()
    passages=["passage: "+d["title"]+"\n"+text for d in json.loads(raw) for _,text in d["chunks"]]
    result=np.empty((len(passages),384),dtype=np.float16)
    order=sorted(range(len(passages)),key=lambda i:len(passages[i]))
    for pos in range(0,len(order),16):
        ids=order[pos:pos+16]
        result[ids]=encode([passages[i] for i in ids])
        if pos%800==0: print(pos,len(order),flush=True)
    np.savez("vectors.npz",vectors=result,digest=hashlib.sha256(raw).hexdigest(),revision=E5)

if __name__=="__main__":
    import sys,json
    if sys.argv[1]=="index": index()
    elif sys.argv[1]=="prepare":
        prepare()
    else:
        from llama_cpp import Llama
        size=sys.argv[1]
        llm=Llama(model_path=sys.argv[2] if len(sys.argv)>2 else weights(size),n_ctx=2048,n_batch=256,n_threads=2,n_threads_batch=2,n_gpu_layers=-1 if sys.platform=="darwin" and os.getenv("RETAIL_METAL") else 0,verbose=False)
        task=json.load(sys.stdin)
        prompt="<|im_start|>system\n"+task["instruction"]+"<|im_end|>\n<|im_start|>user\n"+task["data"]+"<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
        print(llm(prompt,max_tokens=96 if size=="1.7B" else 6,temperature=0,stop=["<|im_end|>"])["choices"][0]["text"].strip())
