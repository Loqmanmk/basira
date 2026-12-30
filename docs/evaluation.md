# Evaluation

Only measured results. Each one says how it was measured.

## Phase 2: detection speed

Date: 2026-12-16. Laptop described in [decision 0002](decisions/0002-gpu-profile.md), on PyTorch 2.16.0 and Ultralytics 8.4.242.

**Test clip:** 300 images of 1280x720, made by moving over one sample photo of Ultralytics (`bus.jpg`). It is **not a real street video**, so it says little about detection quality.

Time for one image, detection only, with a warm model:

| Profile | Model | Image size | Mean | 95th percentile |
|---|---|---|---|---|
| GPU, half precision | yolo26n | 640 | 25.9 and 26.9 ms | 40.4 and 40.8 ms |
| GPU, half precision | yolo26s | 640 | 26.8 and 27.2 ms | 41.1 and 42.1 ms |
| CPU | yolo26n | 480 | 48.3 ms | 71.2 ms |

The GPU models were run twice. The CPU profile was run once.

**What it means:** the small model costs about the same as nano on this GPU, so the GPU profile keeps `yolo26s`. The target is 10 images per second, or 100 ms per image for **all** steps. Depth and tracking are not measured yet.

**Failure seen:** on this clip, nano labelled a vehicle as a car in 62 detections. The small model found the bus in all 300 images and reported no car.

## Phase 2: detection quality

Not measured. It needs real street videos.

## Phase 3: depth speed

Date: 2026-12-16. Same laptop and same test clip as above, with Depth Anything V2 Metric Outdoor Small and Transformers 5.27.1. Every third image, 100 in total. Two runs on the GPU:

| Precision | Shorter side | Mean | 95th percentile | Distances compared with the first line |
|---|---|---|---|---|
| Full | 518 | 117.0 and 120.2 ms | 120.0 and 122.7 ms | reference |
| **Half** | **518** | **42.3 and 41.1 ms** | **48.1 and 44.9 ms** | **0.1% median difference** |
| Half | 420 | 41.0 and 38.5 ms | 45.6 and 44.3 ms | 6.8% farther |
| Half | 350 | 39.5 and 53.7 ms | 45.5 and 78.2 ms | 12% farther |
| Half | 308 | 39.0 and 42.5 ms | 45.8 and 55.7 ms | 17% farther |
| Half | 252 | 38.7 and 42.6 ms | 44.9 and 52.5 ms | 27% farther |

**What it means**

- The GPU profile uses half precision and 518. Smaller images save almost nothing on this GPU.
- The image size changes the distances, so a correction is valid only for the size used to make it. The code checks this.

With `basira analyze`, in two runs: detection took 35.2 and 36.5 ms, and distance 41.9 and 45.5 ms. Together this is about 80 ms per image on average, for a target of 100 ms for all steps. The slower images can exceed 100 ms: the 95th percentiles are about 50 and 57 ms. The CPU profile was not measured with depth.

## Phase 3: distance error

**Not measured.** It needs the clips filmed with a tape measure.

## Phase 3: simulated effect of noise on the closing speed

A simulation, not a measurement: an object that does not move, 10 images per second, with random errors in its distance. The table shows how often its closing speed is wrongly 2 m/s or more, the limit of the approaching vehicle rule.

| Window | Random error | At 3 m | At 5 m | At 10 m |
|---|---|---|---|---|
| 600 ms | 10% | 0.1% | 2.8% | 16.3% |
| **1000 ms** (used) | 5% | 0% | 0% | 0% |
| **1000 ms** (used) | 10% | 0% | 0% | 2.7% |
| 1500 ms | 10% | 0% | 0% | 0.1% |

The real noise is unknown. Phase 4 must measure it on real clips.

## Phase 4: speed of the whole chain

Date: 2026-12-17. Same laptop and test clip as above, read at 10 images per second: 100 images. **The laptop was on battery**: the GPU stayed at 780 MHz out of 1560 MHz, and the driver reported that it was limiting itself.

