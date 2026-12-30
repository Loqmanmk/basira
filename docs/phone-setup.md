# Connect an Android phone

The phone sends its camera images to the laptop over the Wi-Fi. Chrome allows the camera only on a secure page, so the phone must first trust a certificate made by this laptop.

**This is a prototype. Do the first tests sitting at home. It does not replace a white cane, a guide dog or a sighted guide.**

## 1. Prepare the laptop (once)

1. Plug in the original charger. On battery the AI is about twice as slow.
2. Connect to a Wi-Fi that you own, and mark it as private: **Paramètres > Réseau et Internet > Wi-Fi > Propriétés > Réseau privé**. Do not do this on a public Wi-Fi.
3. Build the app and make the certificate:

```bash
npm --prefix frontend run build
uv run --project backend basira certificate
```

The last command writes three files in the `certificates` folder, which Git ignores:

| File | Use |
|---|---|
| `basira-phone.crt` | **The only one to copy to the phone.** It holds no secret. |
| `laptop.pem` | The certificate of the laptop |
| `laptop-key.pem` | Its private key. **It never leaves the laptop.** |

The certificate works for one address of the laptop, for 90 days. If the laptop gets another address, `basira serve --wifi` says so. Then run `basira certificate` again and install the new file on the phone.

## 2. Install the certificate on the phone (once)

1. Copy `basira-phone.crt` to the phone with a USB cable, for example into **Download**.
2. Open **Settings > Security & privacy > More security settings > Encryption & credentials > Install a certificate > CA certificate**. In French: **Paramètres > Sécurité et confidentialité > Autres paramètres de sécurité > Chiffrement et identifiants > Installer un certificat > Certificat CA**. The names change with the brand: searching for "certificat" in the settings also works.
3. Android warns that your data will not be private. This warning is for certificates from strangers. This one can only be used for the address of your laptop, because the key that could make others was never saved. Accept, then choose `basira-phone.crt`.

Android may ask you to set a screen lock first, and may show a "network may be monitored" notice as long as the certificate is installed.

## 3. Pair the phone (once)

```bash
uv run --project backend basira serve --wifi
```

On Windows, a double-click on `demarrer-basira.cmd` does the same. Add `--demo` to show on the laptop what the AI sees.

- **Windows may ask about the firewall.** Allow **private networks only**.
- Scan the QR code with the phone camera, and open the link in **Chrome**.
- Allow the camera when Chrome asks.

The phone keeps the code, so **you scan only once**. At the next starts no code is shown. Stop with `Ctrl+C`.

| Need | Command |
|---|---|
| Show the code again, for the same phone | `uv run --project backend basira serve --wifi --pair` |
| A lost phone, or a code seen by somebody | `uv run --project backend basira forget-phone`, then start again and scan the new code |

### Measure the distances (once)

Until this is done, the phone gives no distance, and it speaks late because the camera seems to place people too far. Follow "Correct the distances for a phone" in the [README](../README.md). If the lens, the model or its image size changes, do it again.

### Put the icon on the phone

In Chrome, on the Basira page: menu **⋮ > Ajouter à l'écran d'accueil**, then **Installer** if Chrome offers it. On a private network, Chrome may make a simple shortcut instead of a full-screen app.

### Every day after that

1. On the laptop, double-click `demarrer-basira.cmd`.
2. On the phone, touch the Basira icon. No cable and no code.

If the laptop is off, the app still opens, and says "Ordinateur introuvable" when it is started.

### Keep the same address

The certificate, the code and the icon work for one address of the laptop. In the settings page of your Wi-Fi box, reserve the current address for the laptop (often called "DHCP static" or "réservation d'adresse"). For use without this Wi-Fi, see the next section.

## 4. Use it without the home Wi-Fi

The laptop can make its own Wi-Fi, called a mobile hotspot. The phone connects straight to it. Basira needs no internet. The hotspot has its own certificate, pairing code and icon, so the home setup keeps working.

**Not yet tested with a real phone or without internet.** Test it at home first.

### Prepare it (once, at home)

1. Make the certificate of the hotspot:

```bash
uv run --project backend basira certificate --hotspot
```

