# Back-up, herstel en probleemoplossing

## 1. Wat moet je bewaren?

GitHub is geen volledige back-up van het systeem. Bewaar zowel de projectbestanden als de omgeving-specifieke gegevens.

| Gegevens | Locatie | Reden |
|---|---|---|
| Gewenste VM-configuraties | Actieve GitHub-repository, `vms.json` | Welke VM's moeten bestaan |
| State | `~/opentofu/state/terraform.tfstate` | Koppeling tussen resource-adres en bestaande VM-ID |
| Secrets | `~/opentofu/secrets/` | Provideraccount, standaard en individuele VM-wachtwoorden |
| WebUI-secretconfig | `~/terraform-webui/.env` | GitHub-PAT en Proxmox API-token |
| CA | `~/terraform-webui/proxmox-ca.pem` | Vertrouwen in Proxmox HTTPS |
| Laatst toegepaste commit | `~/opentofu/last_applied_commit` | Laatst succesvol verwerkte Git-revisie |
| Deployment | `deployment/` in Git | WebUI, Docker, systemd, sudoers en snippets |
| Git deploy key | `~/.ssh/opentofu_deploy` | Leesrecht; bij herstel bij voorkeur vernieuwen |
| VM-disks en images | Proxmox-opslag/back-upserver | Werkelijke besturingssystemen en data |