| Step | Mean, two runs | 95th percentile, two runs |
|---|---|---|
| Detect | 59.9 and 57.6 ms | 73.3 and 74.3 ms |
| Track | 2.3 and 2.4 ms | 3.4 and 3.4 ms |
| Distance | 99.3 and 96.0 ms | 111.1 and 108.5 ms |
| Risk | 0.6 and 0.6 ms | 0.8 and 0.9 ms |
| **Total** | **162.1 and 156.5 ms** | **183.1 and 176.1 ms** |

On battery, the same depth test as in phase 3 took 102.1 ms instead of 42.3 ms on 2026-12-16. Whether the laptop was on mains power on 2026-12-16 was not recorded. **To do:** run again on mains power. On battery, the chain is too slow for 10 images per second.

## Phase 4: false urgent alert on the test clip

On the test clip, the chain announced "Stop. Bus devant" at 3.7 s. The bus never moves: the clip only slides the same photo up and down. Yet the depth model brought the bus from 13.9 m to 7.6 m in 1.2 s, so the bus looked like a vehicle approaching at 4 to 6 m/s.

This is one artificial case, not a measurement. It shows a risk to check on real clips in phase 9: the phone moves on the chest of a walking person, and that movement could create false closing speeds.

## Phase 4: tracker and simulated camera sway

A simulation, not a measurement: one box 120 pixels wide in a 1280-pixel image, swaying left and right twice per second, at 10 images per second, for 40 images.

| Sway to each side | Numbers given to the same object | Images without the object |
|---|---|---|
| 20 or 40 px | 1 | 0 |
| 60 px | 2 | 1 |
| 80 px | 2 | 2 |
| 100 px | 2 | 9 |

When the object gets a new number, it can be announced again. Real clips must show how much the image really sways.

## Phase 5: our own model

**Not trained.** It needs the author's labelled photos. Precision, recall and mAP per class on unseen places, and 10 failure examples, go here.

The tools were run once, on 40 drawn images from 4 fake places (not photos): the place split, the checks, 5 epochs of training of `yolo26n` on the GPU, the scores on val and test, the failure examples, a refused second use of the test set, and loading the model in the app. No network connection was made. The scores of that run mean nothing and are not reported.

## Phase 6: the live server with the real models

Date: 2026-12-19, **on battery**. `basira serve` without certificate, then a test client on the same laptop that sends the sample photo of Ultralytics as JPEG, one image after the other.

- Start until the server was ready: 28.4 s (loading both models).
- Time on the server for each of 8 images: 401, 212, 160, 160, 157, 167, 541 and 170 ms.
- Round trip seen by the client: 429, 235, 184, 194, 183, 197, 570 and 200 ms.

On battery this is about 5 images per second, half the target of 10. To measure again on mains power, then with the real phone in phase 8, where the Wi-Fi adds its own delay.

## Phase 4 on stock videos (not our phone)

Date: 2026-12-19, **on mains power**, but the GPU stayed at 780 MHz out of 1560 MHz: the driver reported "SW Power Cap" and "SW Thermal Slowdown" active during the whole run, at 51 to 63 °C.

**Videos:** three free clips from Pexels, by Earth Photart, filmed in Beni Mellal, Morocco. The camera is held at eye level and moves slowly, which is not the chest of a walking person. **Distances are uncalibrated**, because the camera is not our phone. The videos stay out of Git and out of any demo, because they show strangers.

| Clip | Length | Images analysed | Alerts | Urgent | Mean total per image | 95th percentile |
|---|---|---|---|---|---|---|
| `urban-street` (34800496) | 39 s | 397 | 11 | 10 | 167.9 ms | 272.9 ms |
| `busy-square` (34800500) | 27 s | 272 | 15 | 15 | 178.5 ms | 210.1 ms |
| `motorbikes` (34800502) | 6 s | 67 | 1 | 1 | 179.3 ms | 320.7 ms |

The first runs of `urban-street` and `busy-square` gave 143.6 and 175.5 ms.

**What was seen in the images**

