/** Every French word of the app. Other languages (Darija, English) will follow the same shape. */
import type { ObjectName, Zone } from "../services/protocol";

export const objectNames: Record<ObjectName, string> = {
  person: "Personne",
  bicycle: "Vélo",
  car: "Voiture",
  motorcycle: "Moto",
  bus: "Bus",
  truck: "Camion",
  stop_sign: "Panneau stop",
  crosswalk: "Passage piéton",
  stairs: "Escalier",
  pole: "Poteau",
};

export const places: Record<Zone, string> = {
  left: "à gauche",
  center: "devant",
  right: "à droite",
};

export function meters(count: number): string {
  return `${String(count)} mètre${count > 1 ? "s" : ""}`;
}

export const near = "proche";

export const spoken = {
  welcome:
    "Bonjour. Je vous signale les dangers devant vous. Je ne remplace pas votre canne. Touchez l'écran pour entendre un exemple.",
  example: "Exemple : Voiture à gauche, 4 mètres.",
  practiceStop: "Pour arrêter, gardez un doigt sur l'écran. Essayez.",
  practiceDone: "Bravo. Touchez l'écran pour démarrer.",
  camera:
    "Basira a besoin de la caméra pour voir la rue. Les images ne sont jamais enregistrées. Acceptez la demande qui va apparaître.",
  ready: "Touchez l'écran pour démarrer.",
  connecting: "Connexion.",
  active: "Assistance active.",
  nothingDetected: "Assistance active. Rien de détecté.",
  stopped: "Assistance arrêtée.",
  lost: "Connexion perdue. Assistance en pause.",
  notFound:
    "Ordinateur introuvable. Vérifiez que Basira est lancé sur l'ordinateur. Je continue à chercher.",
  tilt: "Inclinez le téléphone vers le haut.",
  dark: "Trop sombre. Détection limitée.",
  covered: "Caméra masquée.",
} as const;

export const errors = {
  cameraRefused: {
    title: "Caméra refusée",
    detail: "Demandez de l'aide pour l'autoriser dans les réglages du téléphone.",
    spoken:
      "Caméra refusée. Demandez de l'aide pour l'autoriser dans les réglages, puis touchez l'écran.",
    action: "Touchez pour réessayer",
  },
  cameraStopped: {
    title: "Caméra arrêtée",
    detail: "Une autre application l'utilise peut-être.",
    spoken: "La caméra s'est arrêtée. Assistance en pause. Touchez l'écran pour réessayer.",
    action: "Touchez pour réessayer",
  },
  noToken: {
    title: "Code manquant",
    detail: "Scannez le code affiché sur l'ordinateur.",
    spoken: "Code de connexion manquant. Scannez le code affiché sur l'ordinateur.",
    action: null,
  },
  badToken: {
    title: "Code refusé",
    detail: "Scannez le nouveau code affiché sur l'ordinateur.",
    spoken: "Code refusé. Scannez le nouveau code affiché sur l'ordinateur.",
    action: null,
  },
  busy: {
    title: "Déjà utilisé",
    detail: "Un autre téléphone utilise l'assistance.",
    spoken: "L'assistance est déjà utilisée par un autre téléphone.",
    action: "Touchez pour réessayer",
  },
  aiStopped: {
    title: "Analyse arrêtée",
    detail: "L'analyse s'est arrêtée sur l'ordinateur.",
    spoken: "L'analyse s'est arrêtée sur l'ordinateur. Assistance en pause.",
    action: "Touchez pour réessayer",
  },
  unsupported: {
    title: "Téléphone incompatible",
    detail: "Ce téléphone ne peut pas utiliser Basira.",
    spoken: "Ce téléphone ne peut pas utiliser Basira.",
    action: null,
  },
} as const;

export const screen = {
  appName: "Basira",
  ready: "Prêt",
  start: "Démarrer",
  touchAnywhere: "Touchez n'importe où",
  camera: "Caméra…",
  connecting: "Connexion…",
  activeTitle: "Assistance active",
  active: "Actif",
  holdToStop: "Maintenez pour arrêter",
  stopping: "Arrêt…",
  keepHolding: "Gardez le doigt sur l'écran",
  pausedTitle: "En pause",
  paused: "Pause",
  lost: "Connexion perdue",
  notFound: "Ordinateur introuvable",
  retrying: "Je réessaie",
  problem: "Problème",
  settings: "Réglages",
  back: "Retour",
  voiceSpeed: "Vitesse de la voix",
  slow: "Lente",
  normal: "Normale",
  fast: "Rapide",
  vibration: "Vibration",
  replayWelcome: "Réécouter l'accueil",
  welcomeTitle: "Bonjour.",
  welcomeText: "Je vous signale les dangers devant vous.",
  notACane: "Je ne remplace pas votre canne.",
  hearExample: "Touchez l'écran pour entendre un exemple",
  practiceHold: "Gardez un doigt sur l'écran pour vous entraîner à arrêter",
} as const;
