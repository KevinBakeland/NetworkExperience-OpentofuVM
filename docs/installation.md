# Installatiehandleiding

## 1. Doel en uitgangspunten

Deze handleiding zet dezelfde beheeromgeving op vanaf een lege **Debian 12-VM**. Er is daarnaast een afzonderlijke Proxmox VE-server nodig waarop de te beheren VM's draaien. Gebruik alleen een door de beheerder toegestane labomgeving.

| Systeem | Verantwoordelijkheid |
|---|---|
| Proxmox-host | VM-hardware, virtuele disks, ISO's, Cloud Images en snippets |
| Debian-beheer-VM | WebUI, lokale state, secrets, Docker/OpenTofu en systemd |
| GitHub | Gewenste VM-configuratie en versiebeheer |
| Guest-VM | OS, Cloud-init, eventueel desktopsoftware |

De meegeleverde services en scripts verwachten de gebruiker `student` en paden onder `/home/student`. Maak op Debian een gewone gebruiker met die naam en sudo-rechten tijdens de installatie. Gebruik je een andere naam, pas **alle** hardgecodeerde paden en User/Group/sudoers-regels consistent aan. Voer de meeste beheer-VM-commando's als die gewone gebruiker uit, alleen de expliciete sudo-commando's als root.

### Voorbeeldwaarden

Vervang de volgende waarden door jouw eigen gegevens. Dit zijn geen echte secrets.

- `PVE_HOST`: Proxmox-hostnaam of IP-adres (bij HTTPS moet het certificaat met deze naam overeenkomen).
- `BEHEER_IP`: IP-adres van de Debian-beheer-VM.
- `JOUW_OWNER/JOUW_REPO`: eigen private GitHub-repository.
- `local`: Proxmox directory-storage voor import, ISO's en snippets.
- `local-lvm`: opslag voor VM-disks. Andere geschikte opslag kan worden gekozen in de WebUI.
- `vmbr0`: voorbeeldnetwerkbridge; gebruik de door de beheerder toegestane bridge.

> **Nieuwe installatie versus herstel:** gebruik voor een nieuw lab een lege `vms.json` en nieuwe state. Gebruik bij herstel van een bestaande infrastructuur de oude state, secrets en de juiste Git-revisie; zie [recovery.md](recovery.md). Laat nooit twee beheerdersystemen onafhankelijk dezelfde VM's beheren.

## 2. Debian en Docker voorbereiden (beheer-VM)

Installeer Debian 12 met netwerktoegang tot GitHub, de Docker-registry en Proxmox (HTTPS 8006), en SSH-toegang voor beheer. Gebruik voor een klein lab bijvoorbeeld 2 vCPU's, 2–4 GB RAM en voldoende schijfruimte; de gast-VM's verbruiken resources op de Proxmox-host.

```bash
sudo apt update
sudo apt install -y git curl ca-certificates openssh-client openssh-server \
    python3 python3-venv python3-pip sudo util-linux
sudo systemctl enable --now ssh
```

Voor een nieuwe Docker-installatie gebruik je de officiële apt-repository. Als Docker al is geïnstalleerd, controleer eerst de bestaande installatie; vervang die niet blind op een actieve server.

```bash
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/debian/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF_DOCKER
Types: deb
URIs: https://download.docker.com/linux/debian
Suites: $(. /etc/os-release && echo "$VERSION_CODENAME")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF_DOCKER

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io \
    docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker version
sudo docker compose version
```

**Waarom Docker?** De Dockerfile combineert een OpenTofu-binary met Debian, Git, curl, CA-certificaten en SSH-tools. Compose start een container die in de achtergrond blijft draaien. Met `docker exec opentofu tofu ...` voeren we commando's in dezelfde omgeving uit. Er is geen Terraform Cloud-agent nodig. We voegen de gebruiker niet aan de Docker-groep toe; die groep is in de praktijk root-equivalent.

