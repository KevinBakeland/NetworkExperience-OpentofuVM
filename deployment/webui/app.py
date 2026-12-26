
from flask import Flask, render_template, jsonify, request
from terraform_parser import get_vms as get_terraform_vms
from github_api import get_file_data, update_file
from pathlib import Path
import proxmox_api
import json
import base64
import re
import requests
import secrets
import ipaddress
import os

app = Flask(__name__)

CSRF_TOKEN = secrets.token_urlsafe(32)

DEBIAN_IMAGE = "local:import/debian-12-genericcloud-amd64.qcow2"

PASSWORD_DIR = Path.home() / "opentofu" / "secrets" / "vm-passwords"


def save_vm_password(password):

    if not isinstance(password, str):
        raise ValueError("Invalid password")

    if len(password) > 128 or any(c in password for c in "\r\n\0"):
        raise ValueError("Invalid password")

    if not password:
        return None

    PASSWORD_DIR.mkdir(
        mode=0o700,
        parents=True,
        exist_ok=True
    )

    password_ref = secrets.token_hex(16)

    path = PASSWORD_DIR / password_ref

    fd = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
        0o600
    )

    with os.fdopen(fd, "w", encoding="utf-8") as file:
        file.write(password)

    return password_ref


def cloud_config(value):

    if not isinstance(value, dict) or type(value.get("enabled")) is not bool:
        raise ValueError("Invalid Cloud-init settings")

    if not value["enabled"]:
        return {"enabled": False}

    username = value.get("username", "student")

    if not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", username) or username == "root":
        raise ValueError("Invalid username")

    key = value.get("ssh_key", "").strip()

    if key:

        parts = key.split()

        if (
            len(parts) < 2
            or parts[0] not in (
                "ssh-ed25519",
                "ssh-rsa",
                "ecdsa-sha2-nistp256",
                "ecdsa-sha2-nistp384",
                "ecdsa-sha2-nistp521"
            )
            or "\n" in key
            or "\r" in key
        ):
            raise ValueError("Enter one public SSH key, not a private key")

        base64.b64decode(parts[1], validate=True)

    mode = value.get("mode", "dhcp")

    if mode not in ("dhcp", "static"):
        raise ValueError("Invalid IP mode")

    result = {
        "enabled": True,
        "username": username,
        "ssh_key": key,
        "mode": mode
    }

    if mode == "static":

        address = value.get("address", "")

        if "/" not in address:
            raise ValueError("Static IP requires CIDR")

        interface = ipaddress.IPv4Interface(address)

        gateway = value.get("gateway", "").strip()

        if gateway:

            gateway = str(ipaddress.IPv4Address(gateway))

            if ipaddress.IPv4Address(gateway) not in interface.network:
                raise ValueError("Gateway must be in the same subnet")

        result.update(
            address=str(interface),
            gateway=gateway
        )

    dns = value.get("dns", "").strip()

    result["dns"] = str(ipaddress.IPv4Address(dns)) if dns else ""

    ssh_password = value.get("ssh_password", False)

    if type(ssh_password) is not bool:
        raise ValueError("Invalid SSH password setting")

    result["ssh_password"] = ssh_password

    return result



@app.route("/api/logs")
def get_opentofu_logs():

    import subprocess

    if request.headers.get("X-CSRF-Token") != CSRF_TOKEN:
        return jsonify({"error": "Refresh the page"}), 403

    try:

        logs = subprocess.run(
            [
                "/usr/bin/sudo",
                "-n",
                "/usr/bin/journalctl",
                "--unit=opentofu-sync.service",
                "--lines=200",
                "--no-pager",
                "--output=short-iso"
            ],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=10,
            check=True
        )

        service = subprocess.run(
            [
                "/usr/bin/systemctl",
                "show",
                "opentofu-sync.service",
                "--property=ActiveState",
                "--property=Result"
            ],
            capture_output=True,
            text=True,
            timeout=5
        )

        properties = dict(
            line.split("=", 1)
            for line in service.stdout.splitlines()
            if "=" in line
        )

        active = properties.get("ActiveState", "unknown")
        result = properties.get("Result", "unknown")

        if active == "failed":
            status = "Failed"
        elif active in ("active", "activating"):
            status = "Running"
        elif active == "inactive" and result == "success":
            status = "Idle"
        else:
            status = active.capitalize()

        response = jsonify({
            "logs": logs.stdout,
            "status": status
        })

        response.headers["Cache-Control"] = "no-store"

        return response

    except Exception:

        app.logger.exception("Could not read OpenTofu logs")

        return jsonify({
            "error": "Could not read OpenTofu logs"
        }), 500



