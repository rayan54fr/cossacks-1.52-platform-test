# NOTES.md — suivi du projet (fork de rayan54fr)

À lire en premier au début de chaque nouvelle session avec Claude : Claude ne garde aucun souvenir
d'une conversation à l'autre, ce fichier est la mémoire du projet. Dernière mise à jour : 2026-11-30.

## Contexte

- Base : moteur C++ de Cossacks: Back to War 1.52 recompilé en WebAssembly
  (dépôt d'origine `MisterCoderman/cossacks-1.52-platform`, en lecture seule pour Claude).
- Ce fork : `rayan54fr/cossacks-1.52-platform-test`. C'est ici que Claude peut pousser.
- Le dépôt ne contient PAS les données du jeu (images, sons, cartes, dossier `data/`).
  Elles viennent de la version officielle (archive.org), voir « Fabriquer le jeu complet ».
- Les joueurs peuvent être sous Windows et Linux : le moteur est du WebAssembly, ce sont les
  mêmes fichiers `dmcr.*` partout. Tous les joueurs d'une partie doivent avoir le MÊME moteur,
  sinon la partie se désynchronise.

## Ce qui est fait : alliances en direct

Chat de la partie (multijoueur) :

| Commande | Effet |
|---|---|
| `/allier <joueur>` (ou `/ally`) | propose une alliance (début du nom suffisant, sans tenir compte de la casse) |
| `/accepter <joueur>` (ou `/accept`) | accepte la proposition reçue de ce joueur |
| `/rompre` (ou `/break`) | quitte son alliance actuelle |

Si deux joueurs se proposent mutuellement une alliance, elle se conclut toute seule.

Fonctionnement :
- Les changements passent par les commandes réseau synchronisées (lockstep) : codes **209**
  (proposer), **210** (accepter), **211** (rompre). Ces trois numéros sont pris. Le code 208 est
  `Getpeace` (déjà existant). Choisir un numéro libre pour toute nouvelle commande, après avoir
  vérifié dans le `switch` d'exécution de `src/MainExe/Multi.cpp`.
- Logique dans `src/MainExe/Multi.cpp` : `CmdAlly*` (envoi), `DoAlly*` (exécution), `ApplyAllyMask`.
- Chat et messages à l'écran dans `src/MainExe/Interface.cpp` : `HandleAllyChatCommand`,
  `AllyFindNation`, `AllyNotify`. L'appel est branché dans le traitement de la touche Entrée du chat,
  avant l'envoi normal du message.
- Les alliances sont stockées dans `NATIONS[i].NMask` (copiées dans `OB->NMask` de chaque unité).
  Le moteur teste « allié » avec `NMask & NMask` : **une alliance est un GROUPE**. S'allier avec un
  joueur allie aussi avec tous ses alliés. Choix volontaire de ne pas contourner cette règle.
- Hypothèse non vérifiée : `NatRefTBL[MyNation]` est bien le numéro de nation du joueur local
  (même usage que dans le code de victoire du moteur). Si une alliance touche le mauvais joueur,
  vérifier ceci en premier.

### À faire / points connus

- **Jamais testé en jeu.** Seule la compilation est vérifiée (par Emscripten, en CI). Reste à
  confirmer : que les commandes réagissent, que les alliés partagent la vision, que les unités
  alliées ne s'attaquent plus, qu'il n'y a pas de désynchronisation.
- `AllyPending` (offres en attente) est un tableau `static` dans `Multi.cpp` qui n'est pas remis à
  zéro au début d'une nouvelle partie : des offres d'une partie précédente pourraient rester dans
  la même session. Probable correctif : le remettre à zéro à l'initialisation de la partie.
- Les alliances ne sont pas enregistrées dans les sauvegardes (non vérifié).

## Compilation (GitHub Actions) — `.github/workflows/build-engine.yml`

Lancement : onglet Actions → « Build engine (WebAssembly) » → Run workflow.
- Job `build` : compile le moteur avec Emscripten (4.0.10) et publie l'artefact `cossacks-engine`
  (`dmcr.wasm`, `dmcr.js`, `dmcr.data`, `dmcr.html`). Dure environ 3 à 4 minutes. Tourne aussi à chaque
  push qui touche `src/`, `build/`, `x86/`, `tools/`, `web/`, `ai/` ou le workflow.
- Le script `build/build_dmcr.sh` ne s'arrête PAS sur les erreurs : le workflow lit lui-même son
  journal (`CC FAIL`, `undefined symbol`, `link exit`) pour échouer. Une étape affiche les erreurs
  dans le journal du job (les journaux détaillés ne sont pas téléchargeables depuis la session de Claude).

Pièges rencontrés sur Linux (les sources viennent de Windows) :
- **Casse des noms d'en-têtes** (`ddini.h` pour `Ddini.h`, `Math.h`, `CEngine/goaceng.h`).
  `tools/ci_include_shim.py` crée `build/inc_ci/` (liens vers les vrais fichiers), ajouté en dernier
  recours par `build/flags.sh` (`-idirafter`). Le dossier est généré, ne pas le commiter.
- **Deux `Bmptool.h` différents** (`MainExe/` et `IntExplorer/`). Windows prend celui d'`IntExplorer`
  pour les fichiers d'`IntExplorer`. Le même script crée `build/inc_ci_ie/`, ajouté avant
  `-I MainExe` dans la ligne de compilation d'`IntExplorer` de `build/build_dmcr.sh`.
- Ces deux ajouts ne font rien si les dossiers n'existent pas, donc sans effet sur un build Windows.
- Test de syntaxe local avec clang : il faut `-D__EMSCRIPTEN__`, sinon de fausses erreurs
  apparaissent (le code définit `GetCursorPos`, `_stat`, etc. sous `#ifdef __EMSCRIPTEN__`).

## Fabriquer le jeu complet (Windows + Linux)

Même workflow, lancement manuel avec « package » coché (par défaut). Le job `package` télécharge les
versions officielles `Cossacks152-Windows.zip` et `Cossacks152-Linux.tar.gz` depuis archive.org, remplace
leurs fichiers `dmcr.*` et publie `cossacks-game-windows` et `cossacks-game-linux` (environ 800 Mo chacun,
conservés environ 90 jours).
- Les deux versions officielles sont des applications Electron dépaquetées. Le moteur est dans
  `Cossacks152-<Windows|Linux>/resources/web/`. Un seul dossier est remplacé par version.
- Le code qui décompresse un AppImage est présent mais n'a pas servi (pas d'AppImage dans la version
  Linux officielle).
