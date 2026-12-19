# Training our own model: crosswalks, stairs and poles

The COCO model already finds people, vehicles and stop signs. This model adds three things it does not know. The photos are private: they stay on your laptop and never go to Git.

## 1. Take the photos

- Hold the phone at chest height, in landscape, as when you walk.
- Aim for **400 to 600 photos from at least 6 different places**. Variety matters more than number: day and evening, sun and shade, old and new streets.
- Photograph streets **with and without** the three objects. The model must also learn what is not a pole.
- Stay on the pavement, away from traffic. Ask before you photograph someone up close.

## 2. What to label

| Class | Label | Do not label |
|---|---|---|
| `crosswalk` | The painted stripes on the road, one box around all of them | Faded paint you cannot see as stripes |
| `stairs` | Steps up or down, one box around the whole flight | A single kerb |
| `pole` | Anything thin and vertical at body height on the pavement: bollards, sign posts, lamp posts, poles | Tree trunks, walls, posts behind a fence |

**Label every crosswalk, stair and pole in every photo.** One forgotten pole teaches the model that poles are background. Very small objects far away can be skipped if you skip them every time.

## 3. Label with Label Studio, on your laptop

Label Studio is open source (Apache 2.0) and runs only on your laptop:

```bash
uvx label-studio start
```

It opens in your browser at `http://localhost:8080`. Create **one project per place**, for example `medina`. In *Settings > Labeling Interface > Code*, paste exactly:

```xml
<View>
  <Image name="image" value="$image"/>
  <RectangleLabels name="label" toName="image">
    <Label value="crosswalk" category="0" background="blue"/>
    <Label value="stairs" category="1" background="orange"/>
    <Label value="pole" category="2" background="red"/>
  </RectangleLabels>
</View>
```

The `category` numbers fix the order. Without them, Label Studio sorts the names alphabetically, and stairs and poles would swap.

When a place is done, export it in **YOLO** format and unzip it into `training/datasets/basira/<place>/`:

```text
training/datasets/basira/
  medina/
    classes.txt
    images/
    labels/
  gueliz/
    ...
```

A photo with nothing to label must still be marked as done, so that it gets an empty label file.

## 4. Check the photos and choose the split

```bash
uv run --project backend python training/prepare.py
```

The first time, it proposes `training/datasets/basira/split.yaml`. Each place goes **entirely** in train, val or test. The test places are streets the model never sees while learning, so they show how it will do in a new street. Read the proposal, edit it if you want, then run the same command again.

It stops on every problem: a forgotten label file, a wrong class number, a box outside the photo, or the **same photo in train and test**.

## 5. Train

Plug the laptop in: on battery the GPU is about twice as slow.

```bash
uv run --project backend python training/train.py --name street-v1
```

It saves `backend/models/street-v1.pt` and prints the lines to add to `backend/config/models.yaml`. Training uses no network: plots are switched off, because they can download a font and they copy your photos into the run folder.

## 6. Measure, and use the test set once

Compare models on the **val** split as often as you want:

```bash
uv run --project backend python training/evaluate.py --model backend/models/street-v1.pt
```

When you have chosen your final model, measure it **once** on the test split:

```bash
uv run --project backend python training/evaluate.py --model backend/models/street-v1.pt --final
```

A second `--final` is refused. If you looked at test scores to choose between models, those scores would be too good.

Both commands give precision, recall and mAP for each class, and save the 10 photos with the most errors in `training/runs/failures-*`: labels in green, answers in red. Explain each one in `docs/evaluation.md`. **Blur faces and number plates before you show any of these photos.**

## 7. Switch the model on

Add the printed lines to `backend/config/models.yaml`, under `models:`, then in `backend/config/gpu.yaml`:

```yaml
detector:
  extra_models: [street-v1]
```

The model file is not committed. Keep a copy, because the app checks its SHA-256 and refuses any other file.
