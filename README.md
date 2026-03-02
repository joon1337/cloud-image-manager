# Cloud Image Manager

`app.py` is a simple script that prepares VM instance artifacts from a cloud image URL.

It does three main things:
- Downloads and caches a base cloud image in `cloud-image/` (with a random filename).
- Creates an instance workspace in `cloud-instance/` with an overlay qcow2 disk and metadata.
- Generates `seed.iso` (cloud-init NoCloud) using a shared `user-data` file.

## Requirements

- Python 3
- `qemu-img` (usually from `qemu-utils`)
- `cloud-localds` (usually from `cloud-image-utils` or `cloud-utils`)

## Files and Directories

- `cloud-image/`
  - Cached base images (random filenames)
  - `image-index.json` (maps `image_url -> cached_filename`)
  - `user-data` (shared cloud-init user-data)
- `cloud-instance/<instance-id>/`
  - `meta-data`
  - `<instance-id>.qcow2` (overlay disk, base image is unchanged)
  - `seed.iso`

## Usage

Run:

```bash
python3 app.py
```

You will be prompted for:
- Cloud image URL
- Boot login ID
- Boot password

After creation, the script prints:
- Absolute path to `seed.iso`
- Absolute path to the overlay `.qcow2`

## How It Works

1. Checks whether the given URL already exists in `cloud-image/image-index.json`.
2. If not cached, downloads the image and stores it with a random filename.
3. Writes shared `cloud-image/user-data` using the input ID/password.
4. Creates `cloud-instance/<instance-id>/meta-data`.
5. Creates overlay qcow2 disk backed by the cached base image.
6. Creates `seed.iso` from shared `user-data` and instance `meta-data`.

## Notes

- Base image files are never modified directly.
- `user-data` is shared and overwritten on each run.
- If the same URL is used again, the script reuses the cached base image.