- Linux : si l'application refuse de démarrer, essayer `chmod +x` sur le lanceur, puis l'option
  `--no-sandbox` (non testé).

## Repères dans le code

- `src/MainExe/Multi.cpp` : exécution des commandes réseau synchronisées (`ExBuf`), `Getpeace`.
- `src/MainExe/Interface.cpp` : interface et chat (fichier très long).
- `src/MainExe/Nation.cpp` : nations (`NNations`). Les nations sont chargées depuis des fichiers de
  données (`NATIONS.LST`, `LoadNation(...)`) : leur ajout est en grande partie une affaire de données.
- `src/MainExe/Economy.cpp` : économie, taux de change du marché.
- `src/platform/` : couche de compatibilité Windows (`windows.h`, `crtdbg.h`, etc.).

## Contraintes de travail de Claude

- Claude ne peut pas lancer le jeu. Chaque test passe par toi : tu testes, tu décris ce que tu vois
  (messages d'erreur exacts), Claude corrige. Les désynchronisations multijoueur ne sont visibles que
  par les joueurs.
- Claude compile uniquement via GitHub Actions (pas d'installation de paquets dans sa session).
- Pour pousser : donner l'adresse du fork et connecter GitHub à Claude.

## Projets envisagés (estimation de difficulté, du plus simple au plus complexe)

1. **Commerce entre alliés** (charrettes ou bateaux de commerce). S'appuie sur les alliances. Réutiliser
   les modèles existants. Le gros du travail est l'équilibrage.
2. **Nouvelle nation, étape 1** : réutilise animations et bâtiments des autres nations, avec unités et
   statistiques différentes. Surtout des données. Il faudra fournir les fichiers de données de nations
   du dossier du jeu (petits fichiers, pas les 780 Mo).
3. **Transfert de ville** (garder, raser ou vassaliser quand la majorité des bâtiments tombent).
   Le plus difficile côté code : changement de propriétaire de nombreux objets en lockstep, règle de
   défaite à modifier, risque de désynchronisation. Pas de fonction de changement de propriétaire
   trouvée lors d'une recherche rapide : à approfondir.
4. **Nation entièrement nouvelle** : le plus lourd à cause des sprites, animations et sons.