State kan wachtwoorden en andere gevoelige waarden bevatten, ook als OpenTofu ze in de uitvoer verbergt. Planbestanden kunnen eveneens gevoelige waarden bevatten. De willekeurige password_refs in vms.json zijn geen wachtwoorden, maar zonder de bijhorende lokale bestanden kunnen nieuwe plannen mislukken. Bewaar secrets nooit in een gewone Git-commit of in een onbeveiligde gedeelde map. Zie [OpenTofu: sensitive data in state](https://opentofu.org/docs/language/state/sensitive-data/).

## 2. Consistente back-up van de beheer-VM

Maak op Proxmox ook reguliere VM-back-ups (bijvoorbeeld via de geautoriseerde Proxmox Backup Server of vzdump). Dit is de afzonderlijke back-up van de werkelijke VM-disks en eventuele eigen Golden Images. Test een herstel, vertrouw niet alleen op een geslaagde back-upmelding.

Voor de lokale configuratie: plan een korte onderhoudsperiode. Pauzeer timer en webUI; wacht op een lopende apply in plaats van die zomaar te stoppen.

```bash
sudo systemctl stop opentofu-sync.timer
sudo systemctl stop terraform-webui
sudo systemctl status opentofu-sync.service --no-pager
sudo docker top opentofu
```

Ga uitsluitend verder als er geen OpenTofu-plan of apply meer actief is. Controleer of de Git-workspace schoon is en de commit overeenkomt met de laatst succesvol toegepaste commit. Bewaar de versiegegevens:

```bash
cd ~/opentofu/workspace
git status --short
git rev-parse HEAD
cat ~/opentofu/last_applied_commit
sudo docker exec opentofu tofu version
sudo docker exec opentofu tofu state list
```

Als HEAD en de last-applied commit verschillen, zijn er mogelijk nog niet toegepaste wijzigingen. Los dit op of leg duidelijk vast welke configuratie en state bij elkaar horen.

Installeer indien nodig GnuPG: `sudo apt install gnupg`. Maak een versleuteld archief zonder de private Git-sleutel of tijdelijke planbestanden, onder het eigen account:

```bash
(
  set -euo pipefail
  umask 077
  mkdir -p "$HOME/opentofu/backups"
  OUT="$HOME/opentofu/backups/networkexperience-$(date +%Y%m%d-%H%M%S).tar.gz.gpg"
  sudo tar -C /home/student \
    --exclude='opentofu/state/*.tfplan' \
    -czf - \
    opentofu/state \
    opentofu/secrets \
    opentofu/last_applied_commit \
    opentofu/workspace/vms.json \
    terraform-webui/.env \
    terraform-webui/proxmox-ca.pem |
  gpg --symmetric --cipher-algo AES256 --output "$OUT"
  chmod 600 "$OUT"
  echo "Encrypted backup created: $OUT"
)
```

Dit voorbeeld veronderstelt dat minstens één synchronisatie succesvol is uitgevoerd, zodat `last_applied_commit` bestaat. Maak op een nieuwe installatie eerst een succesvolle initiële run. Als het archiefcommando mislukt, gebruik het gedeeltelijke archief niet. Bewaar de GPG-passphrase afzonderlijk in een toegestane wachtwoordkluis; zet die niet in een shellcommando of Git. Kopieer het versleutelde bestand naar een **andere beveiligde locatie**, zodat verlies van de beheer-VM niet ook de back-up vernietigt. Verifieer het archief door lokaal te ontsleutelen naar een listing, niet naar een onbeveiligde directory:

```bash
gpg --decrypt /pad/naar/networkexperience-BACKUP.tar.gz.gpg | tar -tzf -
```

Controleer de herstelbaarheid ook periodiek in een afgezonderde oefenomgeving. Hervat de services na de geplande back-up:

```bash
sudo systemctl start terraform-webui
sudo systemctl start opentofu-sync.timer
```

**Opmerking:** deze handmatige back-upprocedure is ontworpen op basis van de huidige paden; zij is nog niet end-to-end getest. De repo bevat nog geen automatische back-uptimer.

## 3. Herstel van dezelfde infrastructuur na verlies van de beheer-VM

1. **Zorg dat de oude beheer-VM of andere runner niet meer kan toepassen.** Anders kunnen twee states dezelfde infrastructuur beheren.
2. Installeer Debian, Docker, het project en de Proxmox-CA volgens [installation.md](installation.md), maar laat synchronisatie en WebUI uit. Maak nieuwe Git/Proxmox-credentials indien de oude machine mogelijk gecompromitteerd is.
3. Clone de **actieve** GitHub-repository, niet een verse projectkopie met lege vms.json. Controleer welke Git-revisie bij de back-up hoort.
4. Maak een private stagingfolder, ontsleutel en pak de eigen vertrouwde backup daarin uit, inspecteer de bestandslijst en controleer dat uitsluitend de bedoelde bestanden aanwezig zijn. Gebruik bijvoorbeeld:

```bash
umask 077
mkdir -m 700 ~/recovery-staging
gpg --decrypt /pad/naar/networkexperience-BACKUP.tar.gz.gpg |
  tar -xzf - -C ~/recovery-staging --no-same-owner
```

5. Zet de state, secrets, .env, CA en het commit-markeerbestand terug op hun gedocumenteerde locaties. Maak vóór overschrijven een aparte back-up van eventueel aanwezige bestanden. Herstel directories op modus 700 en private bestanden op 600, zodat de student-service de benodigde bestanden kan lezen/aanmaken en Docker de state kan schrijven. Het CA-certificaat is publiek; controleer het opnieuw via de beheerder. **Meng geen statebestanden van verschillende installaties.** Vergelijk de gearchiveerde vms.json met de juiste Git-revisie voordat je iets toepast; vervang live Git niet ongecontroleerd door oude configuraties.
6. Herstel/controleer de Proxmox-snippets en images op de doelhost, en zorg dat de VM's zelf bestaan (herstel hun diskback-ups indien nodig). De Git-repo herstelt geen guestdata.
7. Start alleen de Docker-container. Valideer en bekijk de state en een normaal refreshend plan:

```bash
cd ~/opentofu
mkdir -p ~/opentofu/certs
cp ~/terraform-webui/proxmox-ca.pem ~/opentofu/certs/proxmox-ca.crt
chmod 644 ~/opentofu/certs/proxmox-ca.crt
sudo docker compose up -d
sudo docker exec opentofu tofu init -input=false
sudo docker exec opentofu tofu validate
sudo docker exec opentofu tofu state list
sudo docker exec opentofu tofu plan \
    -var-file=/secrets/terraform.tfvars -no-color
```

Verwacht bij een correct herstelde state en gelijk gebleven infrastructuur geen onverwachte wijzigingen. **Voer geen apply uit bij onverwachte creaties, verwijderingen of vervangingen.** Controleer VM-ID's, nodes en de state. Gebruik niet `-refresh=false` als bewijs dat de werkelijke infrastructuur correct hersteld is.

Als de state ontbreekt maar de VM's nog bestaan, kan een beheerder bestaande VM's na controle importeren, bijvoorbeeld voor een bestaand adres dat exact in vms.json voorkomt:

```bash
sudo docker exec opentofu tofu import \
  -var-file=/secrets/terraform.tfvars \
  'proxmox_virtual_environment_vm.vm["JOUW_VM_NAAM"]' \
  JOUW_NODE/JOUW_VMID
```

Controleer eerst `tofu state list` en `qm config JOUW_VMID` op de Proxmox-host. Importeer nooit dezelfde VM naar twee adressen. OpenTofu-import is geen herstel van de oude wachtwoordrefs of guestdisks. Inspecteer altijd het volgende plan en laat de timer uit tot de beheerder akkoord is.

Hervat pas daarna de WebUI en timer. Een **nieuw onafhankelijk lab** gebruikt juist een lege vms.json en eigen nieuwe state, credentials en repository; importeer geen oude VM's daarin.

## 4. Projectbestanden updaten

### Infrastructure-as-Code

De actieve repository bevat `main.tf` en `vms.json`. WebUI-commits en GitHub-wijzigingen activeren de timer. Doe geen lokale niet-gecommitte wijzigingen in de gesynchroniseerde workspace: het script stopt bij een dirty working tree. Werk bronwijzigingen in een afzonderlijke checkout uit en gebruik een normale commit.

### WebUI, Docker en services

De deploymentbroncode in Git is niet automatisch dezelfde map als de draaiende installatie. Een Git-pull synchroniseert de workspace, maar kopieert geen nieuwe Python/HTML/JS naar `~/terraform-webui`. Gebruik voor releases een aparte onderhoudsperiode, in een schoon werkgebied met de gecontroleerde gewenste release.

```bash
sudo systemctl stop opentofu-sync.timer
sudo systemctl stop terraform-webui
sudo docker top opentofu
```

Controleer dat er geen actieve apply is. Maak een back-up. Haal de juiste release op zonder secrets te vervangen:

```bash
cd ~/opentofu/workspace
git pull --ff-only origin main
cp deployment/webui/{app.py,github_api.py,proxmox_api.py,terraform_parser.py,requirements.txt} \
    ~/terraform-webui/
cp deployment/webui/static/{script.js,style.css} ~/terraform-webui/static/
cp deployment/webui/templates/index.html ~/terraform-webui/templates/
~/terraform-webui/venv/bin/python -m pip install -r ~/terraform-webui/requirements.txt
~/terraform-webui/venv/bin/python -m py_compile ~/terraform-webui/app.py
sudo systemctl start terraform-webui
```

Dit veronderstelt dat de actieve repository zelf `deployment/` bevat; als je een aparte release-repo gebruikt, voer de kopieercommando's uit vanuit die vertrouwde release-checkout. Overschrijf .env, CA, secrets of state niet. Voor gewijzigde Docker/systemd/sudoers/snippets volg je de relevante installatiestappen opnieuw na review; valideer sudoers met visudo en voer `systemctl daemon-reload` uit waar nodig. Controleer een normaal plan vóór het hervatten van de timer.

## 5. Golden Images

Een Golden Image is een voorbereide virtuele disk met OS en gewenste software. De bestaande WebUI kan zulke QCOW2-bestanden al vinden zonder aparte clone-functionaliteit, op voorwaarde dat ze onder `local:import/*.qcow2` beschikbaar zijn. Een Proxmox-template klonen is een andere methode en is momenteel niet geïmplementeerd.

Veilige werkwijze:

1. Maak een **afzonderlijke wegwerp-build-VM**, bijvoorbeeld Debian 12, installeer XFCE of andere toegestane software. Linux Mint kan ook als basis dienen als Cloud-init en de juiste datasource/bootconfiguratie voorbereid worden.
2. Controleer dat Cloud-init volledig klaar is en de image op compatibele virtuele hardware boot. Gebruik geen persoonlijke gebruikersgegevens, API-tokens, opgeslagen wachtwoorden, private SSH-sleutels of gedeelde autorisatiebestanden in de image. Controleer en verwijder tijdelijke buildaccounts/credentials en hun data volgens het beleid van de beheerder.
3. Controleer dat Cloud-init bij een nieuwe instance unieke SSH-hostsleutels genereert en nieuwe gebruikers/netwerkinstellingen toepast. Maak de machine-ID en Cloud-init instance-status schoon op de **build-VM**, niet op een VM die nog in gebruik is. Controleer eerst de beschikbare opties via `cloud-init clean --help`. Een gangbare opdracht voor ondersteunde Cloud-init-versies is `sudo cloud-init clean --logs --machine-id`. Controleer dat er geen oude statische IP's of hostname-/SSH-configuratie in de guest blijven. Start daarna niet opnieuw vanaf de bron vóór export.
4. Sluit de build-VM normaal af. Zorg dat de disk niet in gebruik is. Op de Proxmox-host identificeer je de juiste bootdisk met `qm config VMID`. Houd EFI/bootmode en extra disks in gedachten. Voor een raw LVM-thin-disk kan de beheerder bijvoorbeeld, na controle van het exacte volume, in een nieuwe bestandsnaam exporteren:

```bash
# Op Proxmox-host, voorbeeld-ID/volume vervangen:
qm config VMID
pvesm path local-lvm:vm-VMID-disk-0
```

Gebruik het bevestigde devicepad, bijvoorbeeld het resultaat van pvesm path, als bron:

```bash
qemu-img info /PAD/NAAR/BEVESTIGDE/BRONDISK
# Alleen bij een gestopte build-VM en een bevestigde raw bron:
test ! -e /var/lib/vz/import/debian12-xfce-golden.qcow2 && \
  qemu-img convert -f raw -O qcow2 \
    /PAD/NAAR/BEVESTIGDE/BRONDISK \
    /var/lib/vz/import/debian12-xfce-golden.qcow2
qemu-img check /var/lib/vz/import/debian12-xfce-golden.qcow2
qemu-img info /var/lib/vz/import/debian12-xfce-golden.qcow2
```

Voor andere bronformaten moet de bronformatoptie worden aangepast; voer dit niet blind uit. Zorg voor voldoende opslag; een diskexport bevat geen volledige VM-hardwareconfiguratie. Maak een aparte source-back-up en laat OpenTofu geen gelijktijdige wijziging uitvoeren.

5. Refresh de WebUI, selecteer de Golden Image bij Cloud Image en kies een disk minstens zo groot als de virtuele bronimage. Maak twee onafhankelijke test-VM's met unieke namen, IDs en credentials. Controleer login, netwerk, verschillende machine-ID's en SSH-hostkeys. De GUI is al aanwezig; de specifieke desktop-installatiekeuze wordt bij deze nieuwe filename niet getoond.

De Golden Image-workflow is nog niet end-to-end getest in dit project. Een QCOW2-bestand van een gewone handmatig geïnstalleerde VM is niet automatisch Cloud-init-compatibel. Zie [Cloud-init clean](https://docs.cloud-init.io/en/latest/reference/cli.html#clean).

## 6. Probleemoplossing

| Probleem | Controle en aanpak |
|---|---|
| Website niet bereikbaar | `sudo systemctl status terraform-webui`; op beheer-VM `ss -ltn | grep 5000`; SSH-tunnel naar juiste beheer-VM, niet naar Proxmox-host |
| Port 5000 al in gebruik | Stop oude handmatig gestarte Flask-server, niet willekeurig processen |
| GitHub 401/404 | Controleer PAT, repository/owner/main, Contents-rechten en .env; restart WebUI na wijzigen |
| Proxmox 403 | Controleer realm, token-ID, privileges van gebruiker én token op het juiste ACL-pad; test inventory en poweractie |
| TLS certificate verify failed | Controleer CA, hostnaam, certificaatketen en verloopdatum. Geen verificatie uitschakelen in WebUI |
| Geen ISO/Cloud Image | Controleer storage contenttypes, volume-ID en extensie; WebUI filtert ISO en geïmporteerde QCOW2 |
| Local changes detected | `git status --short`, bekijk en commit gewenste wijzigingen in een aparte checkout of herstel alleen zeker ongewenste lokale wijziging; geen blinde reset |
| Git fetch hangt | Verifieer GitHub-toegang, SSH over poort 443 indien 22 geblokkeerd, BatchMode en time-outs |
| State lock | Stop timer; `sudo docker top opentofu`; wacht tot lopende run klaar is. Geen `-lock=false` of force-unlock gebruiken zolang een proces actief is. Controleer state na onderbreking |
| Kernel panic eerste boot | Controleer `serial0: socket` met `qm config VMID`; behoud grafische VGA. Dit was de geteste fix voor de cloud-image-diskresize |
| Still creating | Kijk of Proxmox disk import nog loopt; controleer guest-agentinstelling, CPU/RAM/storage en taaklogs |
| GUI nog niet zichtbaar | `sudo cloud-init status --long`, `sudo tail -n 40 /var/log/cloud-init-output.log` in guest; wacht op packages en display manager |
| SSH Permission denied | Controleer username, publieke sleutel, Cloud-init en expliciete SSH-passwordoptie; deel geen private sleutels |
| Live logs: Could not read OpenTofu logs | Controleer `sudo visudo -c`, filemode 0440, en exact toegestaan `sudo -k -n /usr/bin/journalctl --unit=opentofu-sync.service --lines=200 --no-pager --output=short-iso` |
| Timer blijft steeds fout geven | Stop timer, lees `sudo journalctl -u opentofu-sync.service -n 80 --no-pager`, los oorzaak op en hervat |
| Onverwacht destructief plan | Niet toepassen; pauzeer timer, controleer vms.json, state, Git-revisie en bestaande VM's |

## 7. Beheer- en beveiligingsgrenzen

Het project is een labprototype: de timer past wijzigingen automatisch toe, deletions zijn toegestaan, en de WebUI heeft geen gebruikersrollen. Geef geen toegang tot Git-write of Docker aan onbevoegden. De JSON-preview is geen feitelijk plan. Geheime waarden zijn lokaal opgeslagen met bestandsrechten, niet versleuteld door de applicatie; state en logs kunnen ook gevoelige informatie bevatten. Gebruik versleutelde off-host back-ups, beperkte tokens, TLS-validatie en een door de beheerder geautoriseerde scope.

Voor verdere uitbouw zijn plan-goedkeuring, encrypted state, automatische gecontroleerde back-ups en echte gebruikersautorisatie mogelijke vervolgstappen.
