# Pakka Bill

Indian GST bills write the total twice, once in figures and once in words. Pakka Bill reads both.

Patram 1.5 reads each bill in two separate looks. The bill's own proofs then decide what goes into the books, what a person must see first, and what is not on the bill at all.

Entry for the Patram Innovision Hackathon by BharatGen, Track 3: Zero silent errors. The tests are running now and the results will be added here.

## Try it

```
pip install -r requirements.txt
python -m pakka bill.jpg --bits 4
```

You need access to [bharatgenai/Patram1.5-7B](https://huggingface.co/bharatgenai/Patram1.5-7B) and a read-only Hugging Face key in `HF_TOKEN`.
