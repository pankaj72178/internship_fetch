"""train_lora.py - LoRA fine-tune a small open model for extraction (run on a GPU)."""
from datasets import load_dataset
from peft import LoraConfig
from trl import SFTConfig, SFTTrainer

BASE = "<pick-a-small-instruct-model>"  # a 3B-8B instruct model with a licence that fits you
if BASE.startswith("<"):
    raise SystemExit("Set BASE in train_lora.py to a real model id before training.")

data = load_dataset("json", data_files={"train": "sft_train.jsonl", "validation": "sft_val.jsonl"})

trainer = SFTTrainer(
    model=BASE,
    train_dataset=data["train"],
    eval_dataset=data["validation"],
    args=SFTConfig(
        output_dir="out-internship-lora",
        num_train_epochs=2,
        per_device_train_batch_size=2,
        gradient_accumulation_steps=8,
        learning_rate=1e-4,  # adapters use a higher LR than full fine-tuning
        eval_strategy="steps",
        eval_steps=50,
        logging_steps=10,
        # Learn the JSON answer, not the prompt. Needs a model whose chat template
        # marks assistant turns with {% generation %}; if training errors on this,
        # set it to False (or use a template that has the marker).
        assistant_only_loss=True,
    ),
    peft_config=LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05,
                           target_modules="all-linear", task_type="CAUSAL_LM"),
)
trainer.train()
trainer.save_model("out-internship-lora")