@app.route("/api/vms/<name>/power", methods=["POST"])
def vm_power(name):

    from itsdangerous import URLSafeTimedSerializer

    if request.headers.get("X-CSRF-Token") != CSRF_TOKEN:
        return jsonify({"error": "Refresh the page"}), 403

    try:

        data = request.get_json()
        action = data.get("action")

        if action not in ("start", "shutdown", "reboot"):
            return jsonify({"error": "Invalid action"}), 400

        vm = get_terraform_vms().get(name)

        if not vm:
            return jsonify({"error": "VM not managed by WebUI"}), 404

        actual = next(
            (
                v for v in proxmox_api.get_vms()
                if str(v.get("vmid")) == str(vm["id"])
                and v.get("node") == vm["node"]
                and v.get("name") == name
                and v.get("type") == "qemu"
            ),
            None
        )

        if not actual:
            return jsonify({"error": "VM not found in Proxmox"}), 404

        if actual.get("lock"):
            return jsonify({"error": "VM is locked"}), 409

        required_status = "stopped" if action == "start" else "running"

        if actual.get("status") != required_status:
            return jsonify({"error": "Invalid VM power state"}), 409

        upid = proxmox_api.vm_power_action(
            vm["node"], vm["id"], action
        )

        signer = URLSafeTimedSerializer(
            CSRF_TOKEN,
            salt="vm-power-task"
        )

        token = signer.dumps({
            "node": vm["node"],
            "upid": upid
        })

        return jsonify({
            "success": True,
            "task": token
        })

    except Exception:

        app.logger.exception("VM power action failed")

        return jsonify({
            "error": "Proxmox power action failed"
        }), 502


@app.route("/api/power/task/<token>")
def power_task(token):

    from itsdangerous import URLSafeTimedSerializer, BadSignature

    if request.headers.get("X-CSRF-Token") != CSRF_TOKEN:
        return jsonify({"error": "Refresh the page"}), 403

    try:

        signer = URLSafeTimedSerializer(
            CSRF_TOKEN,
            salt="vm-power-task"
        )

        task = signer.loads(token, max_age=600)

        result = proxmox_api.get_power_task(
            task["node"], task["upid"]
        )

        return jsonify({
            "status": result.get("status"),
            "exitstatus": result.get("exitstatus")
        })

    except BadSignature:

        return jsonify({"error": "Invalid task"}), 400

    except Exception:

        return jsonify({
            "error": "Could not read task status"
        }), 502


@app.route("/api/power/states")
def power_states():

    if request.headers.get("X-CSRF-Token") != CSRF_TOKEN:
        return jsonify({"error": "Refresh the page"}), 403

    try:

        response = jsonify([
            {
                "vmid": v.get("vmid"),
                "name": v.get("name"),
                "node": v.get("node"),
                "status": v.get("status"),
                "lock": v.get("lock")
            }
            for v in proxmox_api.get_vms()
            if v.get("type") == "qemu"
        ])

        response.headers["Cache-Control"] = "no-store"
        return response

    except Exception:

        return jsonify({"error": "Could not read VM states"}), 502


@app.route("/")
def index():

    try:

        return render_template(
            "index.html",
            vms=get_terraform_vms(),
            error=None,
            csrf_token=CSRF_TOKEN
        )

    except Exception:

        app.logger.exception("Terraform error")

        return render_template(
            "index.html",
            vms={},
            error="Could not load Terraform configuration.",
            csrf_token=CSRF_TOKEN
        )


@app.route("/api/proxmox")
def proxmox_info():

    try:

        return jsonify({
            "nodes": proxmox_api.get_nodes(),
            "vms": proxmox_api.get_vms(),
            "next_id": proxmox_api.get_next_id()
        })

    except Exception:

        app.logger.exception("Proxmox error")

        return jsonify({
            "error": "Proxmox API failed"
        }), 502


