# Déployer DocuQA sur un VPS Ubuntu

Procédure générique, **pas encore exécutée sur un vrai serveur**. Les fichiers de production ont été
testés en local ; les commandes propres à Ubuntu (sections 1 à 5 et 7) restent à confirmer sur le VPS.

Hypothèses : Ubuntu 22.04, 24.04 ou 26.04 · 2 Go de RAM · au moins 15 Go de disque libre · pas de
nom de domaine.

## Valeurs à remplacer

| Valeur | Signification |
|---|---|
| `<IP_VPS>` | adresse IPv4 du serveur |
| `<UTILISATEUR_INITIAL>` | compte fourni par l'hébergeur (`root`, ou `ubuntu` chez certains) |
| `<UTILISATEUR>` | le compte que vous allez créer (ex. un prénom, en minuscules) |
| `<DOMAINE>` | nom public du site (section 5) |
| `<URL_DU_DEPOT>` | adresse HTTPS de votre dépôt public |

Chaque bloc précise où le lancer : **PC** (PowerShell Windows) ou **VPS** (terminal SSH, bash).

## Avant de commencer (PC)

Le dépôt est public : vérifiez qu'aucun secret n'y figure.

```powershell
git ls-files | Select-String -Pattern "\.env|\.sql|\.pem|id_ed25519"
```
*Liste les fichiers suivis qui ressemblent à des secrets.* **Vous devez voir** uniquement
`.env.example` et `.env.prod.example`, plus les fichiers `backend/sql/*.sql`.

---

## 1. Première connexion, utilisateur et clé SSH

> **Clé SSH** : une paire de fichiers. La clé *publique* est posée sur le serveur, la clé *privée*
> reste sur votre PC et ne se partage jamais. Elle remplace le mot de passe et ne se devine pas.