- **Correct urgent alert:** in `busy-square` at 2.4 s, a car passes very close in front of the camera (3.5 m, uncalibrated): "Stop. Voiture devant".
- **False urgent alert:** in `urban-street` at 5.2 s, a small car 54.4 m away at the end of the street (uncalibrated) was urgent, probably because the depth of far objects trembles and looks like a fast approach. At the same moment, a car passing right in front stayed grey: its raw distance was 6.2 m.
- **Probably false:** in `urban-street` at 11.4 s, "Voiture à droite" is urgent for a car that is entering the image on the right edge. A car cut by the edge grows as it enters, which can look like an approach. A still image cannot prove it.
- **The tracker loses most objects.** In `urban-street`, 1271 objects were seen in one image only, and 1238 of them did not overlap another box: they are real detections, with confidence 0.4 to 0.9, that got a new number at the next image. Only 2 people were followed for 10 images or more. The likely cause is the moving camera. **An object that changes number can never be confirmed, so it can never be announced.**

**What it means:** with these clips, the app would speak far too often (26 urgent alerts in 66 s) and could miss objects. Three changes to test: a tracker that compensates for the camera movement (BoT-SORT), ignoring closing speeds of very far objects and of objects cut by the image edge, and real measures on our own phone.

## Speed after changing the laptop power settings

Date: 2026-12-19. HP ZBook 17 G6, original charger plugged in, Windows power mode "Performances élevées" when plugged in. The GPU power limit rose from 35 W (on battery) to 60 W. The driver still reports a software power limit: 90 W is the maximum of this GPU, and 60 W may come from an HP setting that was not changed.

| Measure | On battery, 2026-12-19 | After the change |
|---|---|---|
| Depth model alone, half precision, 518 | 102.1 ms | 39.9 ms |
| Detection and depth together (shorter side 308) | 137.1 ms | 68.9 ms |
| Whole chain on `busy-square`, mean | 178.5 ms | **93.8 ms** |
| Whole chain on `busy-square`, 95th percentile | 210.1 ms | 106.2 ms |

The mean is now under the target of 100 ms, about 10 images per second. The slowest 5% of images are a little above it.

## Phase 4 repair: before and after, on the stock videos

Date: 2026-12-19, plugged in, GPU limit 60 W. Same three Pexels videos, same detector and depth model, no phone correction. Three changes:

1. **Tracker:** BoT-SORT, which measures how the camera moved (optical flow on a copy about 320 pixels wide) before comparing the boxes, instead of ByteTrack.
2. **Approaching-vehicle rule:** a vehicle cut by the left or right side of the image is ignored (16 of the 25 urgent alerts before), and so is a closing speed above 30 m/s (3 alerts had 26 to 53 m/s).
3. **Speed:** computed only after 6 measures over at least 500 ms, instead of 4 over 300 ms.

| Clip | Urgent alerts | Urgent per minute | Objects seen in 1 image only | Objects followed 10+ images | Mean time per image | 95th percentile |
|---|---|---|---|---|---|---|
| `urban-street` before | 10 | 15.1 | 1271 | 60 | 93.0 ms | 105.6 ms |
| `urban-street` after | **3** | **4.5** | **493** | **99** | 113.3 ms | 128.8 ms |
| `busy-square` before | 15 | 33.1 | 1183 | 46 | 99.3 ms | 116.0 ms |
| `busy-square` after | **6** | **13.2** | **332** | **75** | 113.4 ms | 135.5 ms |
| `motorbikes` before | 1 | 9.0 | 19 | 27 | 96.3 ms | 108.3 ms |
| `motorbikes` after | 1 | 9.0 | 25 | 24 | 105.6 ms | 116.6 ms |

**Trackers on the same detections of `urban-street`:** ByteTrack 1271 objects seen once; BoT-SORT without camera correction 1245; BoT-SORT with it 569 (copy 960 pixels wide, 24 ms) or 490 to 493 (copy 320 pixels wide, about 11 ms in the tracker alone).

**What got worse**

- **Time:** about 20 ms more per image. The mean is now above the target of 100 ms.
- **The correct alert of `busy-square` is weaker.** A car passing very close in front, at 2.4 s, was urgent. It is now a warning at 2.5 s: the car fills most of the width, so it touches a side and its speed is ignored. Its uncalibrated distance, 3.5 m, is too far for the "obstacle under 1.5 m" rule.

**Not known:** these videos have no list of real dangers, so the number of missed dangers cannot be measured. The remaining urgent alerts were not each checked by eye.

## Wide vehicles touching a side

Date: 2026-12-19, **on battery**, so the times of this run are not comparable and are not reported. A vehicle cut by a side of the image now counts again when it is wider than half of the image, because it is then in front and not entering.

