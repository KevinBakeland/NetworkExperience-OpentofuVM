import json
from github_api import get_file


def get_vms():
    content = get_file("vms.json")
    return json.loads(content)


if __name__ == "__main__":
    print(json.dumps(get_vms(), indent=4))
