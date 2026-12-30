# 10 interview questions

These answers are a draft. **Say them in your own words**, and change what does not sound like you. If you cannot explain one without reading, open the file it names.

**1. What is Basira?**
A phone films the street for somebody who cannot see. A laptop finds the dangers, and the phone says only the most important one. The hard part is not to detect: it is to choose what to say, and when to stay silent.

**2. Why rules, and not an AI that decides?**
A wrong alert must be explained and corrected. With rules, I can say why "Stop" was said, and write a test for it. The AI models only see: they give boxes and distances. (`backend/src/basira/domain/risk/rules.py`)

**3. How do you know the distance with one camera?**
A model learned from many images how perspective and size relate to distance. It is often wrong on a new camera, so I correct it with a tape measure. For a person, I also use their size: somebody who fills the image cannot be far.

**4. What was your worst result?**
The first blind test: 4 dangers of 18, and 13 false "Stop" alerts in under two minutes. It showed two causes. The distance trembled, and people were measured too far. After the fixes: 13 of 18, and 2 false alerts. But I tuned it on the same videos, so I still need new ones to prove it.

**5. How did you remove the false alerts?**
With a physical fact: what comes closer must grow in the image. The false cars had a distance that fell, but their size did not change.

**6. Why does the camera movement matter?**
When the person turns, every parked car slides across the image. I measure how the whole image moved, and subtract it. Without that, each parked car would look like a car that crosses. (`backend/src/basira/application/box_motion.py`)

**7. How fast is it?**
About 9 to 11 images per second with the laptop plugged in, measured with a simulated phone. Only one image travels at a time, so an alert never describes an old image.

**8. What happens when something breaks?**
The phone says it. We tested the lost connection, a stuck AI and a stopped camera with simulated failures. The review found cases where the phone would have said "Rien de détecté" with a stuck AI. For this user, silence is the most dangerous bug.

**9. How do you protect the video?**
It stays in memory, between the phone and the laptop, encrypted. A code of 256 random bits pairs one phone. Nothing is recorded, and nobody is recognised. I also wrote what is not protected. (`docs/threat-model.md`)

**10. Could a blind person use it tomorrow?**
No. It still misses 5 of the 18 dangers in my test, it does not see stairs, and it was not tested in real streets. The next steps are the distance setup, 10 street clips, then interviews. A test with a visually impaired person needs proper supervision.

**If they ask how you worked:** I directed an AI assistant, with written rules: one phase at a time, tests first, no result without a measure. I made the decisions and tested on my phone. Then explain one decision that you changed, such as making the app speak more after your first test.
