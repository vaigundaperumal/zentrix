import torch,json,random,sys,time
from transformers import AutoModelForCausalLM,AutoTokenizer,BitsAndBytesConfig
from peft import prepare_model_for_kbit_training,LoraConfig,get_peft_model
if not torch.cuda.is_available():
    raise SystemExit("CUDA unavailable. Check NVIDIA driver and PyTorch installation.")
print(torch.cuda.get_device_name())
torch.manual_seed(42)
large = '--8b' in sys.argv
model='Qwen/Qwen3-8B' if large else 'Qwen/Qwen3-1.7B'
print('Training',model)
folder='adapter-8b' if large else 'adapter' 
tok=AutoTokenizer.from_pretrained(model)
net=AutoModelForCausalLM.from_pretrained(model,device_map={'':0},
    quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_compute_dtype=torch.bfloat16))
net=get_peft_model(prepare_model_for_kbit_training(net),LoraConfig(r=8,lora_alpha=16,target_modules=['q_proj','v_proj'],task_type='CAUSAL_LM'))
def data(name):
    for line in open(name+'.jsonl',encoding='utf8'):
        system,user,target=json.loads(line)
        prompt=tok.apply_chat_template([dict(role='system',content=system),dict(role='user',content=user)],enable_thinking=False,add_generation_prompt=True,tokenize=False)
        x=tok.encode(prompt,add_special_tokens=False)
        y=tok.encode(target,add_special_tokens=False)+[tok.eos_token_id]
        yield torch.tensor([x+y],device='cuda'),torch.tensor([[-100]*len(x)+y],device='cuda')
def loss(pair):
    return net(input_ids=pair[0],labels=pair[1],use_cache=False).loss
@torch.no_grad()
def evaluate():
    net.eval()
    print('Held-out token loss',sum(loss(p).item() for p in data('test'))/20)
if not large: evaluate()
net.train()
opt=torch.optim.AdamW([p for p in net.parameters() if p.requires_grad],lr=1e-4)
samples=list(data('train'))
random.Random(42).shuffle(samples)
start=time.monotonic()
for i,p in enumerate(samples,1):
    v=loss(p)
    if not torch.isfinite(v):
        raise RuntimeError('Invalid loss')
    (v/4).backward()
    if i%4==0:
        torch.nn.utils.clip_grad_norm_(net.parameters(),1.)
        opt.step()
        opt.zero_grad()
        print(i,len(samples),v.item(),torch.cuda.max_memory_allocated()/2**30,'GiB')
        if large and i==8:
            torch.cuda.synchronize()
            print('Estimated training minutes including warmup:', round((time.monotonic()-start)*len(samples)/i/60,1))
            if input('Continue 8B training? [y/N] ').lower()!='y':
                sys.exit(0)
net.save_pretrained(folder)
evaluate()
print('Saved adapter')