| Clip | Urgent alerts before this change | After |
|---|---|---|
| `urban-street` | 3 | 4 (a new one at 34.9 s, a car on the left, not checked by eye) |
| `busy-square` | 6 | 6 |
| `motorbikes` | 1 | 1 |

**It did not bring back the urgent alert of `busy-square` at 2.4 s.** The image-by-image values show why: the car enters from the right at 2.1 s, fills the whole width at 2.4 s (4.0 m, uncalibrated) and leaves on the left at 2.7 s. It **crosses** in front in 0.6 s, and does not approach. With 6 measures needed, its first speed comes at 2.5 s, 2.4 m/s, then 1.5 m/s as it leaves.

**What it means:** no rule covers a vehicle crossing close in front. The obstacle rule needs under 1.5 m, and this distance is uncalibrated. To study on our own clips, with calibrated distances.

## Live server: tracking and depth at the same time

Date: 2026-12-23, plugged in, GPU limit 60 W. `scripts/benchmark.py` behaves like the phone (images 960 pixels wide, one at a time) and sends `busy-square` to the real server **on the same laptop**. The Wi-Fi, the phone camera and the voice are not included. The first 5 seconds are left out of the round trips.

The tracker works mostly on the CPU and the depth on the GPU, and neither needs the other. They now run together instead of in turn.

| | In turn (35 s run) | Together (30 s run) |
|---|---|---|
| Round trip, median | 89 ms | **85 ms** |
| Round trip, 95th percentile | 110 ms | 106 ms |
| Images per second | 11.1 | 11.6 |
| Detection, mean | 29.9 ms | 33.1 ms |
| Tracking and distance, mean | 14.6 + 33.6 = 48.2 ms | **39.2 ms** |
| Server total, mean | 87.1 ms | 82.8 ms |

**The answers did not change:** on 200 images of `busy-square`, both versions gave the same objects, distances, levels and alerts (1874 objects, 7 alerts).

**Limits:** one run of each, so the small gain of about 4 ms in the median is close to the variation between runs. The gain on the tracking and distance step is clearer (9 ms).

### 15 minutes without a stop

Same day and same setup, with the demo window open: `scripts/benchmark.py --seconds 900`, with the images of `busy-square` in a loop.

| | Result |
|---|---|
| Images answered | 9375, 10.5 per second, no error |
| Round trip | median 94 ms, 95th percentile 115 ms, slowest 232 ms |
| Growing delay | none: median 98 ms in the first third, 94 ms in the last third |
| Memory of the server | about 1550 MB at the start, 1530 MB at the end |

**Not measured here:** the real phone, its camera, the Wi-Fi and its battery. The same test must be done again with the phone.

## First test with the real phone

Date: 2026-12-23. The author's Android phone, in Chrome, on the home Wi-Fi with HTTPS, sitting at home. The phone connected, and the author was detected as a person in the demo window.

**Not measured yet:** the round trip with the phone, 15 minutes with the phone, the voice and vibration one by one, TalkBack, and any real street.

Later the same day, the app was installed from Chrome ("Installer") on the same phone. Opened from its icon, it said "Assistance active. Tout fonctionne."

## The more talkative alerts

Date: 2026-12-23. After the first test with the real phone, the alerts were too silent. New rules are in `docs/PLAN.md`. The same three stock videos (not filmed with our phone, distances not corrected):

| Video | Length | Alerts | Of which urgent |
|---|---|---|---|
| urban-street | 39 s | 5 | 4 |
| busy-square | 27 s | 6 | 6 |
| motorbikes | 6 s | 1 | 1 |

**It does not talk all the time, but this is not proof that it says enough.** No pedestrian was announced: on `urban-street` and `busy-square`, the nearest measured person was at 3.5 m, and half of them were beyond 30 m. For the people seen from head to feet, the measured distance is about 1.4 to 1.8 times the distance that their size implies. This is a rough estimate: it supposes a height of 1.7 m and a lens of 40 to 50 degrees, and the real distances are unknown.

**What it means:** before the correction of the phone, somebody at 1 m may be judged at 1.4 to 1.8 m, so alerts come late. `basira setup-distance` measures this for the real phone. Its result is not known yet.