Bron: [Docker Engine op Debian](https://docs.docker.com/engine/install/debian/).

## 3. GitHub-repository en deploy key

Maak voor jouw omgeving een **eigen private kopie** van de projectrepository met de bronbestanden en een lege `vms.json` (bijvoorbeeld via GitHub of door een clone naar een eigen lege repo te pushen). De oorspronkelijke projectrepository is niet automatisch jouw nieuwe actieve lab. Kies branch `main`.

Maak op GitHub een fine-grained Personal Access Token (PAT) voor de actieve repository: **Contents: Read and write**. Kies een beperkte geldigheidsduur. Dit is voor de WebUI; het wordt lokaal opgeslagen, niet in Git. Om de eerste clone via HTTPS te doen kun je dezelfde geautoriseerde token gebruiken, maar zet het token niet in de URL of het commando.

```bash
mkdir -p ~/opentofu
git -c credential.helper= clone \
  https://github.com/JOUW_OWNER/JOUW_REPO.git \
  ~/opentofu/workspace
cd ~/opentofu/workspace
git status
cat vms.json
```

Voor een verse installatie moet de laatste uitvoer `{}` zijn. Stop als er bestaande VM-configuraties in staan: neem niet blind de infrastructuur van een ander lab over.

### Automatische Git-synchronisatie zonder interactief wachtwoord

```bash
mkdir -p ~/.ssh
chmod 700 ~/.ssh
ssh-keygen -t ed25519 -f ~/.ssh/opentofu_deploy \
  -C "opentofu-deploy" -N ''
chmod 600 ~/.ssh/opentofu_deploy
chmod 644 ~/.ssh/opentofu_deploy.pub
cat ~/.ssh/opentofu_deploy.pub
```

Gebruik een nieuw sleutelbestand; overschrijf geen bestaande sleutel. De onversleutelde private deploy key is bewust beperkt tot lezen van één repository en moet privé blijven. Voeg **alleen de publieke sleutel** toe via repository **Settings → Deploy keys → Add deploy key**. Laat *Allow write access* uitgeschakeld.

De labomgeving gebruikte SSH op poort 443 omdat poort 22 naar GitHub soms niet bereikbaar was. Test vóór automatische synchronisatie:

```bash
ssh -T -p 443 -i ~/.ssh/opentofu_deploy \
  -o IdentitiesOnly=yes git@ssh.github.com
```

Bij de eerste verbinding: vergelijk de hostkey met [GitHub's officiële fingerprints](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints) voordat je die accepteert. GitHub geeft bij succesvolle authenticatie zonder shell doorgaans exitcode 1; lees de melding.

```bash
cd ~/opentofu/workspace
git remote set-url origin ssh://git@ssh.github.com:443/JOUW_OWNER/JOUW_REPO.git
git config core.sshCommand "ssh -i /home/student/.ssh/opentofu_deploy -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=10 -o ServerAliveInterval=5 -o ServerAliveCountMax=2"
git pull --ff-only origin main
```

De SSH-deploy key leest Git; de PAT schrijft via de GitHub REST API. Dit zijn twee verschillende aanmeldmethoden. BatchMode en time-outs voorkomen dat een achtergrondservice onbeperkt op invoer wacht. Als poort 22 wel bereikbaar is, kan de gebruikelijke `git@github.com:OWNER/REPO.git` remote ook gebruikt worden met een geverifieerde hostkey. Zie [deploy keys](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys) en [SSH over poort 443](https://docs.github.com/en/authentication/troubleshooting-ssh/using-ssh-over-the-https-port).

## 4. Proxmox voorbereiden (op de Proxmox-host, niet in Debian)

### Opslag en Cloud Image

Open in Proxmox **Datacenter → Storage → local → Edit**. Zorg dat voor de directory-storage de contenttypes **ISO image**, **Import** en **Snippets** toegestaan zijn, en behoud bestaande contenttypes. De projectconfiguratie verwacht voor snippets specifiek storage-ID `local`. Pas alle referenties in `main.tf` aan als die opslag anders heet.

Gebruik de officiële [Debian Cloud Images](https://cloud.debian.org/images/cloud/bookworm/latest/) en controleer de bijbehorende checksums en handtekening volgens Debian. Plaats de AMD64 genericcloud-image onder het exact verwachte volume-ID:

```text
local:import/debian-12-genericcloud-amd64.qcow2
```

Voor de standaard `local` directory-storage is de locatie `/var/lib/vz/import/`. Upload via de toegestane Proxmox-werkstroom of kopieer het geverifieerde QCOW2-bestand als beheerder. ISO's staan bij dezelfde standaardstorage onder `/var/lib/vz/template/iso/`. Controleer op de host:

```bash
pvesm status
pvesm list local
```

**Waarom import en ISO apart?** Een QCOW2 Cloud Image is een vooraf geïnstalleerde virtuele harde schijf. OpenTofu kopieert de inhoud naar een nieuwe disk. Een ISO is een installatiemedium op een virtuele cd-rom; de gebruiker doorloopt de installer. Onze WebUI filtert op `import/*.qcow2` en `iso/*.iso`.

De automatische desktopinstallatie is momenteel alleen toegestaan voor het hierboven genoemde Debian 12-image-ID, met Cloud-init ingeschakeld. Andere QCOW2-images kunnen als gewone bronimage worden gebruikt, maar Cloud-init moet daarin daadwerkelijk aanwezig en geconfigureerd zijn.

### Snippets installeren

De YAML-snippets zijn geen programma's voor de Debian-beheer-VM. Proxmox moet de bestanden kunnen lezen, omdat het ze bij boot als vendor-data aan de guest levert. Bijvoorbeeld `local:snippets/desktop-xfce.yaml` verwijst naar de opslag van **Proxmox**, niet naar de Git-map of de Docker-container. Zonder het bestand kan de VM-configuratie of Cloud-init-generatie mislukken.

Vanaf de Debian-beheer-VM, vervang PVE_HOST:

```bash
cd ~/opentofu/workspace
ssh root@PVE_HOST 'mkdir -p /root/networkexperience-snippets'
scp deployment/proxmox/snippets/*.yaml \
  root@PVE_HOST:/root/networkexperience-snippets/
```

Op de **Proxmox-host** (geautoriseerde beheerder), controleer eerst op conflicten. Dit blok overschrijft geen bestaande afwijkende snippets:

```bash
(
  set -e
  mkdir -p /var/lib/vz/snippets
  for f in /root/networkexperience-snippets/*.yaml; do
      target="/var/lib/vz/snippets/$(basename "$f")"
      if [ -e "$target" ] && ! cmp -s "$f" "$target"; then
          echo "Afwijkend bestaand bestand: $target"
          exit 1
      fi
  done
  for f in /root/networkexperience-snippets/*.yaml; do
      target="/var/lib/vz/snippets/$(basename "$f")"
      if [ ! -e "$target" ]; then
          install -o root -g root -m 0600 "$f" "$target"
      fi
  done
)
pvesm list local --content snippets
```

Controleer bij conflicten de bestanden met de beheerder; overschrijf niet zomaar bestanden van een ander project. De snippets bevatten geen VM-wachtwoorden, maar uitsluitend Cloud-init-instructies:

- `ssh-password.yaml` schakelt SSH-wachtwoordauthenticatie in.
- `desktop-xfce.yaml`, `desktop-gnome.yaml`, `desktop-kde.yaml` en `desktop-cinnamon.yaml` installeren desktopsoftware.
- De varianten met `-ssh-password` combineren beide functies. Eén vendor-data-bestand kan per VM geselecteerd worden; daarom bestaan er twee varianten per desktop.

Bij een cluster moeten de bestanden op iedere doelnode bereikbaar zijn. De huidige opzet uploadt snippets bewust handmatig; upload via de provider zou extra SSH-toegang tot Proxmox vereisen. Zie [Proxmox Cloud-init](https://pve.proxmox.com/wiki/Cloud-Init_Support) en [Cloud-init packages](https://docs.cloud-init.io/en/latest/reference/modules.html).

### Seriële poort

Debian/Ubuntu-cloud-images kunnen bij de eerste boot na het vergroten van hun disk een kernel panic krijgen wanneer een seriële poort ontbreekt. Dit probleem werd in onze labomgeving opgelost door `serial_device { device = "socket" }` toe te voegen. Het dynamische blok in `main.tf` doet dit bij Cloud Images. Het gewone grafische scherm blijft behouden. Zie [BPG Known Issues](https://www.bpg.sh/docs/guides/known-issues/).

## 5. Proxmox-accounts, rechten en TLS

Maak via Proxmox **Datacenter → Permissions** accounts/rollen aan met de beheerder. Deze installatie gebruikt twee verschillende authentications:

1. **OpenTofu-provider:** username (inclusief realm) en password. Gebruik een toegewijde serviceaccount met rechten voor de beheerde VM's (aanmaken, wijzigen, verwijderen en poweracties), toegang tot de gekozen storages (import en diskmogelijkheden) en netwerk/bridge. Gebruik alleen labresources waarvoor de beheerder toestemming geeft.
2. **WebUI:** afzonderlijke API-token-ID en token-secret. Geef alleen inventaris-/auditrechten voor nodes, VM's, storages en netwerken, en `VM.PowerMgmt` voor de VMs die de WebUI mag bedienen. Bij privilege separation moet de gebruiker én de token de benodigde rechten hebben.

Een gebruikelijke start voor een geïsoleerd lab is de auditrol op de noodzakelijke resources, VM-beheerrechten voor het provideraccount binnen het toegestane VM-bereik en passende datastore- en netwerkrechten. Gebruik bij voorkeur een specifieke rol en lab-pool/VM-ACL's; de actuele benodigde privileges hangen af van de Proxmox-versie, de storage en de netwerkconfiguratie. Controleer met de beheerder de [API Viewer](https://pve.proxmox.com/pve-docs/api-viewer/index.html) en de [providerdocumentatie](https://registry.terraform.io/providers/bpg/proxmox/latest/docs). Ken geen clusterbrede Administrator-rechten toe als work-around voor een 403. De huidige installatie heeft geen eigen beheerrol-sjabloon getest; voer de read-only API-test en het testplan uit voordat je de timer activeert.

Voor de token: **Datacenter → Permissions → API Tokens → Add**. Kies een eigen tokennaam, een passend account en privilege separation. Bewaar het eenmalig getoonde secret in een beveiligde locatie. De ID ziet er uit als `webui@pve!webui` (voorbeeld); het secret is een afzonderlijke waarde.

### CA-certificaat op de Debian-beheer-VM

De WebUI gebruikt `requests` met `proxmox-ca.pem` als CA-bundle. Gebruik bij de standaard Proxmox-CA het publieke cluster-CA-certificaat (of de passende CA-keten bij een eigen certificaat):

```bash
mkdir -p ~/terraform-webui
scp root@PVE_HOST:/etc/pve/pve-root-ca.pem \
    ~/terraform-webui/proxmox-ca.pem
chmod 644 ~/terraform-webui/proxmox-ca.pem
```

Haal het op via een vertrouwde, geverifieerde beheertoegang. Kopieer **nooit** `pve-root-ca.key` of een andere private sleutel. De CA is omgeving-specifiek en is daarom geen onderdeel van de Git-repository. Test de verbinding met de hostnaam die werkelijk op het certificaat staat:

```bash
curl --cacert ~/terraform-webui/proxmox-ca.pem \
    https://PVE_HOST:8006/api2/json/version
```

Een HTTP-authenticatiefout kan zonder token normaal zijn; een certificaatfout niet. Gebruik geen `-k` als oplossing. Zie [Proxmox certificaatbeheer](https://pve.proxmox.com/pve-docs/pve-admin-guide.html#sysadmin_certificate_management).

### TLS-verificatie voor OpenTofu

Kopieer het vertrouwde Proxmox CA-certificaat naar de OpenTofu-map:

```bash
mkdir -p ~/opentofu/certs
cp ~/terraform-webui/proxmox-ca.pem ~/opentofu/certs/proxmox-ca.crt
chmod 644 ~/opentofu/certs/proxmox-ca.crt
```

Docker Compose koppelt het certificaat als read-only volume aan de container.
Bij iedere containerstart wordt `update-ca-certificates` uitgevoerd.

OpenTofu gebruikt `insecure = false` in `provider.tf`.
Hierdoor wordt het TLS-certificaat van Proxmox gecontroleerd.

Het gebruikte IP-adres of de hostnaam moet overeenkomen met het servercertificaat.
Het CA-certificaat is omgevingsspecifiek en wordt niet naar GitHub geüpload.

## 6. OpenTofu op de Debian-beheer-VM installeren

```bash
cd ~/opentofu/workspace
install -m 0644 deployment/opentofu/Dockerfile ~/opentofu/Dockerfile
install -m 0644 deployment/opentofu/compose.yaml ~/opentofu/compose.yaml
install -m 0755 deployment/opentofu/sync.sh ~/opentofu/sync.sh
install -d -m 0700 ~/opentofu/secrets ~/opentofu/secrets/vm-passwords \
    ~/opentofu/state
install -m 0600 deployment/opentofu/terraform.tfvars.example \
    ~/opentofu/secrets/terraform.tfvars
nano ~/opentofu/secrets/terraform.tfvars
```

Vul de eigen waarden in, niet de placeholders hieronder. Het endpoint bevat de basis-URL zonder `/api2/json`.

```hcl
proxmox_endpoint  = "https://PVE_HOST:8006/"
proxmox_username  = "automation@pve"
proxmox_password  = "JOUW_PROXMOX_ACCOUNTWACHTWOORD"
proxmox_api_token = ""
vm_password      = "JOUW_STANDAARD_GUESTWACHTWOORD"
```

`proxmox_api_token` is nog als verplichte string gedeclareerd maar in de huidige providerconfiguratie niet gebruikt. Laat deze leeg. `vm_password` is het standaard guest-wachtwoord, niet dat van de Proxmox-gebruiker. Gebruik unieke sterke waarden. Bewaar het bestand op modus 600.

```bash
chmod 600 ~/opentofu/secrets/terraform.tfvars
cd ~/opentofu
sudo docker compose up -d --build
sudo docker exec opentofu tofu version
sudo docker exec opentofu tofu init -input=false
sudo docker exec opentofu tofu validate
```

**Waarom deze volumes?** Compose koppelt `~/opentofu/workspace` als `/workspace`, `secrets` alleen-lezen als `/secrets` en `state` als `/state`. De backend gebruikt `/state/terraform.tfstate`. Daardoor overleeft de state een containerrebuild en wordt die niet mee gecloned via Git. De lockfile legt bpg/proxmox 0.123.1 vast. De Docker-image-tag `1-minimal` is bewegend; noteer de geïnstalleerde CLI-versie en pin na een geteste release indien gewenst.

Controleer een eerste plan vóór de timer wordt geactiveerd:

```bash
sudo docker exec opentofu tofu plan \
    -var-file=/secrets/terraform.tfvars -input=false -no-color
```

Bij een lege `vms.json` en nieuwe state verwacht je geen wijzigingen. Als er bestaande resources, vervangingen of verwijderingen gepland worden: stop, controleer repository en state. `sensitive = true` verbergt waarden in normale uitvoer maar versleutelt de state en secrets niet.

## 7. WebUI installeren

```bash
cd ~/opentofu/workspace
mkdir -p ~/terraform-webui/static ~/terraform-webui/templates
cp deployment/webui/{app.py,github_api.py,proxmox_api.py,terraform_parser.py,requirements.txt} \
    ~/terraform-webui/
cp deployment/webui/static/{script.js,style.css} ~/terraform-webui/static/
cp deployment/webui/templates/index.html ~/terraform-webui/templates/
install -m 0600 deployment/webui/.env.example ~/terraform-webui/.env

cd ~/terraform-webui
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
nano .env
```

Vul de zeven sleutels in. Gebruik de eigen PAT voor de actieve repository en de eigen WebUI-token:

```dotenv
GITHUB_TOKEN=JOUW_GITHUB_PAT
GITHUB_OWNER=JOUW_OWNER
GITHUB_REPO=JOUW_REPO
GITHUB_BRANCH=main
PROXMOX_URL=https://PVE_HOST:8006
PROXMOX_TOKEN_ID=webui@pve!webui
PROXMOX_TOKEN_SECRET=JOUW_PVE_TOKEN_SECRET
```

Geen echte secrets in Git; gebruik geen spaties rond het gelijkteken en quote waarden indien nodig volgens dotenv-syntax. De URL-hostnaam moet bij het CA-certificaat passen. Controleer:

```bash
chmod 600 .env
test -s proxmox-ca.pem
python -m py_compile app.py github_api.py proxmox_api.py terraform_parser.py
python -c 'from github_api import get_file; print(get_file("vms.json"))'
python -c 'from proxmox_api import get_nodes; print([n["node"] for n in get_nodes()])'
python -c 'from proxmox_api import get_install_images; print(get_install_images("proxmoxcloud"))'
```

Vervang `proxmoxcloud` in de laatste test door jouw werkelijke nodenaam. Een nieuwe installatie met een leeg `vms.json` hoort `{}` terug te geven. De API-tests gebruiken de lokaal bewaarde secrets maar tonen ze niet.

Een gekozen guest-wachtwoord wordt door Flask als lokaal bestand onder `~/opentofu/secrets/vm-passwords/` opgeslagen met modus 600; Git bevat slechts een willekeurige `password_ref`. OpenTofu leest bij apply via de read-only mount het bijbehorende bestand. Dit is **geen encryptie**: bestandsrechten en veilige back-up zijn noodzakelijk.

## 8. Sudoers en systemd activeren

Installeer uitsluitend de meegeleverde sudoers-bestanden; controleer syntaxis en rechten. Het synchronisatiescript gebruikt vaste `sudo -n docker exec ...` commando's en de WebUI mag een specifieke journal-query uitvoeren zonder interactieve wachtwoordvraag.

```bash
cd ~/opentofu/workspace

sudo visudo -cf "$PWD/deployment/sudoers/opentofu-sync"
sudo visudo -cf "$PWD/deployment/sudoers/opentofu-webui-logs"

sudo install -o root -g root -m 0440 \
    deployment/sudoers/opentofu-sync /etc/sudoers.d/opentofu-sync
sudo install -o root -g root -m 0440 \
    deployment/sudoers/opentofu-webui-logs /etc/sudoers.d/opentofu-webui-logs

sudo visudo -c
sudo -k -n /usr/bin/journalctl --unit=opentofu-sync.service \
    --lines=200 --no-pager --output=short-iso
```

Let op: de toegestane Docker/OpenTofu-commando's kunnen infrastructuur wijzigen en gebruiken een door de beheerder beheerde Git-workspace. Alleen vertrouwde beheerders mogen de IaC-repo en de host wijzigen; deze sudoers-regels zijn geen sandbox voor willekeurige onbetrouwbare IaC-code.

Installeer de services:

```bash
sudo install -o root -g root -m 0644 deployment/systemd/* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now terraform-webui.service
sudo systemctl status terraform-webui.service --no-pager
```

Open eerst de WebUI en controleer de verbinding. Start daarna de synchronisatietimer, alleen als de lege initiële configuratie en het plan gecontroleerd zijn:

```bash
sudo systemctl enable --now opentofu-sync.timer
sudo systemctl status opentofu-sync.timer --no-pager
sudo journalctl -u opentofu-sync.service -n 40 --no-pager
```

De timer wacht vijf seconden na beëindiging van een run. `sync.sh` gebruikt `flock` om dubbele gelijktijdige runs te voorkomen, stopt bij lokale Git-wijzigingen en gebruikt alleen fast-forward merges. Het script onthoudt de laatst succesvol toegepaste commit. Het controleert niet doorlopend alle drift als er geen nieuwe commit is. Het blokkeert resourcevervanging (delete + create), maar laat gewone deletions toe; daarom moet de Git-branch beschermd blijven tegen onbedoelde wijzigingen. Wijzigingen vinden automatisch plaats zonder afzonderlijke plan-goedkeuring.

## 9. Website openen en functionele test

Op de Windows-pc in PowerShell (of een SSH-client):

```powershell
ssh -N -L 5000:127.0.0.1:5000 student@BEHEER_IP
```

Open <http://localhost:5000>. Gunicorn luistert alleen op 127.0.0.1 van de beheer-VM. De SSH-tunnel geeft beheerders toegang zonder de app op het schoolnetwerk te publiceren. Gebruik geen extra Gunicorn-workers zonder de CSRF-tokenopzet aan te passen: de token is proceslokaal.

Test stapsgewijs:

1. Controleer dat GitHub en Proxmox verbonden zijn en Debian en eventuele ISO's in de keuzelijst verschijnen.
2. Maak één unieke test-VM: Debian 12 Cloud Image, 2 cores, 2048 MB, 20 GB (of groter dan de bronimage), DHCP, Guest Agent uit. Gebruik toegestane node, storage en bridge.
3. Preview en commit de configuratie. Volg het live logpaneel. Controleer de nieuwe VM en het seriële device op Proxmox. De VM moet automatisch starten. Open de console en controleer login.
4. Test Stop (normale shutdown), Start en Restart. Voor SSH-wachtwoordauthenticatie moet je die optie expliciet inschakelen; gebruik bij voorkeur een eigen publieke sleutel.
5. Test XFCE met een afzonderlijke nieuwe VM (voldoende vrije resources en internet). De desktop wordt tijdens de eerste boot gedownload en geïnstalleerd; de console kan tijdelijk tekstlogin tonen. Binnen de guest: `sudo cloud-init status --wait` en `sudo tail -f /var/log/cloud-init-output.log`. Herstart niet tijdens installatie.
6. Test een gewone ISO-installatie via de Proxmox-console; kies de ISO als eerste bootdevice indien nodig en verwijder ze na installatie. De installer bepaalt het account en de desktop.
7. Test Edit en verwijder uitsluitend de test-VM na controle van de naam en het ID.

Schakel QEMU Guest Agent pas in voor images die de agent werkelijk geïnstalleerd en draaiend hebben. Anders kan de provider langdurig wachten op de agent.

## 10. Handige beheercommando's

| Actie | Commando |
|---|---|
| WebUI herstarten | `sudo systemctl restart terraform-webui` |
| WebUI logs | `sudo journalctl -u terraform-webui -f` |
| Synchronisatie logs | `sudo journalctl -u opentofu-sync.service -f` |
| Synchronisatie pauzeren | `sudo systemctl stop opentofu-sync.timer` |
| Synchronisatie hervatten | `sudo systemctl start opentofu-sync.timer` |
| Actieve containerprocessen | `sudo docker top opentofu` |
| State resources (zonder secrets) | `sudo docker exec opentofu tofu state list` |

Een `git pull` in de workspace geeft de nieuwe IaC-configuratie. Wijzigingen aan de WebUI-broncode in `deployment/webui` worden niet automatisch uitgerold naar `~/terraform-webui`: zie de update-instructies in [recovery.md](recovery.md).