**PC**
```powershell
ssh <UTILISATEUR_INITIAL>@<IP_VPS>
```
*Ouvre un terminal sur le serveur.* **Vous devez voir** une question sur l'empreinte (répondez `yes`),
puis la demande du mot de passe reçu par e-mail (rien ne s'affiche pendant la saisie). Certains
hébergeurs imposent d'en changer à la première connexion.

**VPS**
```bash
sudo apt update && sudo apt upgrade -y
```
*Met le système à jour.* **Vous devez voir** une liste de paquets, sans ligne `E:` à la fin.

```bash
sudo adduser <UTILISATEUR>
sudo usermod -aG sudo <UTILISATEUR>
```
*Crée votre compte, puis l'autorise à administrer via `sudo`.* **Vous devez voir** la demande d'un
mot de passe (choisissez-en un long, il servira à `sudo`) ; la seconde commande n'affiche rien.

```bash
exit
```

**PC**
```powershell
ssh-keygen -t ed25519 -f "$env:USERPROFILE\.ssh\docuqa_ed25519" -C "docuqa"
```
*Génère la paire de clés.* **Vous devez voir** la demande d'une phrase secrète (recommandée), puis un
dessin « randomart ».

```powershell
scp "$env:USERPROFILE\.ssh\docuqa_ed25519.pub" <UTILISATEUR>@<IP_VPS>:/tmp/docuqa.pub
```
*Copie la clé **publique** (`.pub`) sur le serveur.* **Vous devez voir** `100%` après le mot de passe.

```powershell
ssh <UTILISATEUR>@<IP_VPS> "mkdir -p ~/.ssh && chmod 700 ~/.ssh && tr -d '\r' < /tmp/docuqa.pub >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys && rm /tmp/docuqa.pub"
```
*Autorise cette clé pour votre compte.* **Vous devez voir** la demande du mot de passe, puis rien.

```powershell
ssh -i "$env:USERPROFILE\.ssh\docuqa_ed25519" <UTILISATEUR>@<IP_VPS>
```
*Teste la connexion par clé.* **Vous devez voir** la demande de la *phrase secrète de la clé* (pas du
mot de passe du serveur), puis l'invite `<UTILISATEUR>@...`.

**VPS**
```bash
sudo whoami
```
*Vérifie les droits d'administration.* **Vous devez voir** `root`.

> **Ne passez pas à la section 2 si l'une de ces deux vérifications échoue.**

## 2. Couper la connexion root et par mot de passe

> Les robots essaient des mots de passe en permanence. Sans connexion par mot de passe, ces essais ne
> peuvent plus réussir.

**Gardez la session actuelle ouverte jusqu'à la fin de cette section** : c'est votre filet de sécurité.

**VPS**
```bash
sudo tee /etc/ssh/sshd_config.d/00-docuqa.conf >/dev/null <<'EOF'
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
EOF
```
*Écrit les nouvelles règles SSH ; le préfixe `00-` les fait passer avant celles de l'hébergeur.*
**Vous devez voir** rien.

```bash
sudo sshd -t && echo "configuration valide"
sudo sshd -T | grep -E "^(permitrootlogin|passwordauthentication|kbdinteractiveauthentication) "
```
*Vérifie la syntaxe, puis affiche les réglages réellement appliqués.* **Vous devez voir**
`configuration valide` et trois lignes finissant par `no`.

```bash
sudo systemctl restart ssh
```
*Applique les règles.* **Vous devez voir** rien ; votre session reste ouverte.

**PC, dans une NOUVELLE fenêtre**
```powershell
ssh -i "$env:USERPROFILE\.ssh\docuqa_ed25519" <UTILISATEUR>@<IP_VPS>
```
**Vous devez voir** la connexion réussir.

```powershell
ssh -o PubkeyAuthentication=no <UTILISATEUR>@<IP_VPS>
```
*Simule un attaquant sans clé.* **Vous devez voir** `Permission denied (publickey).`

**En cas d'échec** : dans la session restée ouverte, `sudo rm /etc/ssh/sshd_config.d/00-docuqa.conf`
puis `sudo systemctl restart ssh`. En dernier recours, la console KVM ou le mode secours de
l'hébergeur permet de revenir.

Facultatif, pour taper simplement `ssh docuqa` (**PC**) :
```powershell
Add-Content "$env:USERPROFILE\.ssh\config" "`nHost docuqa`n  HostName <IP_VPS>`n  User <UTILISATEUR>`n  IdentityFile ~/.ssh/docuqa_ed25519" -Encoding ascii
```

## 3. Pare-feu, fail2ban et mises à jour automatiques

> **Pare-feu** : il refuse toute connexion entrante, sauf sur les ports autorisés. Ici 22 (SSH),
> 80 (HTTP, redirigé vers HTTPS) et 443 (HTTPS).

**VPS**
```bash
sudo apt install -y ufw
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
```
*Prépare les règles, SSH compris, avant d'activer.* **Vous devez voir** `Rules updated` après chaque
`allow`.

```bash
sudo ufw enable
sudo ufw status verbose
```
*Active le pare-feu (répondez `y`).* **Vous devez voir** `Status: active`, `deny (incoming)` et
seulement 22, 80 et 443.

> **Attention :** Docker publie ses ports en contournant ufw. La protection de la base vient donc de
> `docker-compose.prod.yml`, qui ne publie **que** les ports de Caddy. N'ajoutez jamais de `ports:`
> à un autre service.

> **fail2ban** : bannit temporairement les adresses qui multiplient les échecs de connexion.

```bash
sudo apt install -y fail2ban python3-systemd
sudo tee /etc/fail2ban/jail.d/docuqa.local >/dev/null <<'EOF'
[sshd]
enabled = true
backend = systemd
maxretry = 5
findtime = 10m
bantime = 1h
EOF
sudo systemctl enable fail2ban && sudo systemctl restart fail2ban
sudo fail2ban-client status sshd
```
*Installe et active la surveillance de SSH.* **Vous devez voir** `Status for the jail: sshd`. Si la
dernière commande échoue juste après le redémarrage, relancez-la quelques secondes plus tard.

> **unattended-upgrades** : installe seul les correctifs de sécurité.

```bash
sudo apt install -y unattended-upgrades
sudo tee /etc/apt/apt.conf.d/20auto-upgrades >/dev/null <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
EOF
sudo unattended-upgrade --dry-run && echo "mises à jour automatiques prêtes"
```
**Vous devez voir** `mises à jour automatiques prêtes`.

```bash
[ -f /var/run/reboot-required ] && echo "REDÉMARRAGE NÉCESSAIRE" || echo "pas de redémarrage requis"
```
S'il est nécessaire : `sudo reboot`, attendez une minute, reconnectez-vous.

## 4. Mémoire d'échange (swap)

> **Swap** : un fichier du disque utilisé quand la RAM est pleine. Lent, mais il évite que la
> compilation du front soit tuée faute de mémoire.

**VPS**
```bash
swapon --show
```
*Montre le swap existant.* Si une ligne d'au moins 2 Go apparaît, passez à la section 5.

```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
echo 'vm.swappiness=10' | sudo tee /etc/sysctl.d/99-docuqa.conf
sudo sysctl --system >/dev/null
free -h
```
*Crée 2 Go de swap, le conserve après redémarrage et ne s'en sert qu'en cas de besoin.* **Vous devez
voir** une ligne `Swap:` d'environ `2.0Gi`.

## 5. Docker, nom du site et lancement

### 5.1 Installer Docker (VPS)

```bash
sudo apt remove -y docker.io docker-compose docker-compose-v2 docker-doc podman-docker containerd runc 2>/dev/null; true
sudo apt update
sudo apt install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker <UTILISATEUR>
exit
```
*Installe Docker depuis son dépôt officiel et vous autorise à l'utiliser.* **Vous devez voir** une
installation sans ligne `E:`. Le groupe `docker` équivaut à un accès administrateur : n'y ajoutez
personne d'autre.

Reconnectez-vous, puis :
```bash
docker run --rm hello-world
docker compose version
```
**Vous devez voir** `Hello from Docker!` et un numéro de version.

### 5.2 Choisir le nom du site

> HTTPS exige un **nom** : le certificat est délivré pour un nom, que Caddy prouve contrôler en
> répondant sur les ports 80 et 443.

| Solution | `<DOMAINE>` | Pour | Limites |
|---|---|---|---|
| **sslip.io** (proposé pour démarrer) | `<IP_VPS avec des tirets>.sslip.io`, ex. `203-0-113-10.sslip.io` | aucun compte, aucune configuration | l'IP se lit dans l'adresse ; dépend d'un service tiers ; absent de la *Public Suffix List*, donc le quota de certificats Let's Encrypt est partagé entre ses utilisateurs |
| **DuckDNS** | `<nom>.duckdns.org` | gratuit, nom lisible ; présent dans la *Public Suffix List*, donc quota propre à votre sous-domaine | compte à créer ; dépend du service ; le jeton est un secret |
| **Nom de domaine acheté** | `exemple.fr` | le plus crédible pour un portfolio, indépendant | quelques euros par an |

- **sslip.io** : rien à configurer.
- **DuckDNS** : sur duckdns.org, créez un sous-domaine et saisissez `<IP_VPS>` comme adresse.
- **Domaine acheté** : chez le registraire, créez un enregistrement `A` vers `<IP_VPS>`.

Vérifiez (**PC**) :
```powershell
Resolve-DnsName <DOMAINE> -Type A
```
**Vous devez voir** `<IP_VPS>` dans la colonne `IPAddress`.

### 5.3 Récupérer le code et créer le `.env` (VPS)

```bash
git clone <URL_DU_DEPOT> ~/docuqa
cd ~/docuqa
cp .env.prod.example .env
chmod 600 .env
```
*Télécharge le projet et crée le fichier de secrets, lisible par vous seul.* **Vous devez voir** les
lignes du clonage, puis rien.

```bash
openssl rand -hex 24
openssl rand -hex 12
```
*Génère le mot de passe de la base, puis le code d'accès.* **Vous devez voir** deux chaînes
aléatoires. Notez le code d'accès dans un gestionnaire de mots de passe.

```bash
nano .env
```
Remplissez `DOMAIN`, `POSTGRES_PASSWORD`, `ACCESS_CODE`, `GOOGLE_API_KEY` et `GROQ_API_KEY`. Mettez
aussi une valeur aléatoire (`openssl rand -hex 24`) dans `IP_HASH_SECRET`.
Enregistrez avec `Ctrl+O`, `Entrée`, puis quittez avec `Ctrl+X`.

```bash
ls -l .env
docker compose -f docker-compose.prod.yml config --quiet && echo "configuration valide"
```
**Vous devez voir** `-rw-------` et `configuration valide`.

### 5.4 Lancer

```bash
docker compose -f docker-compose.prod.yml up -d --build
```
*Construit les images et démarre les quatre services (5 à 15 minutes la première fois).* **Vous devez
voir** les conteneurs `Started` ou `Healthy`.

```bash
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs caddy | grep -iE "certificate obtained|error" | tail -5
```
**Vous devez voir** quatre services `healthy` (après une minute) et une ligne
`certificate obtained successfully`.

Si le certificat échoue, ne relancez pas en boucle : Let's Encrypt bloque après 5 échecs par heure.
Vérifiez d'abord le DNS et les ports 80 et 443.

## 6. Charger les démos et vérifier

**VPS**
```bash
docker compose -f docker-compose.prod.yml exec backend python -m scripts.seed
```
*Crée les deux collections et ingère les documents fictifs.* **Vous devez voir**
`Total : 10 documents, 31 chunks`, tous `ready`.

### Critères d'acceptation

**PC**
```powershell
Invoke-RestMethod https://<DOMAINE>/api/health
```
**Vous devez voir** `status ok` et `db ok`.

```powershell
curl.exe -s -o NUL -w "%{http_code}`n" https://<DOMAINE>/api/collections
```
*Appel sans code d'accès.* **Vous devez voir** `401`.

```powershell
foreach ($p in 22, 80, 443, 3000, 5432, 8000) { "$p : " + (Test-NetConnection <IP_VPS> -Port $p -InformationLevel Quiet -WarningAction SilentlyContinue) }
```
*Teste les ports depuis l'extérieur.* **Vous devez voir** `True` pour 22, 80 et 443, `False` pour
3000, 5432 et 8000.

```powershell
1..11 | ForEach-Object { curl.exe -s -o NUL -w "%{http_code} " -H "X-Access-Code: <CODE_D_ACCES>" -H "Content-Type: application/json" --data-binary '{\"question\":\"q\"}' https://<DOMAINE>/api/collections/inexistante/chat }
```
*Dépasse la limite de 10 requêtes par minute, sans consommer de quota LLM.* **Vous devez voir** dix
`404` puis `429`. Attendez une minute avant de tester le chat.

**Navigateur**, sur `https://<DOMAINE>` : cadenas sans avertissement ; code d'accès ; une question
dont la réponse s'écrit progressivement ; clic sur une citation ; ajout puis suppression d'un petit
document `.txt`.

## 7. Sauvegardes

**VPS**
```bash
cd ~/docuqa
bash deploy/backup.sh
```
*Crée une sauvegarde compressée dans `~/backups` et ne garde que les 7 plus récentes.* **Vous devez
voir** `sauvegarde : /home/<UTILISATEUR>/backups/docuqa-....sql.gz`.

```bash
(crontab -l 2>/dev/null; echo '0 3 * * * /usr/bin/bash /home/<UTILISATEUR>/docuqa/deploy/backup.sh >> /home/<UTILISATEUR>/backups/backup.log 2>&1') | crontab -
crontab -l
```
*Programme la sauvegarde chaque nuit à 3 h (heure du serveur).* **Vous devez voir** la ligne ajoutée
**une seule fois**. Le lendemain, `cat ~/backups/backup.log` doit montrer une nouvelle sauvegarde.

### Restaurer

```bash
ls -lh ~/backups
bash deploy/restore.sh ~/backups/docuqa-AAAAMMJJ-HHMMSS.sql.gz
```
*Charge la sauvegarde dans une base à part, puis remplace la base en place (quelques secondes
d'interruption).* Tapez `oui`. **Vous devez voir** `Restauration terminée.` En cas d'erreur de
chargement, la base en place n'est pas modifiée.

**Faites une restauration d'essai** juste après la première sauvegarde : ajoutez un document,
restaurez, vérifiez qu'il a disparu.

### Copier une sauvegarde hors du serveur (PC)

```powershell
scp -i "$env:USERPROFILE\.ssh\docuqa_ed25519" "<UTILISATEUR>@<IP_VPS>:backups/docuqa-AAAAMMJJ-HHMMSS.sql.gz" "$env:USERPROFILE\Documents\"
```
Une sauvegarde restée sur le serveur disparaît avec lui. Elle contient aussi les espaces personnels des
visiteurs : conservez-la en lieu sûr, et pas plus longtemps que nécessaire.

## 8. Mise à jour et diagnostic

### Mettre à jour (VPS)

```bash
cd ~/docuqa
bash deploy/backup.sh
git pull
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml ps
docker image prune -f
```
*Sauvegarde, récupère le code, reconstruit, vérifie, puis supprime les anciennes images.* **Vous
devez voir** quatre services `healthy`. Si `.env.prod.example` a changé, reportez les nouvelles
variables dans `.env`.

Après une modification du `.env` seul : `docker compose -f docker-compose.prod.yml up -d`.
Après une modification du `Caddyfile` seul :
`docker compose -f docker-compose.prod.yml restart caddy`.

### Diagnostiquer (VPS)

| Commande | Ce qu'elle montre | Normal |
|---|---|---|
| `docker compose -f docker-compose.prod.yml ps` | état des services | quatre `healthy` |
| `docker compose -f docker-compose.prod.yml logs --tail 100 backend` | journal de l'API | pas de `ERROR` répété |
| `docker compose -f docker-compose.prod.yml logs --tail 50 caddy` | HTTPS et proxy | pas d'erreur de certificat |
| `docker stats --no-stream` | mémoire par conteneur | sous les limites |
| `free -h` | mémoire et swap | swap peu utilisé |
| `df -h /` | espace disque | moins de 85 % |
| `docker system df` | place prise par Docker | `docker builder prune -f` libère le cache de build |
| `sudo ss -tlnp` | ports à l'écoute | 22, 80, 443 accessibles de l'extérieur |
| `sudo fail2ban-client status sshd` | adresses bannies | liste éventuelle |
| `docker compose -f docker-compose.prod.yml exec db psql -U docuqa -c "SELECT operation, provider, success, count(*) FROM llm_calls WHERE created_at > now() - interval '1 day' GROUP BY 1,2,3"` | appels LLM sur 24 h | surtout des succès |

### Problèmes courants

| Symptôme | Cause probable | Action |
|---|---|---|
| Build interrompu, `Killed` | mémoire insuffisante | vérifier le swap (section 4) |
| Certificat absent | DNS faux ou port 80 fermé | `Resolve-DnsName`, `sudo ufw status` |
| `backend` reste `unhealthy` | `.env` incomplet ou base injoignable | `logs backend` |
| Mot de passe de base refusé après changement | Postgres ne le lit qu'à la création du volume | remettre l'ancien mot de passe |
| « Code d'accès invalide » | `.env` modifié sans redémarrage | `up -d` |
| « Trop de requêtes » | limite par adresse atteinte | attendre (les compteurs repartent de zéro au redémarrage du backend) |
| « Service d'IA indisponible » | quota gratuit épuisé | attendre ; voir `llm_calls` |

> Ne lancez jamais `docker compose ... down -v` : l'option `-v` **efface la base et les certificats**.