**A bug found on the way:** when the laptop answered very fast, as with nothing in view, the phone could send more than 15 images per second, and the server closed the connection as a flood. The phone now sends at most 10 per second. This was reproduced with a simulated phone and in a test, not seen on the real phone.

## Dangers caught and missed: the first blind test

Date: 2026-12-28. Five free videos from Pexels that Basira had never seen, 109 seconds in total: a pavement in daylight, a busy street at night, a crossing at dusk filmed from a motorbike, outdoor steps, and a crowd. The distances are **not corrected**, because these are not our phone.

**How it was marked:** one image per second, by eye, **before** Basira ran. 18 moments are "required": a walking person should hear something. In 14 of them, "Stop" is justified. The list is in [evaluation/stock-videos.yaml](../evaluation/stock-videos.yaml) and was not changed after the results. It was made by the AI assistant that wrote the code, not by the author or a visually impaired person.

**How it is counted** (`basira evaluate`): an alert is correct when it names the right object, on the right side, at most 0.5 s outside the marked time. An urgent alert that matches no urgent moment is a false one, even if the object is really there. A danger counts as caught at any level, so a calm "Personne devant" counts where "Stop" was justified.

| | First try, blind | After the changes below, **not blind** |
|---|---|---|
| Dangers caught | 4 of 18 | **9 of 18** |
| Of which urgent moments | 4 of 14 | **9 of 14** |
| False urgent alerts | 13 (7.2 per minute) | **2 (1.1 per minute)** |
| Alerts that match nothing | 11 | 2 |
| Mean delay after the mark | 1.3 s | 1.1 s |

**The right column proves only that the causes were understood.** The rules were changed after seeing these videos. A real proof needs new clips.

### Causes and changes

1. **A distance that falls while the car keeps its size.** In `night-street`, a car went from 12.6 m to 7.0 m in 0.5 s without getting wider. The approaching rule now also needs the box to grow by 20% per second. The trials at 0%, 10% and 20% gave 7, 4 and 2 false urgent alerts, with the same 9 dangers caught.
2. **People measured too far.** For people seen from head to feet, the measured distance was typically 1.3 to 2.3 times what their size implies, depending on the video. Somebody who fills two thirds of the image was "at 5.9 m". The distance is now never more than the one of a person of 1.9 m with the same size in the image. The angle of view, 45 degrees, is supposed, not measured.
3. **No rule for a vehicle that crosses.** Added: a vehicle under 5 m that moves sideways, towards the path, by 30% of the image width per second, after removing the movement of the camera.

**The crossing rule on the older videos:** `busy-square` has 6 urgent alerts, as before, but not the same ones: 5 are now cars that pass close in front, the first at 2.3 s, while the car arrives. In `motorbikes` there are 2 (1 before), and in `urban-street` 4 (4 before). The 9 that come from close vehicles were checked by eye on still images: all show a vehicle passing close in front. The far alert of `busy-square` at 23.4 s was not checked.

### What is still missed

- **Stairs and crosswalks:** 3 of the 9 misses. The detector does not know them.
- **People close by, 4 misses:** a man and a woman passing in `night-street`, a group in `crowd`, and the delivery rider in `dusk-crosswalk`. When somebody else was announced just before, the second person is often not.
- **Vehicles, 2 misses:** a loaded motorbike and a van at night, and a truck that turns across the path in `day-pavement`. **This truck was caught in the first try, and no longer is:** its distance fell without the truck growing enough.

## A ready-made model for stairs, poles and crosswalks: not used

Date: 2026-12-28. `yoloe-26s-seg-pf` from Ultralytics knows 4,585 names without training. Tried on one image per second of the same five videos, at 640 pixels with a threshold of 0.1, then on 15 images at 640 and 1280 pixels with a threshold of 0.05. It takes 35 to 40 ms more per image.

| What | Result |
|---|---|
| Stairs in `steps` (10 images) | never found: it says "box girder bridge" or "fortification" |
| Crosswalk in `dusk-crosswalk` (10 images) | never found |
| Crosswalk in `day-pavement` (28 images) | 6 images, with a best confidence of 0.33. One other image gave 0.63 |
| Poles | mostly street lights and telegraph poles far away, best 0.65 |

