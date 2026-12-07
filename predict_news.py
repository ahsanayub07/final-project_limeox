"""Predict the category of a news text with the trained transformer.

Run from D:\\transformer project with the .venv active:
  python predict_news.py

Paste a news title and text (one line), press Enter, and it prints the top 3 categories.
Press Enter on an empty line to stop.
Nothing is written or changed; the script only reads the model and the label map.

Optional:
  python predict_news.py --model models\\transformer_20261206_131632\\best_model
  python predict_news.py --text "Federal Reserve holds interest rates steady"
"""
import argparse
import json
from pathlib import Path


def newest(pattern):
    folders = sorted(Path(".").glob(pattern))
    if not folders:
        raise SystemExit(f"Nothing found for {pattern}")
    return folders[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="", help="best_model folder (default: newest in models\\transformer_*)")
    ap.add_argument("--labels", default="", help="label_map.json (default: newest datasets\\classification_*)")
    ap.add_argument("--text", default="", help="one text to classify (otherwise it asks in a loop)")
    ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--max-length", type=int, default=256)
    args = ap.parse_args()

    model_dir = Path(args.model) if args.model else None
    if model_dir is None:
        found = [p for p in sorted(Path("models").glob("transformer_*/best_model")) if p.is_dir()]
        if not found:
            raise SystemExit("No models\\transformer_*\\best_model folder found. Extract best_model.zip there first.")
        model_dir = found[-1]
    labels_path = Path(args.labels) if args.labels else newest("datasets/classification_*") / "label_map.json"
    label_map = json.loads(labels_path.read_text(encoding="utf-8"))
    names = [label_map[str(i)]["label"] for i in range(len(label_map))]

    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    print(f"Loading model from {model_dir} ...", flush=True)
    try:
        tok = AutoTokenizer.from_pretrained(str(model_dir))
    except Exception:
        tok = AutoTokenizer.from_pretrained("distilroberta-base")
    model = AutoModelForSequenceClassification.from_pretrained(str(model_dir)).eval()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)
    print(f"Ready ({device}, {len(names)} categories).")

    def predict(text):
        text = " ".join(text.split())[:1500 + 300]   # same idea as training: title + first 1,500 characters
        x = tok(text, truncation=True, max_length=args.max_length, return_tensors="pt").to(device)
        with torch.no_grad():
            p = torch.softmax(model(**x).logits, dim=-1)[0]
        v, i = p.topk(min(args.top, len(names)))
        for a, b in zip(v.tolist(), i.tolist()):
            print(f"  {a:6.1%}  {names[b]}")

    if args.text:
        predict(args.text)
        return
    while True:
        text = input("\nNews text (empty line to stop): ").strip()
        if not text:
            break
        print("Category:")
        predict(text)


if __name__ == "__main__":
    main()
    