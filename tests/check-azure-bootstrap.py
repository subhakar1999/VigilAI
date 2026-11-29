"""Validate Azure cloud-init YAML and embedded Bash without installing anything.

Requires PyYAML and Bash. On Windows an existing Linux Docker image may be used
with --docker-image IMAGE; that syntax-only container has networking disabled.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess

import yaml


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docker-image", help="Existing local image containing bash")
    args = parser.parse_args()
    template = Path(__file__).resolve().parents[1] / "deploy/azure/cloud-init.yaml.tftpl"
    rendered = template.read_text(encoding="utf-8").replace("${admin_username}", "vigilaiadmin")
    if "${" in rendered:
        raise ValueError("Unresolved Terraform interpolation in cloud-init")
    config = yaml.safe_load(rendered)
    if config.get("ssh_pwauth") is not False or config.get("disable_root") is not True:
        raise ValueError("Cloud-init must disable password and root SSH")
    scripts = [item["content"] for item in config["write_files"] if item["content"].startswith("#!/usr/bin/env bash")]
    if not scripts:
        raise ValueError("No bootstrap Bash script found")
    command = ["bash", "-n"]
    if args.docker_image:
        command = ["docker", "run", "--rm", "--pull=never", "--network=none", "-i", "--entrypoint", "bash", args.docker_image, "-n"]
    for script in scripts:
        subprocess.run(command, input=script, text=True, check=True)
    print("Azure cloud-init YAML and bootstrap Bash syntax passed (no installation performed).")


if __name__ == "__main__":
    main()
