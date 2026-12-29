# Network Experience — OpenTofu VM Manager

Een lokale WebUI voor het automatisch beheren van QEMU-VM's op Proxmox VE. Het project is ontwikkeld voor het vak Network Experience en gebruikt OpenTofu als Infrastructure-as-Code-engine.

## Wat kan de applicatie?

- VM's aanmaken, aanpassen en verwijderen met een GitHub-commit.
- Beschikbare Proxmox-nodes, opslag, netwerkbridges, ISO's en QCOW2-importbestanden ophalen.
- Cloud-init gebruiken voor gebruikersnamen, wachtwoorden, SSH en DHCP of statische IPv4.
- Bij de ondersteunde Debian 12 Cloud Image optioneel XFCE, GNOME, KDE Plasma of Cinnamon installeren.
- VM's starten, normaal afsluiten en herstarten via de Proxmox API.
- De actuele VM-status en de laatste 200 OpenTofu-logregels tonen.
- De WebUI en de OpenTofu-synchronisatie automatisch via systemd starten.

## Een VM aanmaken via de WebUI

### 1. Controleer de verbindingen en kies de hardware

Bovenaan het dashboard zie je of GitHub en Proxmox verbonden zijn. Elke VM heeft een kaart met de configuratie, de actuele status en de beheerknoppen. Kies onder **Create Virtual Machine** de node, CPU, het geheugen, de schijfgrootte, de opslag en de netwerkbridge.

![Dashboard met beide verbindingen actief, een gestopte VM en het aanmaakformulier](docs/images/webui-dashboard.png)

De titel **Terraform VM Manager** is nog zichtbaar in deze versie van de WebUI. De synchronisatieservice gebruikt OpenTofu.

### 2. Kies een installatiebron

De WebUI haalt de beschikbare bestanden op bij Proxmox. Controleer op de gekozen node of je bestand in de juiste opslagcategorie staat.

**Cloud Image (QCOW2)** gebruikt een bestaande virtuele schijf. In dit voorbeeld staat de Debian 12 Cloud Image onder **local → Import**.

![Debian 12 QCOW2-bestand in de categorie Import van Proxmox](docs/images/proxmox-import.png)

**ISO Installation** start vanaf installatiemedia. Kies deze optie als je het besturingssysteem zelf via de VM-console wilt installeren. De beschikbare bestanden staan onder **ISO Images**.

![Proxmox toont de beschikbare installatiemedia onder ISO Images](docs/images/proxmox-iso.png)

### 3. Stel Cloud-init in voor de Debian Cloud Image

Kies bij **System Interface** voor een terminal of een ondersteunde desktop. Laat **Enable Cloud-init** ingeschakeld en stel de gebruiker, de aanmeldmethode en het netwerk in. In het voorbeeld krijgt de VM via DHCP een IP-adres.

![Cloud-init met Terminal Only, gebruiker student, SSH-opties en DHCP](docs/images/webui-cloud-init.png)

### 4. Controleer de configuratie en bevestig de commit

Klik op **Preview Configuration** en controleer de VM-naam, het ID en de instellingen in de JSON-voorvertoning. Klik daarna op **Commit to GitHub**. In het voorbeeld vraagt de browser om bevestiging voor de VM `test`.

![Bevestigingsvenster voor VM test met de JSON-voorvertoning op de achtergrond](docs/images/webui-commit.png)

Na bevestiging schrijft de WebUI de configuratie naar `vms.json`. Volg de verwerking in **Live OpenTofu Logs** en controleer daarna de VM-status op het dashboard.

## Architectuur

```text
Windows-pc / browser
       | SSH-tunnel (localhost:5000)
       v
Debian-beheer-VM
  Flask + Gunicorn (127.0.0.1:5000)
    |                     |
    | GitHub Contents API | Proxmox REST API (HTTPS/8006)
    v                     v
  GitHub vms.json       Proxmox VE: inventaris en poweracties
    |
    | read-only SSH deploy key
    v
  systemd timer -> sync.sh -> OpenTofu in Docker
                               |
                               v
                         Proxmox VE: VM-configuratie
                         Cloud-init: configuratie in guest
```

