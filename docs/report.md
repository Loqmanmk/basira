# Basira: project report

December 2026. Every number here comes from [evaluation.md](evaluation.md), where its conditions are written.

## 1. The problem

A white cane finds what is on the ground, about one metre ahead. It does not find a car that arrives, a motorbike on the pavement, or somebody who stops in the way. Many apps describe a scene, but someone who walks in a street needs their ears: they already use them to hear the traffic.

**The question of the project:** can a phone and an ordinary laptop notice the danger that matters, and say it in time, without talking too much?

## 2. The answer in one minute

The phone films at chest height and sends about 10 images per second to a laptop. For each image, the laptop:

1. **detects** people and vehicles (YOLO26 small);
2. **tracks** them, so one car keeps one number (BoT-SORT, which corrects the movement of the camera);
3. **estimates distances** from the single image (Depth Anything V2, small, outdoor, in metres);
4. **judges the danger** with simple rules written in Python;
5. **chooses one phrase, or silence**.

The phone turns the answer into French speech, a sound and a vibration.

## 3. The main choices

| Choice | Why | Price |
|---|---|---|
| The laptop computes, not the phone | Larger models, no cloud, private images | The laptop must be close |
| Rules decide, not an AI | Each alert can be explained, tested and corrected | Each kind of danger must be written |
| One image in flight | An alert never describes the past | A slow image lowers the rate |
| A web app installed from Chrome | One code base, nothing on a store | HTTPS needs a certificate on the phone |
| Say little | Constant speech hides the sound of the street | Some true information is not said |

The code has three layers: `domain` (the rules, pure Python), `application` (the steps), `infrastructure` (models, server, video). Dependencies point only inwards, and CI refuses a change that breaks this.

## 4. What the measures taught

### A test that hurt

Five stock videos were marked by eye **before** Basira ran on them: 18 moments when a walking person should hear something. The first result was bad: **4 dangers announced of 18, and 13 false "Stop" alerts in 109 seconds**. At night, Basira missed a man walking just ahead, and shouted about cars far away.

### Two causes, two physical facts

**The false alerts.** The depth model trembles. The distance of a far car could fall from 12.6 m to 7 m in half a second, which looks like a car rushing in. But in the image, that car did not grow. **What comes closer must grow**, so the rule now asks for both.

**The missed people.** Without a correction for the phone, people were measured 1.3 to 2.3 times too far. But somebody who fills two thirds of the image cannot be 6 m away, whatever the model says. **The size of a person gives a maximum distance**, so Basira now uses the smaller of the two.

**The car that crosses.** A car that passes in front does not come closer, so no rule saw it. A new rule looks at the sideways movement, after removing the movement of the camera. Without that, turning around would make every parked car "cross".

| | First try | After |
|---|---|---|
| Dangers announced | 4 of 18 | **13 of 18** |
| Of the 14 urgent ones | 4 | **12** |
| False "Stop" alerts per minute | 7.2 | **1.1** |

**This table is not a proof.** The rules changed after seeing these five videos. The honest proof needs new videos, marked before the test.

### What is still missed

- **Stairs and crosswalks (3 of the 5 misses).** The detector does not know them. A ready-made model with 4,585 words was tried: it found no stairs in the stairs video and no crosswalk at dusk. It stays off: "Passage piéton" at the wrong place would be worse than silence.
- **A loaded motorbike** in a busy street at night, announced as a person because of its rider.
- **A second person in a crowd,** when "Personne devant" was said less than 5 s before.

**Silenced, not unseen.** Six of the first nine misses were detected by the AI, but the rules kept them quiet. This is why the rules are measured, not only the AI.

## 5. Never fail silently

For somebody who cannot see the screen, silence means "nothing to say". So a broken system must speak. The final review found three cases where it did not:

| Case | Before | Now |
|---|---|---|
| The AI is stuck, but the laptop still says "I am here" | "Assistance active. Rien de détecté." | The pause is said after 3 s |
| Another app or a call takes the camera | The last image could be sent again and again | "La caméra s'est arrêtée." |
| The Wi-Fi cuts for a few seconds | "Already used by another phone", and a touch was needed | It connects again by itself |

These are tested with a simulated laptop and camera, not yet on the phone.

## 6. Security and privacy

- The images stay in memory and on the local network. No cloud, no recording, no recognition of people.
- HTTPS everywhere outside the laptop, a pairing code of 256 random bits, and one phone at a time.
- Every image is checked for size, type and dimensions before it is decoded.
- Every AI model is checked against its SHA-256 before it is loaded.

The threats, the protections, their tests and **what is not protected** are in [threat-model.md](threat-model.md).

## 7. Quality

- 617 automatic tests on the laptop and 137 on the phone app. The rules are covered at 100%.
- The new code was broken on purpose in 16 places. The tests noticed 15. The missing test was then added, and it notices the last one.
- Every change on GitHub runs the tests, an audit of the dependencies and a search for secrets.

## 8. Limits

- **No real street test yet**, and the distance error with the real phone is unknown.
- **The dangers were marked by the AI assistant that helped to write the code**, from still images, not by a visually impaired person.
- **It does not see** stairs, poles, holes, kerbs or crosswalks.
- **It needs a laptop**, better plugged in. On battery, the AI is about twice as slow.
- **The voice, the vibration and TalkBack** were not checked one by one on the phone.

## 9. What comes next

1. Correct the distances with a tape measure, and measure the error.
2. Film 10 clips in different conditions, mark the dangers first, then measure.
3. Interview visually impaired people about the phrases, seated and safe.
4. Only then, with the agreement of the teacher and proper supervision, plan a test with them.
5. Train a model of stairs, poles and crosswalks from our own photos.

## 10. How it was made

The author directed the project, made the decisions and tested it on the phone. An AI assistant (Claude Code) wrote most of the code, the tests and the documents, under the rules written in [CLAUDE.md](../CLAUDE.md).