2. Copy `certificates/hotspot/basira-phone.crt` to the phone and install it, as in section 2. Keep the first certificate: it is the one of the home Wi-Fi.
3. On the laptop: **Paramètres > Réseau et Internet > Point d'accès sans fil mobile**. Choose a long password, turn off the power saving option if there is one (it stops the hotspot when no phone is connected), then turn the hotspot on.
4. On the phone, connect to the Wi-Fi of the laptop. If Android says that it has no internet, choose to **stay connected**.
5. Double-click `demarrer-basira-dehors.cmd`, scan the QR code, open it in Chrome, and install the app again. The phone then has two Basira icons: remove the old one if you always use the hotspot, also at home.

### Each time

1. Turn on the hotspot, and connect the phone to it.
2. Double-click `demarrer-basira-dehors.cmd`, then touch the Basira icon of the hotspot.

In a terminal: `uv run --project backend basira serve --hotspot`. `setup-distance` also accepts `--hotspot`.

### Outside

- **Always with a sighted helper who watches the traffic,** on a quiet pavement.
- The laptop must stay awake with its lid closed: **Panneau de configuration > Options d'alimentation > Choisir l'action qui suit la fermeture du capot > Ne rien faire**. Put it back afterwards.
- Keep the bag open and the tests short: a working laptop gets hot in a closed bag.
- On battery the AI is about twice as slow, so the alerts come later.

## 5. Test with TalkBack

1. Turn TalkBack on: **Settings > Accessibility > TalkBack**, or hold both volume keys for 3 seconds.
2. With TalkBack, one touch reads an element and a double tap activates it.
3. With the eyes closed: start, ask for the state, and stop. The button **Arrêter l'assistance**, at the bottom, stops without holding a finger.

## What the phone says

- **By itself:** people ahead under 5 m, people who come closer on any side, people and vehicles on a side under 2 m, and every danger. Each one once, then again only when it is clearly closer.
- **One touch:** what is around, the nearest first.
- **"Rien de détecté" does not mean that the way is free.** Basira misses things.

## If it does not work

| What you see | What to do |
|---|---|
| The page takes too long, or does not open | Check that both devices are on the same Wi-Fi, and that it is marked private. Windows may allow Python on public networks only: see the firewall rule below. Some boxes isolate their devices, often on a "guest" Wi-Fi. |
| "Your connection is not private" | The certificate is not installed, or the laptop has a new address. Do not continue past this page: start again at step 1. |
| "Caméra refusée" | In Chrome, touch the icon left of the address, then **Permissions**, and allow the camera. |
| "Code manquant" or "Code refusé" | Start with `--pair`, and scan the code. |
| "Basira is already running in another window" (on the laptop) | Close the other Basira window, then start again. |
| "Ordinateur introuvable" | Start Basira on the laptop, and check that both are on the same Wi-Fi. |

| "this laptop does not have the address 192.168.137.1" (on the laptop) | The hotspot is off: turn it on. If it is on, Windows uses another address: `ipconfig` shows it. Write it in `backend/config/server.yaml` (`hotspot_address`), then make the hotspot certificate again. |

**Firewall rule.** In a PowerShell opened as administrator. It opens only the port of Basira, only on private networks, only to devices of the same network:

```powershell
New-NetFirewallRule -DisplayName "Basira (Wi-Fi prive)" -Direction Inbound -Action Allow -Profile Private -Protocol TCP -LocalPort 8443 -RemoteAddress LocalSubnet -Program "C:\Program Files\Python312\python.exe"
```

The path is the one of your Python 3.12.

For the hotspot, Windows may call the network "public". This rule accepts connections only on the address of the hotspot, only from the devices connected to it:

```powershell
New-NetFirewallRule -DisplayName "Basira (point d'acces)" -Direction Inbound -Action Allow -Profile Any -Protocol TCP -LocalPort 8443 -LocalAddress 192.168.137.1 -RemoteAddress LocalSubnet -Program "C:\Program Files\Python312\python.exe"
```

## When the project is over

Remove the certificate from the phone: **Settings > Security & privacy > More security settings > Encryption & credentials > User credentials**, then choose Basira. Remove the icon, and clear the data of the site in Chrome. Then delete the `certificates` folder of the laptop, which also holds the pairing code.

Sources: [Add and remove certificates](https://support.google.com/pixelphone/answer/2844832), Google. The steps were written from this page and are not checked on every brand.