GitHub is de gewenste infrastructuurconfiguratie. Het lokale statebestand koppelt die configuratie aan de werkelijk aangemaakte VM's. De WebUI past `vms.json` aan; systemd controleert GitHub om de vijf seconden wanneer de vorige synchronisatie klaar is. Het script initialiseert, valideert, plant, blokkeert vervangingen en past het plan toe. Verwijderingen zijn toegestaan. Het aanmaakformulier toont JSON, niet het uiteindelijke OpenTofu-plan.

De powerknoppen werken rechtstreeks via Proxmox. Ze maken geen Git-commit. Nieuwe VM's starten automatisch; bestaande VM's mogen handmatig uitgeschakeld blijven.

## Installatie en beheer

- [Installatiehandleiding](docs/installation.md): vanaf een lege Debian 12-beheer-VM.
- [Back-up, herstel en probleemoplossing](docs/recovery.md): herstel van een bestaande installatie, updates en Golden Images.

## Repositorystructuur

| Bestand/map | Functie |
|---|---|
| `main.tf` | Definitie van de Proxmox-VM's |
| `provider.tf`, `variables.tf` | Provider en invoervariabelen |
| `backend.tf` | Lokaal statepad binnen de container |
| `.terraform.lock.hcl` | Vastgelegde providerversie/checksums |
| `vms.json` | Gewenste VM-configuraties; leeg bij een nieuwe installatie |
| `deployment/webui/` | Python-backend, HTML, CSS, JavaScript en dependencies |
| `deployment/opentofu/` | Dockerfile, Compose, synchronisatiescript en voorbeeldvariabelen |
| `deployment/systemd/` | WebUI-service en synchronisatie-service/timer |
| `deployment/sudoers/` | Afgebakende sudo-commando's voor synchronisatie en logs |
| `deployment/proxmox/snippets/` | Cloud-init-configuraties voor SSH en desktops |

## Omgeving en randvoorwaarden

Het project is opgebouwd op Debian 12 met OpenTofu in Docker en de bpg/proxmox-provider 0.123.1. De originele omgeving gebruikt een bestaande Proxmox-node en `local` / `local-lvm` opslag. De Dockerfile gebruikt een bewegende OpenTofu 1-tag; de CLI-versie kan bij een nieuwe build verschillen.

De software is bedoeld voor vertrouwde beheerders in een geautoriseerde labomgeving. Ze heeft geen afzonderlijke gebruikersaccounts of rollen. Zowel de WebUI als OpenTofu verifiëren het TLS-certificaat van Proxmox. OpenTofu gebruikt `insecure = false`.

**Publiceer nooit echte secrets, state, planbestanden of privésleutels op GitHub.** De voorbeeldbestanden bevatten alleen configuratiesleutels. De repository is geen back-up van de virtuele harde schijven.

## StudentenCloud – Overkoepelend project

Dit project maakt deel uit van StudentenCloud, een groepsproject
voor het vak Network Experience aan VIVES.

Het oorspronkelijke doel was om OpenTofu en Ansible te combineren
tot één geautomatiseerde infrastructuuromgeving.

- OpenTofu: het aanmaken en beheren van virtuele machines.
- Ansible: het automatisch installeren van software en
  configureren van virtuele machines.
- Semaphore: een grafische interface voor Ansible.

Beide onderdelen zijn afzonderlijk ontwikkeld.

De repository van het overkoepelende project, inclusief
de Ansible-playbooks en bijbehorende documentatie:

**[StudentenCloud](https://github.com/BramDeBevere/Student_Cloud-)**

## Projectteam

Ontwikkeld voor Network Experience binnen de opleiding
Elektronica-ICT aan VIVES.

| Teamlid | GitHub |
|---|---|
| Kevin Bakeland | [@KevinBakeland](https://github.com/KevinBakeland) |
| Bram De Bevere | [@BramDeBevere](https://github.com/BramDeBevere) |
| Miel Villyn | [@Miel-VIllyn](https://github.com/Miel-VIllyn) |

De OpenTofu VM Manager in deze repository werd ontwikkeld
door Kevin Bakeland als onderdeel van het groepsproject.