**Decision:** it stays out of Basira. It misses what matters, and a false "Passage piéton" is worse than silence. Our own model, trained on our own photos, remains the plan ([training/README.md](../training/README.md)).

## Speed with the new rules

Date: 2026-12-28, plugged in, GPU limit 60 W, `scripts/benchmark.py` with `busy-square`, 30 s per run, on the same laptop. The previous version was measured between two runs of the new one.

| | New, run 1 | Previous version | New, run 2 |
|---|---|---|---|
| Images per second | 8.8 | 7.8 | 9.5 |
| Round trip, median | 113 ms | 125 ms | 105 ms |
| Step "risk", mean | 1.5 ms | 0.8 ms | 1.4 ms |

**The new rules cost under 1 ms. But the laptop was slower than on 2026-12-23** (10.5 to 11.6 images per second), with both versions, and the cause is not known. The goal of 10 per second was not reached that day.

## Silent failures found by the review

Date: 2026-12-28. Reproduced with a simulated laptop and camera, then fixed. **Not checked on the real phone.**

- **A stuck AI:** the laptop kept sending "I am here", so the phone stayed "active" and said "Rien de détecté". It now pauses after 3 s without an answer to its images. The laptop also runs its models once before the phone connects, because the first image of a cold model took 3.7 s.
- **A camera taken by another app or a call:** the video element keeps its last image, which could be sent again and again. The phone now checks that the camera is live, and says "La caméra s'est arrêtée".
- **A short Wi-Fi cut:** the laptop keeps the old session for up to 10 s and answered "busy", which stopped the phone until a touch. The phone now tries again by itself.

## The 90% goal, function by function

Date: 2026-12-28. The author's goal: every function must reach 90%, for the dangers caught **and** for the alerts that are true. `basira evaluate` now gives both for each function. Under 20 dangers it never says "reached", because a good result can be luck.

The same five stock videos, so **not blind**: the rules were tuned on them.

| Function | Dangers caught | True alerts | 90% goal |
|---|---|---|---|
| People | 11 of 12 | 21 of 22 | not enough dangers to say |
| Vehicles | 2 of 3 | 3 of 5 | not reached |
| Stairs | 0 of 1 | none | not reached: not detected |
| Crosswalks | 0 of 2 | none | not reached: not detected |
| Poles, holes | not marked as required | none | not detected |
| **Total** | **13 of 18** (9 before), urgent moments 12 of 14 | 2 false "Stop" (2 before) | **not reached** |

### What changed

Six of the nine dangers missed before were **seen** by the AI, then silenced by the rules.

1. **People, bicycles and motorbikes that come closer** are a warning in any zone, under 4.5 m, if they grow by 20% per second. Before, somebody on a side was said only under 2 m.
2. **People ahead** are a warning under 5 m (4 m before).
3. **An approaching vehicle** is urgent under 3.5 s before contact (3.0 before). The turning truck was missed at 3.03 s.

**Price:** Basira speaks more: 40 alerts instead of 25 on the eight stock videos, 182 s in total.

### Tried and refused

| Idea | Why not |
|---|---|
| 3 sightings before "Stop" instead of 2 | One false alert less, but `busy-square` kept 1 of its 6 urgent alerts, and 5 of the 6 were crossing cars checked by eye |
| The same phrase again after 3 s instead of 5 | One more danger caught, but "Personne devant" every 3 s in a busy street |
| Obstacles from the distance image, without a trained model | It took the road for an obstacle, and missed white posts and the steps |
| Distance on every second image | Same score on the marked videos, but 3 of the 9 crossing cars checked by eye were lost on the others |

### The distances matter most

The same decisions, with every distance changed on purpose:

| Distances | Dangers caught | False "Stop" |
|---|---|---|
| 25% too short | 13 | 4 |
| as measured | 13 | 2 |
| 25% too long | 11 | 2 |

So the correction with a tape measure comes before any other tuning.

### Why the speed stays near 10 images per second

The distance model takes about 37 ms, of which about 30 ms is Python preparing the work: a smaller image is not faster on this laptop. The GPU also reported that it slowed down for heat and power (780 MHz of about 1500). `torch.export` was 5 times slower. A direct preparation of the image gave the same distances but saved only 1.4 ms. The next idea is ONNX Runtime, which runs the model without Python: not installed, not measured.
