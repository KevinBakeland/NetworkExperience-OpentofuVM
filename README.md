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

## Geteste omgeving en grenzen

Het prototype is opgebouwd op Debian 12 met OpenTofu in Docker en de bpg/proxmox-provider 0.123.1. De originele omgeving gebruikt een bestaande Proxmox-node en `local` / `local-lvm` opslag. De Dockerfile gebruikt een bewegende OpenTofu 1-tag; de CLI-versie kan bij een nieuwe build verschillen. Een volledige herinstallatie vanaf een lege VM moet nog worden getest.

De software is bedoeld voor vertrouwde beheerders in een geautoriseerde labomgeving. Ze heeft geen afzonderlijke gebruikersaccounts of rollen. Houd de WebUI loopback-only en gebruik SSH. De huidige OpenTofu-provider heeft `insecure = true`; dit schakelt TLS-certificaatverificatie voor die provider uit. De WebUI verifieert het Proxmox-certificaat wel. Voor productie moet ook de provider TLS correct verifiëren en moeten toegangsrechten, back-ups en goedkeuring van destructieve plannen worden aangescherpt.

**Publiceer nooit echte secrets, state, planbestanden of privésleutels op GitHub.** De voorbeeldbestanden bevatten alleen configuratiesleutels. De repository is geen back-up van de virtuele harde schijven.
