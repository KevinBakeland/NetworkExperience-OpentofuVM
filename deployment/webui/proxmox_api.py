import os
import requests
from dotenv import load_dotenv

load_dotenv()

URL = os.getenv("PROXMOX_URL").rstrip("/")
TOKEN_ID = os.getenv("PROXMOX_TOKEN_ID")
TOKEN_SECRET = os.getenv("PROXMOX_TOKEN_SECRET")

HEADERS = {
    "Authorization": (
        f"PVEAPIToken={TOKEN_ID}={TOKEN_SECRET}"
    )
}


def api_get(endpoint):
    response = requests.get(
    f"{URL}/api2/json/{endpoint}",
    headers=HEADERS,
    timeout=15,
    verify=os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "proxmox-ca.pem"
    )
)

    response.raise_for_status()
    return response.json()["data"]


def get_nodes():
    return api_get("nodes")


def get_vms():
    return api_get("cluster/resources?type=vm")


def get_next_id():
    return api_get("cluster/nextid")


def get_storage(node):
    return api_get(f"nodes/{node}/storage")


def get_networks(node):
    return api_get(f"nodes/{node}/network")


def get_storage_content(node, storage):
    return api_get(
        f"nodes/{node}/storage/{storage}/content"
    )


if __name__ == "__main__":
    print("=== NODES ===")
    print(get_nodes())

    print("\n=== VIRTUAL MACHINES ===")
    print(get_vms())

    print("\n=== NEXT AVAILABLE ID ===")
    print(get_next_id())

    print("\n=== STORAGE ===")
    print(get_storage("proxmoxcloud"))

    print("\n=== NETWORKS ===")
    print(get_networks("proxmoxcloud"))

def get_install_images(node):
    images = []

    for storage in get_storage(node):
        storage_id = storage["storage"]

        if not storage.get("active", True):
            continue

        content = storage.get("content", "").split(",")

        if "iso" not in content and "import" not in content:
            continue

        files = api_get(
            f"nodes/{node}/storage/{storage_id}/content"
        )

        for file in files:
            volid = file.get("volid", "")

            if ":iso/" in volid and volid.endswith(".iso"):
                images.append({
                    "id": volid,
                    "name": volid.split("/")[-1],
                    "type": "iso"
                })

            elif ":import/" in volid and volid.endswith(".qcow2"):
                images.append({
                    "id": volid,
                    "name": volid.split("/")[-1],
                    "type": "cloud"
                })

    return images



def vm_power_action(node, vmid, action):

    if action not in ("start", "shutdown", "reboot"):
        raise ValueError("Invalid power action")

    response = requests.post(
        f"{URL}/api2/json/nodes/{node}/qemu/{int(vmid)}/status/{action}",
        headers=HEADERS,
        timeout=15,
        verify=os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "proxmox-ca.pem"
        )
    )

    response.raise_for_status()
    return response.json()["data"]


def get_power_task(node, upid):

    from urllib.parse import quote

    return api_get(
        f"nodes/{node}/tasks/{quote(upid, safe='')}/status"
    )
