import getpass
import json
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

PATH_IMAGE = Path("cloud-image")
PATH_INSTANCE = Path("cloud-instance")
IMAGE_INDEX_FILE = PATH_IMAGE / "image-index.json"
USER_DATA_FILE = PATH_IMAGE / "user-data"

USER_DATA_TEMPLATE = """#cloud-config
ssh_pwauth: true
users:
  - default
  - name: {login_id}
    groups: [sudo]
    shell: /bin/bash
    sudo: ALL=(ALL) NOPASSWD:ALL
    lock_passwd: false
chpasswd:
  list: |
    {login_id}:{password}
  expire: false
"""

def ensure_directory(path: Path) -> None:
    if path.exists() and not path.is_dir():
        raise RuntimeError(f"[-] {path} exists but is not a directory")
    path.mkdir(parents=True, exist_ok=True)

def ensure_command(cmd: str) -> None:
    if shutil.which(cmd) is None:
        raise RuntimeError(f"[-] Required command not found: {cmd}")

def initialize() -> None:
    ensure_directory(PATH_IMAGE)
    ensure_directory(PATH_INSTANCE)

    if IMAGE_INDEX_FILE.exists() and not IMAGE_INDEX_FILE.is_file():
        raise RuntimeError(f"[-] {IMAGE_INDEX_FILE} exists but is not a file")
    if not IMAGE_INDEX_FILE.exists():
        IMAGE_INDEX_FILE.write_text("{}", encoding="utf-8")

    ensure_command("qemu-img")
    ensure_command("cloud-localds")

def load_image_index() -> dict:
    try:
        return json.loads(IMAGE_INDEX_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"[-] Broken image index file: {IMAGE_INDEX_FILE}") from exc

def save_image_index(index: dict) -> None:
    IMAGE_INDEX_FILE.write_text(json.dumps(index, indent=2), encoding="utf-8")

def random_image_filename(url: str) -> str:
    suffix = Path(urllib.parse.urlparse(url).path).suffix
    if not suffix:
        suffix = ".img"
    return f"{uuid.uuid4().hex}{suffix}"

def download_file(url: str, target_path: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "cloud-image-manager"})
    with urllib.request.urlopen(request) as response, target_path.open("wb") as out:
        shutil.copyfileobj(response, out)

def ensure_base_image(url: str) -> Path:
    image_index = load_image_index()
    image_name = image_index.get(url)
    if image_name:
        cached_path = PATH_IMAGE / image_name
        if cached_path.is_file():
            print(f"[+] Reusing base image: {cached_path.resolve()}")
            return cached_path.resolve()

    new_name = random_image_filename(url)
    final_path = PATH_IMAGE / new_name
    temp_path = PATH_IMAGE / f".{uuid.uuid4().hex}.part"

    print("[+] Downloading base image...")
    download_file(url, temp_path)
    temp_path.replace(final_path)
    print(f"[+] Download complete: {final_path.resolve()}")

    image_index[url] = new_name
    save_image_index(image_index)
    return final_path.resolve()

def render_user_data(login_id: str, password: str) -> str:
    return USER_DATA_TEMPLATE.format(login_id=login_id, password=password)

def write_shared_user_data(login_id: str, password: str) -> None:
    USER_DATA_FILE.write_text(render_user_data(login_id, password), encoding="utf-8")
    print(f"[+] Shared user-data updated: {USER_DATA_FILE.resolve()}")

def create_instance_workspace(login_id: str) -> tuple[Path, Path, str]:
    instance_id = f"iid-{int(time.time())}-{uuid.uuid4().hex[:8]}"
    instance_dir = PATH_INSTANCE / instance_id
    instance_dir.mkdir(parents=True, exist_ok=False)

    meta_data_path = instance_dir / "meta-data"
    meta_data = f"instance-id: {instance_id}\nlocal-hostname: {login_id}\n"
    meta_data_path.write_text(meta_data, encoding="utf-8")

    return instance_dir, meta_data_path, instance_id

def create_overlay_qcow(base_image_path: Path, output_path: Path) -> None:
    subprocess.run(
        ["qemu-img", "create", "-f", "qcow2", "-F", "qcow2", "-b", str(base_image_path), str(output_path)],
        check=True,
        text=True,
        capture_output=True,
    )

def create_seed_iso(seed_iso_path: Path, meta_data_path: Path) -> None:
    subprocess.run(
        ["cloud-localds", str(seed_iso_path), str(USER_DATA_FILE), str(meta_data_path)],
        check=True,
        text=True,
        capture_output=True,
    )

def prompt_non_empty(msg: str) -> str:
    while True:
        value = input(msg).strip()
        if value:
            return value
        print("[-] Empty value is not allowed")

def prompt_password(msg: str) -> str:
    while True:
        value = getpass.getpass(msg)
        if value:
            return value
        print("[-] Empty password is not allowed")

def create_instance(url: str, login_id: str, password: str) -> tuple[Path, Path]:
    base_image_path = ensure_base_image(url)
    write_shared_user_data(login_id, password)

    instance_dir, meta_data_path, instance_id = create_instance_workspace(login_id)
    qcow_path = instance_dir / f"{instance_id}.qcow2"
    seed_iso_path = instance_dir / "seed.iso"

    create_overlay_qcow(base_image_path, qcow_path)
    create_seed_iso(seed_iso_path, meta_data_path)
    return seed_iso_path.resolve(), qcow_path.resolve()

def main() -> None:
    initialize()

    while True:
        url = input("[+] Input cloud image URL (empty to quit): ").strip()
        if not url:
            print("[+] Exit")
            return

        login_id = prompt_non_empty("[+] Boot login id: ")
        password = prompt_password("[+] Boot password: ")

        try:
            seed_iso_path, qcow_path = create_instance(url, login_id, password)
        except Exception as exc:
            print(f"[-] Failed: {exc}")
            continue

        print(f"[+] seed.iso path: {seed_iso_path}")
        print(f"[+] qcow2 path: {qcow_path}")
        print("\n\n")

if __name__ == "__main__":
    main()