@app.route("/api/proxmox/<node>")
def proxmox_node(node):

    try:

        return jsonify({
            "storage": proxmox_api.get_storage(node),
            "networks": proxmox_api.get_networks(node),
            "images": proxmox_api.get_install_images(node)
        })

    except Exception:

        return jsonify({
            "error": "Proxmox node API failed"
        }), 502


@app.route("/api/vms/create", methods=["POST"])
def create_vm():

    if request.headers.get("X-CSRF-Token") != CSRF_TOKEN:

        return jsonify({
            "error": "Invalid security token"
        }), 403

    try:

        data = request.get_json()

        name = data["name"]
        vm = data["config"]

        if not re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9-]{0,62}", name
        ):

            return jsonify({
                "error": "Invalid VM name"
            }), 400

        limits = {
            "id": (100, 999999999),
            "cores": (1, 16),
            "memory": (512, 16384),
            "disk": (1, 500)
        }

        for field, (minimum, maximum) in limits.items():

            value = vm[field]

            if type(value) is not int or not minimum <= value <= maximum:

                return jsonify({
                    "error": f"Invalid {field}"
                }), 400

        if type(vm["agent"]) is not bool:

            return jsonify({
                "error": "Invalid agent setting"
            }), 400

        file_data = get_file_data("vms.json")

        vms = json.loads(
            base64.b64decode(file_data["content"])
        )

        if name in vms:

            return jsonify({
                "error": "VM name already exists"
            }), 409

        if any(v["id"] == vm["id"] for v in vms.values()):

            return jsonify({
                "error": "VM ID already configured in Terraform"
            }), 409

        if any(
            int(v["vmid"]) == vm["id"]
            for v in proxmox_api.get_vms()
        ):

            return jsonify({
                "error": "VM ID already exists in Proxmox"
            }), 409

        nodes = [
            n["node"]
            for n in proxmox_api.get_nodes()
        ]

        if vm["node"] not in nodes:

            return jsonify({
                "error": "Invalid node"
            }), 400

        storage = [
            s["storage"]
            for s in proxmox_api.get_storage(vm["node"])
            if s.get("active")
            and "images" in s.get("content", "").split(",")
        ]

        bridges = [
            n["iface"]
            for n in proxmox_api.get_networks(vm["node"])
            if n.get("type") in ["bridge", "OVSBridge"]
        ]

        if vm["storage"] not in storage:

            return jsonify({
                "error": "Invalid storage"
            }), 400

        if vm["bridge"] not in bridges:

            return jsonify({
                "error": "Invalid bridge"
            }), 400

                # Installation type and image

        installation = vm.get("installation", "cloud")
        image = vm.get("image", DEBIAN_IMAGE)

        if installation not in ("cloud", "iso"):
            raise ValueError("Invalid installation type")

        images = proxmox_api.get_install_images(vm["node"])

        if not any(
            item["id"] == image
            and item["type"] == installation
            for item in images
        ):
            raise ValueError("Invalid installation image")

        # Cloud-init configuration

        if installation == "iso":
            cloud = {"enabled": False}
        else:
            cloud = cloud_config(
                vm.get("cloud_init", {"enabled": True})
            )

        # Desktop environment

        desktop = vm.get("desktop", "terminal")

        if desktop not in ("terminal", "xfce", "gnome", "kde", "cinnamon"):
            raise ValueError("Invalid desktop environment")

        if desktop != "terminal" and (
            installation != "cloud"
            or image != DEBIAN_IMAGE
            or not cloud["enabled"]
        ):
            raise ValueError(
                "Desktop installation requires Debian 12 Cloud Image and Cloud-init"
            )

        # Store password locally, never on GitHub

        password = data.get("password", "")

        if cloud["enabled"]:

            password_ref = save_vm_password(password)

            if password_ref:

                cloud["password_ref"] = password_ref

        # Add VM configuration

        vms[name] = {
            "id": vm["id"],
            "node": vm["node"],
            "cores": vm["cores"],
            "memory": vm["memory"],
            "disk": vm["disk"],
            "storage": vm["storage"],
            "bridge": vm["bridge"],
            "installation": installation,
            "desktop": desktop,
            "image": image,
            "agent": vm["agent"],
            "cloud_init": cloud
        }

        result = update_file(
            "vms.json",
            json.dumps(vms, indent=2) + "\n",
            f"Create VM {name} via Terraform WebUI",
            file_data["sha"]
        )

        return jsonify({
            "success": True,
            "message": f"Configuration for {name} committed",
            "commit": result["commit"]["html_url"]
        })

    except ValueError as error:

        return jsonify({
            "error": str(error)
        }), 400

    except (KeyError, TypeError, AttributeError):

        return jsonify({
            "error": "Invalid configuration"
        }), 400

    except requests.exceptions.HTTPError as error:

        app.logger.exception("API error")

        if error.response is not None and error.response.status_code == 409:

            return jsonify({
                "error": "Configuration changed. Refresh and try again."
            }), 409

        return jsonify({
            "error": "GitHub or Proxmox API error"
        }), 502

    except Exception:

        app.logger.exception("Create VM error")

        return jsonify({
            "error": "Could not create VM"
        }), 500


