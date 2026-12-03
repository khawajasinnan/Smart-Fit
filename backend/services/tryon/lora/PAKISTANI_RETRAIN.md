# Retraining the try-on on Pakistani outfits

**Goal:** a new version of the try-on adapter that draws Pakistani outfits better (gharara, sharara, lehenga,
saree, dhoti/chola, pant coat, sherwani, shalwar kameez, women's 2/3-piece suits, kurta, and Balochi, Sindhi,
Punjabi and Gilgiti dress) without getting worse at the Western clothes it already handles (shirts, T-shirts,
hoodies, jeans, trousers, tops).

**Your decisions (25 Nov 2026):**
- You collect photos of the rare outfits.
- Store product photos are used for training, for academic use only. They stay private, are never committed,
  and are deleted afterwards.
- Preparation and training run on Kaggle's free T4 x2 GPUs.
- Turbans and other headwear are left out: the try-on changes clothes from the neck down.

**How it works:**
1. **Pack (this PC).** It holds about 3,900 store products from the catalog plus your collected sets: four
   photos each, framed to 768 x 1024 without stretching. Each item gets the same try-on settings the app uses
   when it serves that product: slot, caption, whether the legs are painted, and the lower piece's cut. The
   pack also carries the adapter the app runs today, checked against its pinned checksum.
2. **Prepare (Kaggle, notebook `pk_prepare`).** For each product it finds a full-length photo of the person
   wearing the outfit and a separate photo of the garment. It cuts the garment out and makes the mask and the
   body map (DensePose), using the app's own code. Then it reports what it kept and why it left the rest out.
3. **Train (Kaggle, notebook `pk_train`).** It starts from today's adapter, makes one pass over the data at a
   gentle learning rate, and repeats the rare outfits a little. If the old DressCode pack is attached, it also
   replays some DressCode pairs.
4. **Judge.** The new and the live adapter run on the same held-out pairs, which were never trained on:
   - **Pakistani outfits:** the new adapter must be better.
   - **Reference pairs** (VITON-HD, plus DressCode when attached): it must not be worse.

   The notebook prints **PROMOTE** or **KEEP THE LIVE ADAPTER**, with the numbers.

## 1. Collect the rare-outfit photos

Put them in `D:\Smart-Fit\datasets\pk-tryon\collected\`. Git ignores that folder.

```
collected\
  gharara\
    set001\
      worn.jpg        a person wearing it, head to feet, facing the camera
      garment.jpg     the same outfit alone (flat, on a hanger or a mannequin), or a 2nd worn photo
      info.txt        optional, one line:  name: Maroon Embroidered Gharara Suit
    set002\ ...
  sharara\  lehenga\  saree\  dhoti_chola\  balochi\  sindhi\  punjabi\  gilgiti\  pant_coat\  sherwani\
```

**Rules for each set:**
1. One set is **one outfit**. It needs **2 or more different photos of that same outfit**. The best pair is
   one worn photo plus one photo of the outfit alone.
2. Each worn photo shows **one person, full length**: head to feet, ankles visible, facing the camera, in
   good light.
3. Photos must be at least **480 px on the short side and 640 px on the long side**. Bigger is better.
4. **People's consent:** use only photos you may use for this academic project, such as a brand's lookbook or
   friends and family who agreed. No children.
5. **Aim for 100 or more sets per outfit.** Fewer still helps: the rare outfits are repeated up to 3 times
   in training.

The folder names must be exactly the ones above.

**Check your folders at any time** (from the `backend` folder):

```
.\.venv-cpu\Scripts\python.exe services\tryon\lora\build_pakistani_pack.py --check-collected D:\Smart-Fit\datasets\pk-tryon\collected
```

It prints how many usable sets each outfit has and what is wrong with the others. For example: too small, only
one photo, or the same photo saved in two sets.

## 2. Build the pack (this PC)

```
.\.venv-cpu\Scripts\python.exe services\tryon\lora\build_pakistani_pack.py data\pk-pack --zip
```

It downloads the store photos politely, 4 at a time. If the stores start refusing, it stops and keeps what it
has. Expect roughly 2–3 GB and about an hour. Run it with `--dry-run` first to see the counts only.

## 3. Kaggle: upload

1. **Datasets → New Dataset.** Upload `data\pk-pack.zip` and name it **SmartFit PK try-on pack**. Set it to
   **Private**.
2. **Optional but recommended:** your old *SmartFit LoRA DressCode pack* dataset. If it is no longer on
   Kaggle, re-upload `backend\data\lora-dresscode-pack` (2.2 GB), also **Private**.

## 4. Kaggle: prepare (about 2–4 hours)

1. **Code → New Notebook → File → Import Notebook.** Choose `backend\services\tryon\lora\notebooks\pk_prepare.ipynb`.
2. In the right-hand panel:
   - Accelerator **GPU T4 x2**, Internet **On**.
   - **Add Input:** the *SmartFit PK try-on pack*.
3. **Save Version → Save & Run All (Commit).**
4. **If it stops at its time limit,** run it again with **Add Input → Your Work →** this notebook's output.
   It continues where it stopped.
5. **At the end,** look at the per-outfit report and `sheet.jpg`. The sheet shows the person | the garment |
   the mask in pink | the body map. The pink should cover the outfit, and the garment should be that outfit.
   Send me a screenshot if anything looks wrong.

## 5. Kaggle: train and judge (about 6–9 hours of training, 1–2 sessions, then about 1–2 hours of checks)

1. Import `notebooks\pk_train.ipynb` the same way. Use **GPU T4 x2** with Internet **On**.
2. **Add these inputs:**
   - the *SmartFit PK try-on pack*;
   - **Your Work →** the finished `pk_prepare` output;
   - the *SmartFit LoRA DressCode pack*, if you have it.
3. **Save & Run All (Commit).**
4. **For each later session,** also add **Your Work →** this notebook's latest output.
5. **Attach the same inputs every time.** The notebook checks this, because the data must not change in the
   middle of a run.
6. **When training is complete,** the next session runs the checks and prints PROMOTE or KEEP THE LIVE
   ADAPTER, with the reasons.
7. **Download `results_lora_pk.zip`** into `backend\data\` and tell me.

## 6. Going live (I do this with your OK)

These steps happen only if the verdict is PROMOTE:
1. I upload the new adapter to the Modal storage as `pakistani-v1`.
2. I pin its checksum in `modal_app.py` and bump the pipeline revision.
3. I redeploy, then re-test on your test photos. This uses GPU runs, and I will ask how many first.

The live adapter stays in Modal storage, so going back is one line.

## 7. Clean-up (your decision on store photos)

Once training is done:
1. Delete the Kaggle datasets and the notebook outputs that contain photos.
2. Delete `backend\data\pk-pack` and `pk-pack.zip` on this PC.

Keep only `results_lora_pk.zip`. It contains the adapter and the scores, with no store photos.

## Files

| File | Where it runs | What it does |
|---|---|---|
| `pk_outfits.py` | here + Kaggle | the outfit list, product → outfit, photo pairing, balance, the PROMOTE rule |
| `build_pakistani_pack.py` | here | checks collected photos, picks and downloads store photos, writes the pack |
| `prepare_pack.py` | Kaggle | masks, DensePose, garment cut-outs, manifests, report, contact sheet |
| `eval_lora.py --baseline-adapter` | Kaggle | new vs live adapter on the same pairs |
| `notebooks/pk_prepare.ipynb`, `pk_train.ipynb` | Kaggle | the two notebooks (generated by `make_notebooks.py`) |
| `tests/test_pk_retrain.py` | here | 44 tests; the Kaggle preparation is tested with a stand-in for the GPU models |