@app.route("/api/vms/<name>", methods=["PUT", "DELETE"])
def manage_vm(name):

    if request.headers.get("X-CSRF-Token") != CSRF_TOKEN:

        return jsonify({
            "error": "Invalid security token"
        }), 403

    try:

        data = request.get_json()

        file_data = get_file_data("vms.json")

        vms = json.loads(
            base64.b64decode(file_data["content"])
        )

        if name not in vms:

            return jsonify({
                "error": "VM not found"
            }), 404

        old_vm = vms[name]

        if data.get("original") != old_vm:

            return jsonify({
                "error": "VM configuration changed. Refresh the page."
            }), 409

        if request.method == "DELETE":

            if data.get("confirmation") != name:

                return jsonify({
                    "error": "Invalid deletion confirmation"
                }), 400

            del vms[name]

            message = f"Delete VM {name} via Terraform WebUI"

        else:

            config = data["config"]

            limits = {
                "cores": (1, 16),
                "memory": (512, 16384),
                "disk": (1, 500)
            }

            for field, (minimum, maximum) in limits.items():

                value = config[field]

                if type(value) is not int or not minimum <= value <= maximum:

                    return jsonify({
                        "error": f"Invalid {field}"
                    }), 400

            if config["disk"] < old_vm["disk"]:

                return jsonify({
                    "error": "Disk size cannot be reduced"
                }), 400

            if type(config["agent"]) is not bool:

                return jsonify({
                    "error": "Invalid agent setting"
                }), 400

            bridges = [
                n["iface"]
                for n in proxmox_api.get_networks(old_vm["node"])
                if n.get("type") in ["bridge", "OVSBridge"]
            ]

            if config["bridge"] not in bridges:

                return jsonify({
                    "error": "Invalid network bridge"
                }), 400

            vms[name].update({
                "cores": config["cores"],
                "memory": config["memory"],
                "disk": config["disk"],
                "bridge": config["bridge"],
                "agent": config["agent"]
            })

            if vms[name] == data["original"]:

                return jsonify({
                    "error": "No changes detected"
                }), 400

            message = f"Update VM {name} via Terraform WebUI"

        result = update_file(
            "vms.json",
            json.dumps(vms, indent=2) + "\n",
            message,
            file_data["sha"]
        )

        return jsonify({
            "success": True,
            "message": message,
            "commit": result["commit"]["html_url"]
        })

    except (KeyError, TypeError, ValueError, AttributeError):

        return jsonify({
            "error": "Invalid configuration"
        }), 400

    except requests.exceptions.HTTPError as error:

        app.logger.exception("API error")

        if error.response is not None and error.response.status_code == 409:

            return jsonify({
                "error": "Configuration changed. Refresh and try again."
            }), 409

        return jsonify({
            "error": "GitHub or Proxmox API error"
        }), 502

    except Exception:

        app.logger.exception("VM management error")

        return jsonify({
            "error": "VM management failed"
        }), 500


if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5000
    )
